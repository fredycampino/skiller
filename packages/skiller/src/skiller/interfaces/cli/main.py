import argparse
import json
import sys
from pathlib import Path
from typing import Any

from skiller.application.observations.errors import ObserveRunError
from skiller.application.runs.errors import WebhookWaitConflictError
from skiller.di.container import build_runtime_config_service, build_runtime_container
from skiller.domain.flow.flow_load_error import FlowLoadError, FlowNotFoundError
from skiller.domain.run.run_model import RunStatus
from skiller.domain.run.runtime_bootstrap_port import RuntimeBootstrapError
from skiller.domain.run.runtime_query_error import RuntimeQueryError
from skiller.interfaces.cli.observe import (
    ObserveCancellation,
    ObserveCommand,
)
from skiller.interfaces.cli.observe_output import (
    JsonlFrameWriter,
    ObserveOutputClosed,
)
from skiller.interfaces.cli.parser_builder import CliParserBuilder
from skiller.interfaces.cli.run_output import (
    RunCommandError,
    RunCommandFailure,
    RunCommandRequest,
    RunCommandResult,
    RunCommandWatchResult,
    RunErrorCode,
    RunOutputMapper,
)
from skiller.interfaces.cli.run_wait_observer import RunWaitError, RunWaitObserver
from skiller.interfaces.cli.runtime_config_output import RuntimeConfigOutputMapper
from skiller.interfaces.runtime_controller import RuntimeController
from skiller.local.server.process_service import WebhookProcessService
from skiller.local.workers.process_service import WorkerProcessService


def _find_repo_root() -> Path | None:
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").is_file() and (parent / "apps" / "tui" / "src").is_dir():
            return parent
    return None


def _ensure_stui_on_sys_path() -> None:
    repo_root = _find_repo_root()
    if repo_root is None:
        return
    stui_src = repo_root / "apps" / "tui" / "src"
    if not stui_src.is_dir():
        return

    resolved = str(stui_src)
    if resolved in sys.path:
        return

    sys.path.insert(0, resolved)


def _load_tui_runner():
    _ensure_stui_on_sys_path()
    from stui.app import run_tui

    return run_tui


def _parse_key_value(pairs: list[str]) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for pair in pairs:
        if "=" not in pair:
            raise ValueError(f"Invalid --arg '{pair}'. Expected key=value.")
        key, value = pair.split("=", 1)
        parsed[key] = value
    return parsed


def _load_json_payload(inline_json: str | None, json_file: str | None) -> dict:
    if inline_json and json_file:
        raise ValueError("Use either --json or --json-file, not both.")
    if inline_json:
        payload = json.loads(inline_json)
    elif json_file:
        payload = json.loads(Path(json_file).read_text(encoding="utf-8"))
    else:
        payload = {}

    if not isinstance(payload, dict):
        raise ValueError("Webhook payload must be a JSON object.")
    return payload


def _normalize_status_filters(statuses: list[str] | None) -> list[str]:
    normalized: list[str] = []
    for status in statuses or []:
        value = status.strip().upper()
        if not value:
            continue
        normalized.append(value)
    return normalized


def _print_run_error(
    code: RunErrorCode,
    message: str,
    *,
    run_result: dict[str, Any] | None,
) -> None:
    payload = RunOutputMapper().to_error_dict(
        RunCommandError(code=code, message=message),
        run_result=run_result,
    )
    print(json.dumps(payload, indent=2))


def _execution_error_message(events: list[dict[str, Any]]) -> str:
    for event in reversed(events):
        payload = event.get("payload")
        if not isinstance(payload, dict):
            continue
        message = payload.get("error")
        if isinstance(message, str) and message.strip():
            return message
    return "Run execution failed."


def _merge_waiting_metadata(
    run_result: dict[str, Any],
    status_payload: dict[str, Any] | None,
) -> dict[str, Any]:
    if status_payload is None:
        return run_result

    for field in ("wait_type", "prompt"):
        if field in status_payload:
            run_result[field] = status_payload[field]
    return run_result


def _resolve_run_target(args: argparse.Namespace) -> str:
    if bool(args.flow_reference) == bool(args.flow_file):
        raise ValueError("Use either a flow reference or --file PATH.")

    if args.flow_file:
        return args.flow_file

    flow_reference = args.flow_reference
    if flow_reference.startswith(("@", "~", ".", "/")):
        return flow_reference
    if Path(flow_reference).suffix.lower() in {".yaml", ".yml"}:
        return flow_reference
    return f"@{flow_reference}"


