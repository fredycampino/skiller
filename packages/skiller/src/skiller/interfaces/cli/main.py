import argparse
import json
import sys
import time
from collections.abc import Callable
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, TypeVar

from skiller.application.observations.errors import ObserveRunError
from skiller.application.observations.models import MAX_OBSERVE_TAIL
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
from skiller.interfaces.cli.run_output import (
    RunCommandError,
    RunCommandFailure,
    RunCommandRequest,
    RunCommandResult,
    RunCommandWatchResult,
    RunErrorCode,
    RunOutputMapper,
)
from skiller.interfaces.cli.runtime_config_output import RuntimeConfigOutputMapper
from skiller.interfaces.runtime_controller import RuntimeController
from skiller.local.server.process_service import WebhookProcessService
from skiller.local.workers.process_service import WorkerProcessService

_WATCH_TERMINAL_STATUSES = {
    RunStatus.WAITING.value,
    RunStatus.SUCCEEDED.value,
    RunStatus.FAILED.value,
    RunStatus.CANCELLED.value,
}


def _find_repo_root() -> Path | None:
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").is_file() and (parent / "apps" / "tui" / "src").is_dir():
            return parent
    return None


def _get_package_version() -> str:
    try:
        return version("skiller")
    except PackageNotFoundError:
        return "unknown"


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


_QueryResult = TypeVar("_QueryResult")


def _query_while_waiting(
    run_id: str,
    query: Callable[[], _QueryResult],
) -> _QueryResult:
    deadline = time.monotonic() + 60.0
    next_warning_at = 0.0
    last_error: RuntimeQueryError | None = None
    while True:
        if last_error is not None and time.monotonic() >= deadline:
            cause = last_error.__cause__ or last_error
            error_name = getattr(cause, "sqlite_errorname", None)
            error_code = getattr(cause, "sqlite_errorcode", None)
            detail = str(cause)
            if error_name is not None and error_code is not None:
                detail = f"{error_name} ({error_code}): {detail}"
            raise RuntimeQueryError(
                f"Runtime query timeout exhausted (60 s). Cause: {detail}"
            ) from last_error
        try:
            result = query()
        except RuntimeQueryError as exc:
            now = time.monotonic()
            if last_error is None or now >= next_warning_at:
                print(
                    f"[{_display_run_id(run_id)}] Runtime query failed; "
                    f"still waiting, retrying: {exc}",
                    file=sys.stderr,
                    flush=True,
                )
                next_warning_at = now + 30.0
            last_error = exc
            time.sleep(min(0.5, max(0.0, deadline - now)))
            continue

        if last_error is not None:
            print(
                f"[{_display_run_id(run_id)}] Runtime query recovered; continuing wait.",
                file=sys.stderr,
                flush=True,
            )
        return result