def _print_watch_status(run_id: str, status: str) -> None:
    print(f"[{_display_run_id(run_id)}] {status}", file=sys.stderr, flush=True)


def _format_watch_event(run_id: str, event: dict[str, Any]) -> str | None:
    event_type = str(event.get("type", "")).strip().upper()
    if not event_type:
        return None

    payload = event.get("payload", {})
    if not isinstance(payload, dict):
        return f"[{_display_run_id(run_id)}] {event_type}"

    step_id = event.get("step_id")
    step_type = event.get("step_type")
    label = event_type
    parts: list[str] = []

    if event_type == "RUN_CREATE":
        parts = [_format_field("flow_path", payload.get("flow_path"))]
    elif event_type == "RUN_RESUME":
        parts = [_format_field("source", payload.get("source"))]
    elif event_type == "STEP_STARTED":
        parts = [
            _format_field("step", step_id),
            _format_field("step_type", step_type),
        ]
    elif event_type == "STEP_SUCCESS":
        parts = [
            _format_field("step", step_id),
            _format_field("step_type", step_type),
            _format_field("output", payload.get("output")),
            _format_field("next", payload.get("next")),
        ]
    elif event_type == "STEP_ERROR":
        parts = [
            _format_field("step", step_id),
            _format_field("step_type", step_type),
            _format_field("error", payload.get("error")),
        ]
    elif event_type == "RUN_WAITING":
        parts = [
            _format_field("step", step_id),
            _format_field("step_type", step_type),
            _format_field("output", payload.get("output")),
        ]
    elif event_type == "RUN_FINISHED":
        status = str(payload.get("status", "")).upper()
        if status == RunStatus.SUCCEEDED.value:
            return None
        parts = [
            _format_field("status", payload.get("status")),
            _format_field("error", payload.get("error")),
        ]
    else:
        parts = [_format_field(key, value) for key, value in payload.items()]

    rendered_parts = [part for part in parts if part]
    if not rendered_parts:
        return f"[{_display_run_id(run_id)}] {label}"
    return f"[{_display_run_id(run_id)}] {label} {' '.join(rendered_parts)}"


def _display_run_id(run_id: str) -> str:
    normalized = str(run_id).strip()
    if not normalized:
        return "-"

    tail = normalized.rsplit("-", 1)[-1]
    if len(tail) >= 4:
        return tail[-4:]
    if tail:
        return tail
    if len(normalized) <= 4:
        return normalized
    return normalized[-4:]


def _format_field(name: str, value: Any) -> str:
    if value is None:
        return ""
    return f"{name}={_compact_value(value)}"


def _compact_value(value: Any) -> str:
    if isinstance(value, str):
        raw = json.dumps(value, ensure_ascii=True)
    else:
        raw = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    if len(raw) <= 120:
        return raw
    return f"{raw[:117]}..."


def _build_runtime_controller(container: Any) -> RuntimeController:
    return RuntimeController(
        agent_service=container.agent_service,
        agent_mapper=container.agent_mapper,
        run_service=container.run_service,
        run_mapper=container.run_mapper,
        query_service=container.query_service,
        status_mapper=container.status_mapper,
        observe_service=container.observe_service,
        observe_mapper=container.observe_mapper,
        wait_service=container.wait_service,
        input_wait_mapper=container.input_wait_mapper,
        channel_wait_mapper=container.channel_wait_mapper,
        webhook_wait_mapper=container.webhook_wait_mapper,
        runtime_config_service=container.runtime_config_service,
    )


def _print_runtime_config_error(error: Exception) -> int:
    print(
        json.dumps(
            {
                "error": {
                    "code": "RUNTIME_CONFIG_ERROR",
                    "message": str(error),
                }
            },
            indent=2,
        )
    )
    return 1


def _config_command() -> int:
    try:
        service = build_runtime_config_service()
        config = service.get_runtime_config()
    except (OSError, RuntimeError, ValueError) as exc:
        return _print_runtime_config_error(exc)

    print(json.dumps(RuntimeConfigOutputMapper().to_dict(config), indent=2))
    return 0