def _watch_run(
    controller: RuntimeController,
    run_id: str,
    *,
    initial_status: str = RunStatus.CREATED.value,
    last_waiting_sequence: int | None = None,
) -> dict[str, Any]:
    last_status = ""
    seen_event_ids: set[str] = set()
    collected_events: list[dict[str, Any]] = []
    terminal_event_seen = last_waiting_sequence is None

    if initial_status:
        _print_watch_status(run_id, initial_status)
        last_status = initial_status

    while True:
        run = _query_while_waiting(run_id, lambda: controller.status(run_id))
        if run is None:
            raise RuntimeError(f"Run '{run_id}' not found during watch")

        events = _query_while_waiting(
            run_id,
            lambda: controller.logs(run_id, after_sequence=last_waiting_sequence),
        )
        for event in events:
            event_id = str(event.get("id", "")).strip()
            if not event_id or event_id in seen_event_ids:
                continue
            seen_event_ids.add(event_id)
            collected_events.append(dict(event))
            event_type = str(event.get("type", "")).strip().upper()
            if event_type in {"RUN_WAITING", "RUN_FINISHED"}:
                terminal_event_seen = True
            formatted_event = _format_watch_event(run_id, event)
            if formatted_event is None:
                continue
            print(formatted_event, file=sys.stderr, flush=True)

        status = str(run.get("status", "")).upper()
        stale_terminal_status = status in _WATCH_TERMINAL_STATUSES and not terminal_event_seen
        if status and status != last_status and not stale_terminal_status:
            _print_watch_status(run_id, status)
            last_status = status

        if status in _WATCH_TERMINAL_STATUSES and terminal_event_seen:
            return {
                "run_id": str(run.get("run_id", run_id)),
                "status": status,
                "events": collected_events,
            }

        time.sleep(0.1)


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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="skiller", description="Skiller Runtime CLI")
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {_get_package_version()}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser(
        "config",
        help="Show the effective runtime configuration",
        description="Show the effective runtime configuration as JSON.",
    )

    run_parser = sub.add_parser(
        "run",
        help="Start a run with a flow",
        description="Start a run from a flow reference or a YAML file path.",
        epilog=(
            "References: @name, @group/name, ~/path, ./path, or an absolute path.\n"
            "Examples: skiller run @flows | skiller run @reportes/diario"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    run_parser.add_argument(
        "flow_reference",
        nargs="?",
        help="Flow reference (@name, @group/name, ~path, ./path, or absolute path)",
    )
    run_parser.add_argument(
        "--file",
        dest="flow_file",
        help="Flow YAML path (deprecated compatibility alias for a direct path)",
    )
    run_parser.add_argument(
        "--last", action="store_true",
        help="Reuse the latest waiting run of this flow, otherwise start a new run",
    )
    run_parser.add_argument("--arg", action="append", default=[], help="Input pair key=value")
    run_parser.add_argument(
        "--logs",
        action="store_true",
        help="Include current run logs in the run response payload",
    )
    run_parser.add_argument(
        "--detach",
        action="store_true",
        help="Return after dispatching the worker without waiting for terminal status",
    )

    resume_parser = sub.add_parser("resume", help="Resume a waiting run")
    resume_parser.add_argument("run_id")

    delete_parser = sub.add_parser("delete", help="Delete a run and all associated database rows")
    delete_parser.add_argument("run_id")

    worker_parser = sub.add_parser("worker", help="Worker operations")
    worker_sub = worker_parser.add_subparsers(dest="worker_command", required=True)

    worker_start_parser = worker_sub.add_parser(
        "start",
        help="Prepare a CREATED run and launch the worker",
    )
    worker_start_parser.add_argument("run_id")

    worker_run_parser = worker_sub.add_parser("run", help="Execute a prepared run")
    worker_run_parser.add_argument("run_id")

    worker_resume_parser = worker_sub.add_parser("resume", help="Resume a WAITING run")
    worker_resume_parser.add_argument("run_id")

    agent_parser = sub.add_parser("agent", help="Agent control operations")
    agent_sub = agent_parser.add_subparsers(dest="agent_command", required=True)
    agent_interrupt_parser = agent_sub.add_parser(
        "interrupt",
        help="Interrupt the current agent turn for a run",
    )
    agent_interrupt_parser.add_argument("run_id")
    agent_stats_parser = agent_sub.add_parser(
        "stats",
        help="Get persisted context stats for an agent in a run",
    )
    agent_stats_parser.add_argument("run_id")
    agent_stats_parser.add_argument("--agent", required=True)
    agent_context_parser = agent_sub.add_parser(
        "context",
        help="List the effective agent context window without payload content",
    )
    agent_context_parser.add_argument("run_id")
    agent_context_parser.add_argument("--agent", required=True)
    agent_models_parser = agent_sub.add_parser(
        "models",
        help="List agent model options for a run",
    )
    agent_models_parser.add_argument("run_id")
    agent_sub.add_parser(
        "providers",
        help="List the effective LLM provider catalog configuration",
    )
    agent_tools_parser = agent_sub.add_parser(
        "tools",
        help="Show effective tool configuration for the first agent in a run",
    )
    agent_tools_parser.add_argument("run_id")
    agent_model_parser = agent_sub.add_parser(
        "model",
        help="Select the active agent model for a run",
    )
    agent_model_parser.add_argument("run_id")
    agent_model_parser.add_argument("--provider", required=True)
    agent_model_parser.add_argument("--model", required=True)

    action_parser = sub.add_parser("action", help="Runtime action operations")
    action_sub = action_parser.add_subparsers(dest="action_command", required=True)
    action_done_parser = action_sub.add_parser(
        "done",
        help="Mark a notify action as done",
    )
    action_done_parser.add_argument("run_id")
    action_done_parser.add_argument("action_uid")

    status_parser = sub.add_parser("status", help="Get run status")
    status_parser.add_argument("run_id")

    runs_parser = sub.add_parser("runs", help="List recent runs")
    runs_parser.add_argument("--limit", type=int, default=20)
    runs_parser.add_argument("--status", action="append", default=[])

    logs_parser = sub.add_parser(
        "logs",
        help="List raw run events",
        description=(
            "List raw persisted runtime events for a run as JSON. "
            "This is not the user-facing transcript."
        ),
        epilog=(
            "Examples:\n"
            "  skiller logs <run_id>\n"
            "  skiller logs <run_id> --after <sequence>\n"
            "  skiller logs <run_id> --after <sequence> --limit 100\n\n"
            "Use status.last_event_sequence as the cursor for incremental reads. "
            "--after returns events with sequence greater than the provided cursor."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    logs_parser.add_argument("run_id")
    logs_parser.add_argument(
        "--after",
        type=int,
        default=None,
        help="Return events with sequence greater than this cursor",
    )
    logs_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of events to return",
    )

    observe_parser = sub.add_parser(
        "observe",
        help="Observe run events as a persistent JSONL stream",
        description=(
            "Observe persisted runtime events as a persistent JSONL stream "
            "until the run reaches a terminal status."
        ),
    )
    observe_parser.add_argument("run_id")
    observe_parser.add_argument(
        "--after",
        type=int,
        default=None,
        help="Last event sequence already known by the consumer",
    )
    observe_parser.add_argument(
        "--tail",
        type=int,
        default=None,
        help=f"Maximum initial event history (default: 100, maximum: {MAX_OBSERVE_TAIL})",
    )

    input_parser = sub.add_parser("input", help="Human input operations")
    input_sub = input_parser.add_subparsers(dest="input_command", required=True)

    input_receive_parser = input_sub.add_parser(
        "receive",
        help="Receive human input into a waiting run",
    )
    input_receive_parser.add_argument("run_id", help="Run id")
    input_receive_parser.add_argument("--text", required=True, help="Input text")
    input_receive_parser.add_argument(
        "--wait",
        action="store_true",
        help="Wait until the resumed run reaches another wait or a terminal status",
    )

    channel_parser = sub.add_parser("channel", help="Channel ingress operations")
    channel_sub = channel_parser.add_subparsers(dest="channel_command", required=True)

    channel_receive_parser = channel_sub.add_parser(
        "receive",
        help="Receive a channel message into the runtime",
    )
    channel_receive_parser.add_argument("channel", help="Channel name (e.g. whatsapp)")
    channel_receive_parser.add_argument("key", help="Channel correlation key")
    channel_receive_parser.add_argument("--json", dest="json_inline", help="JSON payload string")
    channel_receive_parser.add_argument("--json-file", help="Path to JSON payload file")
    channel_receive_parser.add_argument("--external-id", help="External message id")
    channel_receive_parser.add_argument(
        "--dedup-key",
        help="Stable deduplication key for idempotent channel delivery",
    )

    webhook_parser = sub.add_parser("webhook", help="Webhook operations")
    webhook_sub = webhook_parser.add_subparsers(dest="webhook_command", required=True)

    server_parser = sub.add_parser("server", help="Server operations")
    server_sub = server_parser.add_subparsers(dest="server_command", required=True)
    server_sub.add_parser("start", help="Start the local webhooks server")
    server_sub.add_parser("status", help="Show local webhooks server status")
    server_sub.add_parser("stop", help="Stop the local webhooks server")

    register_parser = webhook_sub.add_parser(
        "register",
        help="Register a webhook channel and generate its secret",
    )
    register_parser.add_argument("webhook", help="Webhook channel name")
    register_parser.add_argument(
        "--method",
        default="POST",
        choices=["GET", "POST"],
        help="HTTP method accepted by the webhook endpoint",
    )
    register_parser.add_argument(
        "--auth",
        default="signed",
        choices=["signed", "token", "none"],
        help="Webhook endpoint authentication mode",
    )
    register_parser.add_argument(
        "--payload-source",
        default="body_json",
        choices=["body_json", "query"],
        help="Where the webhook endpoint reads the event payload from",
    )
    register_parser.add_argument(
        "--token-header",
        help="Header carrying the webhook token when --auth token is selected",
    )

    secret_parser = webhook_sub.add_parser(
        "secret",
        help="Update a registered webhook secret from an environment variable",
    )
    secret_parser.add_argument("webhook", help="Webhook channel name")
    secret_parser.add_argument(
        "--secret-env",
        required=True,
        help="Name of the environment variable containing the new webhook secret",
    )

    webhook_sub.add_parser("list", help="List registered webhook channels")

    remove_parser = webhook_sub.add_parser("remove", help="Remove a webhook channel registration")
    remove_parser.add_argument("webhook", help="Webhook channel name")

    receive_parser = webhook_sub.add_parser(
        "receive",
        help="Receive a webhook payload into the runtime",
    )
    receive_parser.add_argument("webhook", help="Webhook channel (e.g. github-pr-merged)")
    receive_parser.add_argument("key", help="Webhook correlation key")
    receive_parser.add_argument("--json", dest="json_inline", help="JSON payload string")
    receive_parser.add_argument("--json-file", help="Path to JSON payload file")
    receive_parser.add_argument(
        "--dedup-key",
        help="Stable deduplication key for idempotent webhook delivery",
    )

    return parser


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
        watched = _watch_run(
            controller,
            run_result["run_id"],
            initial_status=run_result["status"],
        )
        run_result["status"] = watched["status"]
        if watched["status"] == RunStatus.WAITING.value:
            run_result = _merge_waiting_metadata(
                run_result,
                _query_while_waiting(
                    run_result["run_id"], lambda: controller.status(run_result["run_id"])
                ),
            )
        return RunCommandWatchResult(
            run_result=run_result,
            events=tuple(watched["events"]),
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

    parser = build_parser()
    args = parser.parse_args(effective_argv)

    if args.command == "run":
        return _run_command(args)

    if args.command == "observe":
        return _observe_command(args)

    if args.command == "config":
        return _config_command()

    container = build_runtime_container()
    controller = _build_runtime_controller(container)
    controller.initialize()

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

    if args.command == "agent" and args.agent_command == "interrupt":
        result = controller.interrupt_agent(args.run_id)
        print(json.dumps(result, indent=2))
        return 0 if result["enqueued"] else 1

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

    if args.command == "input" and args.input_command == "receive":
        try:
            last_waiting_sequence: int | None = None
            if args.wait:
                current_status = _query_while_waiting(
                    args.run_id, lambda: controller.status(args.run_id)
                )
                if current_status is not None:
                    sequence = current_status.get("last_event_sequence")
                    if isinstance(sequence, int):
                        last_waiting_sequence = sequence

            result = controller.receive_input(args.run_id, text=args.text)
            resumed_runs: list[str] = []
            for run_id in result["matched_runs"]:
                try:
                    WorkerProcessService().resume(run_id)
                except OSError as exc:
                    print(str(exc), file=sys.stderr)
                    return 1
                resumed_runs.append(run_id)
            result["resumed_runs"] = resumed_runs
            if args.wait and result["accepted"]:
                wait_results: list[dict[str, Any]] = []
                for run_id in resumed_runs:
                    watched = _watch_run(
                        controller,
                        run_id,
                        initial_status=RunStatus.RUNNING.value,
                        last_waiting_sequence=last_waiting_sequence,
                    )
                    wait_result: dict[str, Any] = {
                        "run_id": run_id,
                        "status": watched["status"],
                    }
                    if watched["status"] == RunStatus.WAITING.value:
                        wait_result = _merge_waiting_metadata(
                            wait_result,
                            _query_while_waiting(run_id, lambda: controller.status(run_id)),
                        )
                    wait_results.append(wait_result)
                result["wait_results"] = wait_results
            print(json.dumps(result, indent=2))
            return 0 if result["accepted"] else 1
        except RuntimeQueryError as exc:
            print(str(exc), file=sys.stderr, flush=True)
            return 1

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