def _observe_command(args: argparse.Namespace) -> int:
    try:
        container = build_runtime_container()
        controller = _build_runtime_controller(container)
        stream = controller.observe(
            args.run_id,
            after_sequence=args.after,
            tail=args.tail,
        )
        controller.initialize()
    except (OSError, RuntimeBootstrapError, RuntimeError, ValueError) as exc:
        print(str(exc), file=sys.stderr, flush=True)
        return 1

    cancellation = ObserveCancellation()
    command = ObserveCommand(
        writer=JsonlFrameWriter(sys.stdout),
        cancellation=cancellation,
    )
    cancellation.install()
    try:
        return command.execute(stream)
    except ObserveOutputClosed:
        return 0
    except (ObserveRunError, RuntimeQueryError, OSError, TypeError, ValueError) as exc:
        print(str(exc), file=sys.stderr, flush=True)
        return 1
    finally:
        cancellation.restore()


def _run_failure(
    code: RunErrorCode,
    message: str,
    *,
    run_result: dict[str, Any] | None,
) -> RunCommandFailure:
    return RunCommandFailure(
        error=RunCommandError(code=code, message=message),
        run_result=run_result,
    )


def _print_run_failure(failure: RunCommandFailure) -> int:
    _print_run_error(
        failure.error.code,
        failure.error.message,
        run_result=failure.run_result,
    )
    return 1


def _resolve_run_request(
    args: argparse.Namespace,
) -> RunCommandRequest | RunCommandFailure:
    try:
        flow_reference = _resolve_run_target(args)
        inputs = _parse_key_value(args.arg)
        return RunCommandRequest(
            flow_reference=flow_reference,
            inputs=inputs,
            last=args.last,
        )
    except ValueError as exc:
        return _run_failure(RunErrorCode.ARGUMENT_INVALID, str(exc), run_result=None)


def _initialize_run_controller() -> RuntimeController | RunCommandFailure:
    try:
        container = build_runtime_container()
        controller = _build_runtime_controller(container)
        controller.initialize()
        return controller
    except RuntimeBootstrapError as exc:
        return _run_failure(RunErrorCode.INITIALIZATION_FAILED, str(exc), run_result=None)
    except (OSError, RuntimeError, ValueError) as exc:
        return _run_failure(RunErrorCode.INITIALIZATION_FAILED, str(exc), run_result=None)


def _create_cli_run(
    controller: RuntimeController,
    request: RunCommandRequest,
) -> dict[str, Any] | RunCommandFailure:
    try:
        return controller.create_run(
            request.flow_reference,
            request.inputs,
            last=request.last,
        )
    except WebhookWaitConflictError as exc:
        return _run_failure(RunErrorCode.WEBHOOK_WAIT_CONFLICT, str(exc), run_result=None)
    except FlowNotFoundError as exc:
        return _run_failure(RunErrorCode.FLOW_NOT_FOUND, str(exc), run_result=None)
    except (FlowLoadError, ValueError) as exc:
        return _run_failure(RunErrorCode.CREATE_FAILED, str(exc), run_result=None)


def _start_cli_run_worker(
    run_result: dict[str, Any],
) -> dict[str, Any] | RunCommandFailure:
    try:
        worker_result = WorkerProcessService().start(run_result["run_id"])
    except OSError as exc:
        return _run_failure(
            RunErrorCode.WORKER_START_FAILED,
            str(exc),
            run_result=run_result,
        )
    run_result["worker_pid"] = worker_result.pid
    return run_result


def _watch_cli_run(
    controller: RuntimeController,
    run_result: dict[str, Any],
) -> RunCommandWatchResult | RunCommandFailure:
    try:
        run_id = run_result["run_id"]

        def print_event(event: dict[str, Any]) -> None:
            formatted = _format_watch_event(run_id, event)
            if formatted is not None:
                print(formatted, file=sys.stderr, flush=True)

        watched = RunWaitObserver().wait(
            controller, run_id, after=None, timeout=None, initial_status=run_result["status"],
            on_event=print_event,
            on_status=lambda status: _print_watch_status(run_id, status),
        )
        run_result["status"] = watched.run["status"]
        if watched.run["status"] == RunStatus.WAITING.value:
            run_result = _merge_waiting_metadata(
                run_result,
                controller.status(run_result["run_id"]),
            )
        return RunCommandWatchResult(
            run_result=run_result,
            events=watched.events,
        )
    except (RuntimeError, RuntimeQueryError) as exc:
        return _run_failure(RunErrorCode.WATCH_FAILED, str(exc), run_result=run_result)


def _add_cli_run_logs(
    controller: RuntimeController,
    run_result: dict[str, Any],
) -> dict[str, Any] | RunCommandFailure:
    try:
        run_result["logs"] = controller.logs(run_result["run_id"])
        return run_result
    except RuntimeQueryError as exc:
        return _run_failure(RunErrorCode.LOGS_FAILED, str(exc), run_result=run_result)


def _run_command(args: argparse.Namespace) -> int:
    request = _resolve_run_request(args)
    if isinstance(request, RunCommandFailure):
        return _print_run_failure(request)

    controller = _initialize_run_controller()
    if isinstance(controller, RunCommandFailure):
        return _print_run_failure(controller)

    run_result = _create_cli_run(controller, request)
    if isinstance(run_result, RunCommandFailure):
        return _print_run_failure(run_result)

    reused = run_result["status"] == RunStatus.WAITING.value
    if reused:
        run_result["worker_pid"] = None
    else:
        run_result = _start_cli_run_worker(run_result)
        if isinstance(run_result, RunCommandFailure):
            return _print_run_failure(run_result)

        if not args.detach:
            watched = _watch_cli_run(controller, run_result)
            if isinstance(watched, RunCommandFailure):
                return _print_run_failure(watched)
            run_result = watched.run_result
            if run_result["status"] == RunStatus.FAILED.value:
                if args.logs:
                    logs_result = _add_cli_run_logs(controller, run_result)
                    if not isinstance(logs_result, RunCommandFailure):
                        run_result = logs_result
                failure = _run_failure(
                    RunErrorCode.EXECUTION_FAILED,
                    _execution_error_message(list(watched.events)),
                    run_result=run_result,
                )
                return _print_run_failure(failure)

    if args.logs and "logs" not in run_result:
        run_result = _add_cli_run_logs(controller, run_result)
        if isinstance(run_result, RunCommandFailure):
            return _print_run_failure(run_result)
    result = RunCommandResult(
        run_id=run_result["run_id"],
        status=run_result["status"],
        worker_pid=run_result["worker_pid"],
        wait_type=run_result.get("wait_type"),
        prompt=run_result.get("prompt"),
    )
    response = RunOutputMapper().to_result_dict(result)
    if "logs" in run_result:
        response["logs"] = run_result["logs"]
    print(json.dumps(response, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    effective_argv = list(sys.argv[1:] if argv is None else argv)
    if not effective_argv:
        _load_tui_runner()()
        return 0
    if effective_argv[0].startswith("@"):
        initial_run_args = tuple(effective_argv)
        _load_tui_runner()(initial_run_args=initial_run_args)
        return 0

    parser = CliParserBuilder().build()
    args = parser.parse_args(effective_argv)

    if args.command == "run":
        return _run_command(args)

    if args.command == "observe":
        return _observe_command(args)

    if args.command == "config":
        return _config_command()

    try:
        container = build_runtime_container()
        controller = _build_runtime_controller(container)
        controller.initialize()
    except (RuntimeBootstrapError, RuntimeQueryError, OSError, RuntimeError, ValueError) as exc:
        if args.command != "input":
            raise
        result = {
            "run_id": args.run_id,
            "error": {"code": "RUNTIME_INITIALIZATION_ERROR", "message": str(exc)},
        }
        if args.input_command == "receive":
            result["accepted"] = False
        else:
            result["sequence_after"] = args.after
        print(json.dumps(result, indent=2))
        return 1

    if args.command == "resume":
        try:
            worker_result = WorkerProcessService().resume(args.run_id)
        except OSError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        result = {
            "run_id": args.run_id,
            "resume_status": "DISPATCHED",
            "worker_pid": worker_result.pid,
        }
        print(json.dumps(result, indent=2))
        return 0

    if args.command == "server" and args.server_command == "start":
        try:
            result = WebhookProcessService(container.settings).start()
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(
            json.dumps(
                {
                    "started": result.started,
                    "running": result.running,
                    "managed_by_skiller": result.managed,
                    "endpoint": result.endpoint,
                    "pid": result.pid,
                },
                indent=2,
            )
        )
        return 0

    if args.command == "server" and args.server_command == "status":
        result = WebhookProcessService(container.settings).status()
        print(
            json.dumps(
                {
                    "running": result.running,
                    "managed_by_skiller": result.managed,
                    "endpoint": result.endpoint,
                    "pid": result.pid,
                },
                indent=2,
            )
        )
        return 0

    if args.command == "server" and args.server_command == "stop":
        try:
            result = WebhookProcessService(container.settings).stop()
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(
            json.dumps(
                {
                    "stopped": result.stopped,
                    "running": result.running,
                    "managed_by_skiller": result.managed,
                    "endpoint": result.endpoint,
                    "pid": result.pid,
                },
                indent=2,
            )
        )
        return 0 if result.stopped or not result.running else 1

    if args.command == "worker" and args.worker_command == "start":
        try:
            result = controller.start_worker(args.run_id)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1

        if result["start_status"] == "PREPARED":
            try:
                worker_result = WorkerProcessService().run(args.run_id)
            except OSError as exc:
                print(str(exc), file=sys.stderr)
                return 1
            result["worker_pid"] = worker_result.pid
        print(json.dumps(result, indent=2))
        return 0 if result["start_status"] == "PREPARED" else 1

    if args.command == "worker" and args.worker_command == "run":
        try:
            result = controller.run_worker(args.run_id)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2))
        return 0 if result["status"] != "FAILED" else 1

    if args.command == "worker" and args.worker_command == "resume":
        result = controller.resume(args.run_id)
        print(json.dumps(result, indent=2))
        return 0 if result["resume_status"] == "RESUMED" else 1

    if args.command == "tool":
        result = controller.decide_tool_approval(args.run_id, args.approval_id, args.tool_command)
        print(json.dumps(result, indent=2))
        return 0 if result["enqueued"] else 1

    if args.command == "agent" and args.agent_command == "interrupt":
        result = controller.interrupt_agent(args.run_id)
        print(json.dumps(result, indent=2))
        return 0 if result["enqueued"] else 1

    if args.command == "agent" and args.agent_command == "usage":
        result = controller.agent_usage(args.run_id, args.after, args.until)
        print(json.dumps(result, indent=2))
        return 0 if result["ok"] else 1

    if args.command == "agent" and args.agent_command == "stats":
        result = controller.agent_stats(args.run_id, args.agent)
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "OK" else 1

    if args.command == "agent" and args.agent_command == "context":
        result = controller.agent_context(args.run_id, args.agent)
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "OK" else 1

    if args.command == "agent" and args.agent_command == "models":
        result = controller.agent_models(args.run_id)
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "OK" else 1

    if args.command == "agent" and args.agent_command == "providers":
        result = controller.agent_providers()
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "OK" else 1

    if args.command == "agent" and args.agent_command == "tools":
        result = controller.agent_tools(args.run_id)
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "OK" else 1

    if args.command == "agent" and args.agent_command == "model":
        result = controller.agent_model(args.run_id, args.provider, args.model)
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "OK" else 1

    if args.command == "action" and args.action_command == "done":
        result = controller.action_done(args.run_id, args.action_uid)
        print(json.dumps(result, indent=2))
        return 0 if result["done"] else 1

    if args.command == "delete":
        result = controller.delete_run(args.run_id)
        print(json.dumps(result, indent=2))
        return 0 if result["deleted"] else 1

    if args.command == "status":
        run = controller.status(args.run_id)
        if run is None:
            print("Run not found")
            return 1
        print(json.dumps(run, indent=2))
        return 0

    if args.command == "runs":
        runs = controller.list_runs(
            limit=args.limit,
            statuses=_normalize_status_filters(args.status),
        )
        print(json.dumps(runs, indent=2))
        return 0

    if args.command == "logs":
        events = controller.logs(
            args.run_id,
            after_sequence=args.after,
            limit=args.limit,
        )
        print(json.dumps(events, indent=2))
        return 0

    if args.command == "input" and args.input_command == "wait":
        args.run_id = args.run_id.strip()
        result = {"run_id": args.run_id, "sequence_after": args.after}
        try:
            watched = RunWaitObserver().wait(
                controller, args.run_id, after=args.after, timeout=args.timeout,
                on_event=None, on_status=None,
            )
        except RunWaitError as exc:
            result["error"] = {"code": exc.code, "message": str(exc)}
            if exc.sequence_until is not None:
                result["sequence_until"] = exc.sequence_until
        except RuntimeQueryError as exc:
            result["error"] = {"code": "RUNTIME_QUERY_ERROR", "message": str(exc)}
        else:
            run = watched.run
            result["status"] = run["status"]
            result["sequence_until"] = run["last_event_sequence"]
            if run["status"] == "WAITING":
                result = _merge_waiting_metadata(result, run)
        print(json.dumps(result, indent=2))
        return 1 if "error" in result else 0

    if args.command == "input" and args.input_command == "receive":
        try:
            current_status = controller.status(args.run_id)
        except RuntimeQueryError as exc:
            print(json.dumps({
                "accepted": False,
                "run_id": args.run_id,
                "error": {"code": "RUNTIME_QUERY_ERROR", "message": str(exc)},
            }, indent=2))
            return 1

        try:
            result = controller.receive_input(args.run_id, text=args.text)
        except RuntimeQueryError as exc:
            result = {
                "accepted": False,
                "run_id": args.run_id,
                "error": {"code": "RUNTIME_QUERY_ERROR", "message": str(exc)},
            }
            if current_status is not None:
                result["sequence_after"] = current_status["last_event_sequence"]
            print(json.dumps(result, indent=2))
            return 1
        if current_status is not None:
            result["sequence_after"] = current_status["last_event_sequence"]
        if not result["accepted"]:
            result["error"] = {"code": "INPUT_REJECTED", "message": result["error"]}
            print(json.dumps(result, indent=2))
            return 1

        try:
            worker = WorkerProcessService().resume(result["run_id"])
        except OSError as exc:
            result["error"] = {"code": "WORKER_START_FAILED", "message": str(exc)}
            print(json.dumps(result, indent=2))
            return 1
        result["worker_pid"] = worker.pid
        result["worker_id"] = worker.worker_id
        print(json.dumps(result, indent=2))
        return 0

    if args.command == "channel" and args.channel_command == "receive":
        payload = _load_json_payload(args.json_inline, args.json_file)
        result = controller.receive_channel(
            args.channel,
            args.key,
            payload,
            external_id=args.external_id,
            dedup_key=args.dedup_key,
        )
        resumed_runs: list[str] = []
        for run_id in result["matched_runs"]:
            try:
                WorkerProcessService().resume(run_id)
            except OSError as exc:
                print(str(exc), file=sys.stderr)
                return 1
            resumed_runs.append(run_id)
        result["resumed_runs"] = resumed_runs
        print(json.dumps(result, indent=2))
        return 0 if result["accepted"] else 1

    if args.command == "webhook" and args.webhook_command == "receive":
        payload = _load_json_payload(args.json_inline, args.json_file)
        result = controller.receive_webhook(
            args.webhook,
            args.key,
            payload,
            dedup_key=args.dedup_key,
        )
        resumed_runs: list[str] = []
        for run_id in result["matched_runs"]:
            try:
                WorkerProcessService().resume(run_id)
            except OSError as exc:
                print(str(exc), file=sys.stderr)
                return 1
            resumed_runs.append(run_id)
        result["resumed_runs"] = resumed_runs
        print(json.dumps(result, indent=2))
        return 0

    if args.command == "webhook" and args.webhook_command == "register":
        result = controller.register_webhook(
            args.webhook,
            method=args.method,
            auth=args.auth,
            payload_source=args.payload_source,
            token_header=args.token_header,
        )
        if result["status"] == "REGISTERED":
            result["webhook_url"] = (
                f"http://{container.settings.webhooks_host}:{container.settings.webhooks_port}"
                f"/webhooks/{result['webhook']}/{{key}}"
            )
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "REGISTERED" else 1

    if args.command == "webhook" and args.webhook_command == "secret":
        result = controller.update_webhook_secret(args.webhook, args.secret_env)
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "UPDATED" else 1

    if args.command == "webhook" and args.webhook_command == "list":
        result = controller.list_webhooks()
        print(json.dumps(result, indent=2))
        return 0

    if args.command == "webhook" and args.webhook_command == "remove":
        result = controller.remove_webhook(args.webhook)
        print(json.dumps(result, indent=2))
        return 0 if result["removed"] else 1

    parser.print_help()
    return 1
