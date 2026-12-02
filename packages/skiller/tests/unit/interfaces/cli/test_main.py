import json
import sqlite3
from types import SimpleNamespace
from typing import Any

import pytest

from skiller.application.runs.errors import WebhookWaitConflictError
from skiller.application.use_cases.run.check_webhook_wait import WebhookWaitConflict
from skiller.domain.run.runtime_bootstrap_port import RuntimeBootstrapError
from skiller.domain.run.runtime_query_error import RuntimeQueryError
from skiller.interfaces.cli import main as cli_main

SKILL_NAME = "unit_skill"
SKILL_FILE = "/virtual/unit_skill"


class _FakeController:
    def __init__(self, *args: object, **kwargs: object) -> None:
        _ = (args, kwargs)
        self.initialized = False
        self.create_run_calls: list[tuple[str, dict[str, str]]] = []
        self.start_worker_calls: list[str] = []
        self.run_worker_calls: list[str] = []
        self.resume_calls: list[str] = []
        self.interrupt_agent_calls: list[str] = []
        self.agent_model_calls: list[dict[str, str]] = []
        self.agent_stats_calls: list[dict[str, str]] = []
        self.agent_tools_calls: list[str] = []
        self.agent_providers_calls: int = 0
        self.action_done_calls: list[dict[str, str]] = []
        self.delete_run_calls: list[str] = []
        self.receive_input_calls: list[tuple[str, str]] = []
        self.receive_webhook_calls: list[tuple[str, str, dict[str, object], str | None]] = []
        self.receive_channel_calls: list[
            tuple[str, str, dict[str, object], str | None, str | None]
        ] = []
        self.register_webhook_calls: list[tuple[str, str, str, str]] = []
        self.update_webhook_secret_calls: list[tuple[str, str]] = []
        self.logs_calls: list[dict[str, object]] = []
        self.status_calls: list[dict[str, object]] = []
        self.observe_calls: list[dict[str, object]] = []
        self.observe_stream: list[dict[str, object] | None] = [
            {"kind": "start"},
            {"kind": "stop"},
        ]
        self.list_runs_calls: list[tuple[int, list[str]]] = []
        self.run_result: dict[str, object] = {"run_id": "run-1", "status": "CREATED"}
        self.start_worker_result: dict[str, object] = {
            "run_id": "run-1",
            "start_status": "PREPARED",
            "status": "CREATED",
        }
        self.run_worker_result: dict[str, object] = {
            "run_id": "run-1",
            "status": "SUCCEEDED",
        }
        self.logs_result: list[dict[str, object]] = [
            {
                "id": "evt-1",
                "type": "STEP_SUCCESS",
                "payload": {
                    "output": {
                        "text": "done",
                        "value": {"message": "done", "format": "simple"},
                        "body_ref": None,
                    },
                    "next": None,
                },
            }
        ]
        self.logs_results: list[list[dict[str, object]]] | None = None
        self.status_results: list[dict[str, object]] = [
            {"run_id": "run-1", "status": "RUNNING"},
            {"run_id": "run-1", "status": "SUCCEEDED"},
        ]
        self.list_runs_result: list[dict[str, object]] = [
            {
                "id": "run-1",
                "status": "WAITING",
                "flow_path": "unit_skill.yaml",
                "current": "wait_signal",
            }
        ]
        self.list_webhooks_result: list[dict[str, object]] = [
            {
                "webhook": "github-ci",
                "secret": "secret-123",
                "method": "POST",
                "auth": "signed",
                "payload_source": "body_json",
                "enabled": True,
            }
        ]

    def initialize(self) -> None:
        self.initialized = True

    def create_run(
        self,
        flow_reference: str,
        inputs: dict[str, str],
        *,
        last: bool,
    ) -> dict[str, object]:
        self.create_run_calls.append((flow_reference, inputs))
        return dict(self.run_result)

    def start_worker(self, run_id: str) -> dict[str, object]:
        self.start_worker_calls.append(run_id)
        return dict(self.start_worker_result)

    def run_worker(self, run_id: str) -> dict[str, object]:
        self.run_worker_calls.append(run_id)
        return dict(self.run_worker_result)

    def resume(self, run_id: str) -> dict[str, object]:
        self.resume_calls.append(run_id)
        return {"run_id": run_id, "resume_status": "RESUMED", "status": "WAITING"}

    def interrupt_agent(self, run_id: str) -> dict[str, object]:
        self.interrupt_agent_calls.append(run_id)
        return {
            "run_id": run_id,
            "status": "ENQUEUED",
            "enqueued": True,
            "item": {"type": "agent_interrupt"},
        }

    def agent_stats(self, run_id: str, agent_id: str) -> dict[str, object]:
        self.agent_stats_calls.append({"run_id": run_id, "agent_id": agent_id})
        return {
            "run_id": run_id,
            "agent_id": agent_id,
            "status": "OK",
            "ok": True,
            "context": {
                "entries": 3,
                "estimated_tokens": 125,
                "window": {
                    "start_sequence": 2,
                    "end_sequence": 3,
                    "current_tokens": 100,
                    "limit_tokens": 80000,
                    "capacity_tokens": 100000,
                },
            },
        }

    def agent_providers(self) -> dict[str, object]:
        self.agent_providers_calls += 1
        return {
            "status": "OK",
            "ok": True,
            "providers": [
                {
                    "name": "codex",
                    "source": "user",
                    "adapter": "codex",
                    "enabled": True,
                    "models": [{"name": "gpt-5.5", "context_window_tokens": 400000}],
                }
            ],
        }

    def agent_tools(self, run_id: str) -> dict[str, object]:
        self.agent_tools_calls.append(run_id)
        return {
            "run_id": run_id,
            "agent_id": "support_agent",
            "status": "OK",
            "ok": True,
            "tools": {
                "shell": {"enabled": True, "allowed_paths": ["/workspace"]},
                "files": {"enabled": False},
            },
        }

    def agent_model(
        self,
        run_id: str,
        provider: str,
        model: str,
    ) -> dict[str, object]:
        self.agent_model_calls.append(
            {
                "run_id": run_id,
                "provider": provider,
                "model": model,
            }
        )
        return {
            "run_id": run_id,
            "provider": provider,
            "model": model,
            "status": "OK",
            "ok": True,
        }

    def action_done(self, run_id: str, step_id: str) -> dict[str, object]:
        self.action_done_calls.append({"run_id": run_id, "step_id": step_id})
        return {
            "run_id": run_id,
            "step_id": step_id,
            "status": "DONE",
            "done": True,
            "changed": True,
        }

    def delete_run(self, run_id: str) -> dict[str, object]:
        self.delete_run_calls.append(run_id)
        return {"run_id": run_id, "status": "DELETED", "deleted": True}

    def logs(
        self,
        run_id: str,
        *,
        after_sequence: int | None = None,
        limit: int | None = None,
    ) -> list[dict[str, object]]:
        self.logs_calls.append(
            {
                "run_id": run_id,
                "after_sequence": after_sequence,
                "limit": limit,
            }
        )
        if self.logs_results is None:
            return list(self.logs_result)
        if len(self.logs_results) == 1:
            return list(self.logs_results[0])
        return list(self.logs_results.pop(0))

    def status(self, run_id: str) -> dict[str, object] | None:
        self.status_calls.append({"run_id": run_id})
        if not self.status_results:
            return None
        if len(self.status_results) == 1:
            return dict(self.status_results[0])
        return dict(self.status_results.pop(0))

    def observe(
        self,
        run_id: str,
        *,
        after_sequence: int | None = None,
        tail: int | None = None,
    ):  # noqa: ANN201
        if tail is not None and (tail < 1 or tail > 1000):
            raise ValueError("--tail must be between 1 and 1000")
        self.observe_calls.append(
            {
                "run_id": run_id,
                "after_sequence": after_sequence,
                "tail": tail,
            }
        )
        return iter(self.observe_stream)

    def list_runs(
        self,
        *,
        limit: int = 20,
        statuses: list[str] | None = None,
    ) -> list[dict[str, object]]:
        normalized_statuses = statuses or []
        self.list_runs_calls.append((limit, normalized_statuses))
        return list(self.list_runs_result)

    def receive_input(self, run_id: str, *, text: str) -> dict[str, object]:
        self.receive_input_calls.append((run_id, text))
        return {"accepted": True, "run_id": run_id, "matched_runs": [run_id]}

    def receive_webhook(
        self,
        webhook: str,
        key: str,
        payload: dict[str, object],
        dedup_key: str | None = None,
    ) -> dict[str, object]:
        self.receive_webhook_calls.append((webhook, key, payload, dedup_key))
        return {
            "accepted": True,
            "duplicate": False,
            "webhook": webhook,
            "key": key,
            "matched_runs": ["run-1"],
        }

    def receive_channel(
        self,
        channel: str,
        key: str,
        payload: dict[str, object],
        *,
        external_id: str | None = None,
        dedup_key: str | None = None,
    ) -> dict[str, object]:
        self.receive_channel_calls.append((channel, key, payload, external_id, dedup_key))
        return {
            "accepted": True,
            "duplicate": False,
            "channel": channel,
            "key": key,
            "matched_runs": ["run-1"],
        }

    def register_webhook(
        self,
        webhook: str,
        *,
        method: str = "POST",
        auth: str = "signed",
        payload_source: str = "body_json",
        token_header: str | None = None,
    ) -> dict[str, object]:
        self.register_webhook_calls.append((webhook, method, auth, payload_source, token_header))
        return {
            "webhook": webhook,
            "status": "REGISTERED",
            "method": method,
            "auth": auth,
            "payload_source": payload_source,
            "secret": "secret-123",
            "enabled": True,
        }

    def list_webhooks(self) -> list[dict[str, object]]:
        return list(self.list_webhooks_result)

    def remove_webhook(self, webhook: str) -> dict[str, object]:
        return {"webhook": webhook, "status": "REMOVED", "removed": True}

    def update_webhook_secret(self, webhook: str, secret_env_name: str) -> dict[str, object]:
        self.update_webhook_secret_calls.append((webhook, secret_env_name))
        return {"webhook": webhook, "status": "UPDATED", "updated": True}


class _FakeWorkerProcessService:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def start(self, run_id: str) -> SimpleNamespace:
        self.calls.append(("start", run_id))
        return SimpleNamespace(command="start", pid=101, run_id=run_id)

    def run(self, run_id: str) -> SimpleNamespace:
        self.calls.append(("run", run_id))
        return SimpleNamespace(command="run", pid=202, run_id=run_id)

    def resume(self, run_id: str) -> SimpleNamespace:
        self.calls.append(("resume", run_id))
        return SimpleNamespace(command="resume", pid=303, run_id=run_id)


@pytest.fixture
def fake_container() -> SimpleNamespace:
    return SimpleNamespace(
        agent_service=object(),
        agent_mapper=object(),
        run_service=object(),
        run_mapper=object(),
        query_service=object(),
        status_mapper=object(),
        observe_service=object(),
        observe_mapper=object(),
        wait_service=object(),
        input_wait_mapper=object(),
        channel_wait_mapper=object(),
        webhook_wait_mapper=object(),
        runtime_config_service=object(),
        settings=SimpleNamespace(
            db_path="/tmp/test.db",
            webhooks_host="127.0.0.1",
            webhooks_port=8001,
        ),
    )


def _install_runtime(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    controller: _FakeController,
    *,
    worker_process_service: _FakeWorkerProcessService | None = None,
) -> None:
    monkeypatch.setattr(cli_main, "build_runtime_container", lambda: fake_container)
    monkeypatch.setattr(cli_main, "RuntimeController", lambda **_: controller)
    if worker_process_service is not None:
        monkeypatch.setattr(
            cli_main,
            "WorkerProcessService",
            lambda: worker_process_service,
        )


def _read_json(capsys: pytest.CaptureFixture[str]) -> tuple[dict[str, Any], str]:
    captured = capsys.readouterr()
    return json.loads(captured.out), captured.err


def _read_json_list(capsys: pytest.CaptureFixture[str]) -> tuple[list[dict[str, Any]], str]:
    captured = capsys.readouterr()
    return json.loads(captured.out), captured.err


def test_main_without_args_runs_tui(monkeypatch: pytest.MonkeyPatch) -> None:
    called = {"run_tui": False}

    def fake_run_tui() -> str:
        called["run_tui"] = True
        return "session-key"

    monkeypatch.setattr(cli_main, "_load_tui_runner", lambda: fake_run_tui)

    exit_code = cli_main.main([])

    assert exit_code == 0
    assert called["run_tui"] is True


def test_main_with_at_reference_runs_tui_with_initial_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, ...]] = []

    def fake_run_tui(*, initial_run_args: tuple[str, ...]) -> str:
        calls.append(initial_run_args)
        return "session-key"

    monkeypatch.setattr(cli_main, "_load_tui_runner", lambda: fake_run_tui)

    exit_code = cli_main.main(
        ["@pr", "--arg", "title=My pull request", "--arg", "base=main"]
    )

    assert exit_code == 0
    assert calls == [
        ("@pr", "--arg", "title=My pull request", "--arg", "base=main")
    ]


def test_config_prints_effective_runtime_configuration(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config = SimpleNamespace(
        version=1,
        runtime=SimpleNamespace(db_path="./runtime.db", log_level="INFO"),
        webhooks=SimpleNamespace(host="127.0.0.1", port=8001),
        flow_paths=("/workspace/flows", "/workspace/apps/agents"),
    )
    service = SimpleNamespace(get_runtime_config=lambda: config)
    monkeypatch.setattr(cli_main, "build_runtime_config_service", lambda: service)

    exit_code = cli_main.main(["config"])

    payload, stderr = _read_json(capsys)
    assert exit_code == 0
    assert stderr == ""
    assert payload == {
        "version": 1,
        "runtime": {"db_path": "./runtime.db", "log_level": "INFO"},
        "webhooks": {"host": "127.0.0.1", "port": 8001},
        "flow_paths": ["/workspace/flows", "/workspace/apps/agents"],
    }


def test_config_returns_json_error_when_configuration_fails(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail() -> None:
        raise FileNotFoundError("Missing config")

    service = SimpleNamespace(get_runtime_config=fail)
    monkeypatch.setattr(cli_main, "build_runtime_config_service", lambda: service)

    exit_code = cli_main.main(["config"])

    payload, stderr = _read_json(capsys)
    assert exit_code == 1
    assert stderr == ""
    assert payload == {
        "error": {"code": "RUNTIME_CONFIG_ERROR", "message": "Missing config"}
    }


def test_version_prints_package_version(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli_main, "_get_package_version", lambda: "1.2.3")

    with pytest.raises(SystemExit) as exc:
        cli_main.main(["--version"])

    assert exc.value.code == 0
    assert capsys.readouterr().out == "skiller 1.2.3\n"


def test_format_watch_run_create_uses_flow_path() -> None:
    message = cli_main._format_watch_event(
        "run-1",
        {
            "type": "RUN_CREATE",
            "payload": {"flow_path": "/flows/mono.yaml"},
        },
    )

    assert message == '[1] RUN_CREATE flow_path="/flows/mono.yaml"'


def test_run_flow_reference_dispatches_worker_and_watches_status(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    worker_process_service = _FakeWorkerProcessService()
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=worker_process_service,
    )
    monkeypatch.setattr(cli_main.time, "sleep", lambda _: None)

    exit_code = cli_main.main(["run", SKILL_NAME, "--arg", "message=ok"])

    data, stderr = _read_json(capsys)
    assert exit_code == 0
    assert controller.initialized is True
    assert controller.create_run_calls == [(f"@{SKILL_NAME}", {"message": "ok"})]
    assert worker_process_service.calls == [("start", "run-1")]
    assert data["run_id"] == "run-1"
    assert data["worker_pid"] == 101
    assert data["status"] == "SUCCEEDED"
    assert "[1] CREATED" in stderr
    assert "[1] RUNNING" in stderr
    assert "[1] STEP_SUCCESS" in stderr
    assert "[1] SUCCEEDED" in stderr


def test_run_file_selection_forwards_path_without_loading_file(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    worker_process_service = _FakeWorkerProcessService()
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=worker_process_service,
    )

    exit_code = cli_main.main(["run", "--file", SKILL_FILE, "--arg", "message=ok", "--detach"])

    data, stderr = _read_json(capsys)
    assert exit_code == 0
    assert controller.create_run_calls == [(SKILL_FILE, {"message": "ok"})]
    assert worker_process_service.calls == [("start", "run-1")]
    assert controller.status_calls == []
    assert controller.logs_calls == []
    assert data["status"] == "CREATED"
    assert stderr == ""


def test_run_waiting_result_merges_wait_metadata(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    controller.status_results = [
        {
            "run_id": "run-1",
            "status": "WAITING",
            "wait_type": "input",
            "prompt": "Write a short summary",
        }
    ]
    worker_process_service = _FakeWorkerProcessService()
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=worker_process_service,
    )
    monkeypatch.setattr(cli_main.time, "sleep", lambda _: None)

    exit_code = cli_main.main(["run", SKILL_NAME])

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert data["status"] == "WAITING"
    assert data["wait_type"] == "input"
    assert data["prompt"] == "Write a short summary"


def test_run_returns_json_for_invalid_argument(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _install_runtime(monkeypatch, fake_container, _FakeController())

    exit_code = cli_main.main(["run", SKILL_NAME, "--arg", "invalid"])

    data, stderr = _read_json(capsys)
    assert exit_code == 1
    assert data == {
        "error": {
            "code": "RUN_ARGUMENT_INVALID",
            "message": "Invalid --arg 'invalid'. Expected key=value.",
        }
    }
    assert stderr == ""


def test_run_returns_json_when_creation_fails(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()

    def reject_creation(*args: object, **kwargs: object) -> dict[str, object]:
        _ = (args, kwargs)
        raise ValueError("FLOW_START_MISSING: flow requires non-empty start")

    controller.create_run = reject_creation  # type: ignore[method-assign]
    _install_runtime(monkeypatch, fake_container, controller)

    exit_code = cli_main.main(["run", SKILL_NAME])

    data, stderr = _read_json(capsys)
    assert exit_code == 1
    assert data == {
        "error": {
            "code": "RUN_CREATE_FAILED",
            "message": "FLOW_START_MISSING: flow requires non-empty start",
        }
    }
    assert stderr == ""


def test_run_returns_json_for_runtime_bootstrap_error(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()

    def fail_initialization() -> None:
        raise RuntimeBootstrapError("Runtime storage initialization failed")

    controller.initialize = fail_initialization  # type: ignore[method-assign]
    _install_runtime(monkeypatch, fake_container, controller)

    exit_code = cli_main.main(["run", SKILL_NAME])

    data, stderr = _read_json(capsys)
    assert exit_code == 1
    assert data == {
        "error": {
            "code": "RUNTIME_INITIALIZATION_FAILED",
            "message": "Runtime storage initialization failed",
        }
    }
    assert stderr == ""


def test_run_returns_json_for_webhook_wait_conflict(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()

    def raise_conflict(*args: object, **kwargs: object) -> dict[str, object]:
        _ = (args, kwargs)
        raise WebhookWaitConflictError(
            WebhookWaitConflict(
                run_id="existing-run",
                webhook="github",
                key="42",
            )
        )

    controller.create_run = raise_conflict  # type: ignore[method-assign]
    worker_process_service = _FakeWorkerProcessService()
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=worker_process_service,
    )

    exit_code = cli_main.main(["run", SKILL_NAME, "--arg", "key=42"])

    data, stderr = _read_json(capsys)
    assert exit_code == 1
    assert data == {
        "error": {
            "code": "WEBHOOK_WAIT_CONFLICT",
            "message": (
                "Webhook 'github:42' is already being waited by run 'existing-run'. "
                "Delete it with 'skiller delete existing-run' or wait for it to finish."
            ),
        }
    }
    assert stderr == ""
    assert worker_process_service.calls == []


def test_run_returns_json_when_worker_start_fails(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()

    class _FailingWorkerProcessService(_FakeWorkerProcessService):
        def start(self, run_id: str) -> SimpleNamespace:
            raise OSError("worker unavailable")

    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=_FailingWorkerProcessService(),
    )

    exit_code = cli_main.main(["run", SKILL_NAME])

    data, stderr = _read_json(capsys)
    assert exit_code == 1
    assert data == {
        "run_id": "run-1",
        "status": "CREATED",
        "error": {
            "code": "WORKER_START_FAILED",
            "message": "worker unavailable",
        },
    }
    assert stderr == ""


def test_run_failed_result_contains_normalized_error(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    controller.status_results = [{"run_id": "run-1", "status": "FAILED"}]
    controller.logs_result = [
        {
            "id": "evt-failed",
            "type": "RUN_FINISHED",
            "payload": {"status": "FAILED", "error": "step failed"},
        }
    ]
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=_FakeWorkerProcessService(),
    )
    monkeypatch.setattr(cli_main.time, "sleep", lambda _: None)

    exit_code = cli_main.main(["run", SKILL_NAME])

    data, stderr = _read_json(capsys)
    assert exit_code == 1
    assert data == {
        "run_id": "run-1",
        "status": "FAILED",
        "worker_pid": 101,
        "error": {
            "code": "RUN_EXECUTION_FAILED",
            "message": "step failed",
        },
    }
    assert "RUN_FINISHED" in stderr
    assert "FAILED" in stderr


@pytest.mark.parametrize("query_name", ["status", "logs"])
@pytest.mark.parametrize("terminal_status", ["SUCCEEDED", "FAILED"])
def test_run_keeps_waiting_when_watch_query_fails(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
    query_name: str,
    terminal_status: str,
) -> None:
    controller = _FakeController()
    controller.status_results = [{"run_id": "run-1", "status": terminal_status}]
    original_query = getattr(controller, query_name)
    attempts = 0
    sleeps = []

    def fail_then_recover(*args: object, **kwargs: object) -> object:
        nonlocal attempts
        attempts += 1
        if attempts <= 3:
            raise RuntimeQueryError("Runtime query failed: database is locked")
        return original_query(*args, **kwargs)

    monkeypatch.setattr(controller, query_name, fail_then_recover)
    monkeypatch.setattr(cli_main.time, "sleep", sleeps.append)
    monkeypatch.setattr(cli_main.time, "monotonic", lambda: 10.0)
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=_FakeWorkerProcessService(),
    )

    exit_code = cli_main.main(["run", SKILL_NAME])

    data, stderr = _read_json(capsys)
    assert exit_code == (0 if terminal_status == "SUCCEEDED" else 1)
    assert data["status"] == terminal_status
    assert attempts == 4
    assert sleeps == [0.5, 0.5, 0.5]
    assert stderr.count("still waiting, retrying") == 1
    assert "database is locked" in stderr
    assert "Runtime query recovered" in stderr
    assert "RUN_WATCH_FAILED" not in str(data)


def test_run_returns_json_when_requested_logs_query_fails(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()

    def fail_logs(*args: object, **kwargs: object) -> list[dict[str, object]]:
        _ = (args, kwargs)
        raise RuntimeQueryError("Runtime query failed: database is locked")

    controller.logs = fail_logs  # type: ignore[method-assign]
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=_FakeWorkerProcessService(),
    )

    exit_code = cli_main.main(["run", SKILL_NAME, "--detach", "--logs"])

    data, stderr = _read_json(capsys)
    assert exit_code == 1
    assert data == {
        "run_id": "run-1",
        "status": "CREATED",
        "worker_pid": 101,
        "error": {
            "code": "RUN_LOGS_FAILED",
            "message": "Runtime query failed: database is locked",
        },
    }
    assert stderr == ""


def test_run_preserves_execution_failure_when_requested_logs_query_fails(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    controller.status_results = [{"run_id": "run-1", "status": "FAILED"}]

    log_calls = 0

    def fail_final_logs(*args: object, **kwargs: object) -> list[dict[str, object]]:
        nonlocal log_calls
        _ = (args, kwargs)
        log_calls += 1
        if log_calls == 1:
            return []
        raise RuntimeQueryError("Runtime query failed: database is locked")

    controller.logs = fail_final_logs  # type: ignore[method-assign]
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=_FakeWorkerProcessService(),
    )
    monkeypatch.setattr(cli_main.time, "sleep", lambda _: None)

    exit_code = cli_main.main(["run", SKILL_NAME, "--logs"])

    data, _ = _read_json(capsys)
    assert exit_code == 1
    assert data == {
        "run_id": "run-1",
        "status": "FAILED",
        "worker_pid": 101,
        "error": {
            "code": "RUN_EXECUTION_FAILED",
            "message": "Run execution failed.",
        },
    }


def test_run_rejects_removed_start_server_option(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _install_runtime(monkeypatch, fake_container, _FakeController())

    with pytest.raises(SystemExit) as exc_info:
        cli_main.main(["run", SKILL_NAME, "--start-server"])

    captured = capsys.readouterr()
    assert exc_info.value.code == 2
    assert "unrecognized arguments: --start-server" in captured.err


def test_run_without_skill_returns_json_argument_error(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _install_runtime(monkeypatch, fake_container, _FakeController())

    exit_code = cli_main.main(["run"])

    data, stderr = _read_json(capsys)
    assert exit_code == 1
    assert data == {
        "error": {
            "code": "RUN_ARGUMENT_INVALID",
            "message": "Use either a flow reference or --file PATH.",
        }
    }
    assert stderr == ""


def test_run_with_skill_and_file_returns_json_argument_error(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _install_runtime(monkeypatch, fake_container, _FakeController())

    exit_code = cli_main.main(["run", SKILL_NAME, "--file", SKILL_FILE])

    data, stderr = _read_json(capsys)
    assert exit_code == 1
    assert data == {
        "error": {
            "code": "RUN_ARGUMENT_INVALID",
            "message": "Use either a flow reference or --file PATH.",
        }
    }
    assert stderr == ""


def test_run_returns_json_when_runtime_initialization_fails(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail_container_build() -> None:
        raise FileNotFoundError("Runtime configuration not found")

    monkeypatch.setattr(cli_main, "build_runtime_container", fail_container_build)

    exit_code = cli_main.main(["run", SKILL_NAME])

    data, stderr = _read_json(capsys)
    assert exit_code == 1
    assert data == {
        "error": {
            "code": "RUNTIME_INITIALIZATION_FAILED",
            "message": "Runtime configuration not found",
        }
    }
    assert stderr == ""


def test_resume_dispatches_worker_process(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    worker_process_service = _FakeWorkerProcessService()
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=worker_process_service,
    )

    exit_code = cli_main.main(["resume", "run-123"])

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert controller.resume_calls == []
    assert worker_process_service.calls == [("resume", "run-123")]
    assert data == {
        "run_id": "run-123",
        "resume_status": "DISPATCHED",
        "worker_pid": 303,
    }


def test_worker_start_prepares_run_and_launches_worker_process(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    worker_process_service = _FakeWorkerProcessService()
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=worker_process_service,
    )

    exit_code = cli_main.main(["worker", "start", "run-123"])

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert controller.start_worker_calls == ["run-123"]
    assert worker_process_service.calls == [("run", "run-123")]
    assert data["start_status"] == "PREPARED"
    assert data["worker_pid"] == 202


@pytest.mark.parametrize(
    ("argv", "expected_call", "expected_status"),
    [
        (["worker", "run", "run-123"], "run_worker_calls", "SUCCEEDED"),
        (["worker", "resume", "run-123"], "resume_calls", "RESUMED"),
    ],
)
def test_worker_commands_delegate_to_runtime_controller(
    argv: list[str],
    expected_call: str,
    expected_status: str,
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    _install_runtime(monkeypatch, fake_container, controller)

    exit_code = cli_main.main(argv)

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert getattr(controller, expected_call) == ["run-123"]
    assert expected_status in data.values()


def test_logs_command_forwards_cursor_options(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    _install_runtime(monkeypatch, fake_container, controller)

    exit_code = cli_main.main(["logs", "run-123", "--after", "10", "--limit", "50"])

    data, _ = _read_json_list(capsys)
    assert exit_code == 0
    assert controller.logs_calls == [
        {
            "run_id": "run-123",
            "after_sequence": 10,
            "limit": 50,
        }
    ]
    assert data[0]["type"] == "STEP_SUCCESS"


def test_logs_help_describes_raw_events_and_cursor(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc:
        cli_main.main(["logs", "--help"])

    captured = capsys.readouterr()
    assert exc.value.code == 0
    assert "List raw persisted runtime events" in captured.out
    assert "This is not the user-facing transcript" in captured.out
    assert "skiller logs <run_id> --after <sequence>" in captured.out
    assert "status.last_event_sequence" in captured.out


def test_observe_command_builds_stream_and_delegates(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    _install_runtime(monkeypatch, fake_container, controller)
    captured: dict[str, object] = {}

    class _FakeObserveCommand:
        def __init__(self, **dependencies: object) -> None:
            captured["dependencies"] = dependencies

        def execute(self, stream: object) -> int:
            captured["stream"] = stream
            return 0

    monkeypatch.setattr(cli_main, "ObserveCommand", _FakeObserveCommand)

    exit_code = cli_main.main(["observe", " run-123 ", "--after", "10", "--tail", "25"])

    assert exit_code == 0
    assert controller.initialized is True
    assert controller.observe_calls == [{"run_id": " run-123 ", "after_sequence": 10, "tail": 25}]
    assert list(captured["stream"]) == controller.observe_stream  # type: ignore[arg-type]
    dependencies = captured["dependencies"]
    assert set(dependencies) == {"writer", "cancellation"}  # type: ignore[arg-type]
    assert capsys.readouterr() == ("", "")


def test_observe_command_rejects_tail_before_runtime_initialization(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    _install_runtime(monkeypatch, fake_container, controller)

    exit_code = cli_main.main(["observe", "run-123", "--tail", "0"])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert controller.initialized is False
    assert captured.out == ""
    assert "--tail must be between" in captured.err


def test_observe_help_describes_persistent_jsonl_stream(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc:
        cli_main.main(["observe", "--help"])

    captured = capsys.readouterr()
    assert exc.value.code == 0
    assert "persistent JSONL stream" in captured.out
    assert "--after" in captured.out
    assert "--tail" in captured.out


def test_status_command_prints_runtime_summary(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    controller.status_results = [
        {
            "run_id": "run-1",
            "status": "WAITING",
            "wait_type": "input",
            "prompt": "Write a message",
            "last_event_sequence": 42,
            "last_event_type": "RUN_WAITING",
        }
    ]
    _install_runtime(monkeypatch, fake_container, controller)

    exit_code = cli_main.main(["status", "run-1"])

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert controller.status_calls == [{"run_id": "run-1"}]
    assert data == {
        "run_id": "run-1",
        "status": "WAITING",
        "wait_type": "input",
        "prompt": "Write a message",
        "last_event_sequence": 42,
        "last_event_type": "RUN_WAITING",
    }


def test_runs_command_normalizes_status_filters(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    _install_runtime(monkeypatch, fake_container, controller)

    exit_code = cli_main.main(["runs", "--status", "waiting", "--limit", "5"])

    data, _ = _read_json_list(capsys)
    assert exit_code == 0
    assert controller.list_runs_calls == [(5, ["WAITING"])]
    assert data[0]["id"] == "run-1"


def test_delete_command_delegates_to_runtime_controller(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    _install_runtime(monkeypatch, fake_container, controller)

    exit_code = cli_main.main(["delete", "run-1"])

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert controller.delete_run_calls == ["run-1"]
    assert data == {"run_id": "run-1", "status": "DELETED", "deleted": True}


def test_action_done_command_marks_runtime_action(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    _install_runtime(monkeypatch, fake_container, controller)

    exit_code = cli_main.main(["action", "done", "run-1", "auth_link"])

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert controller.action_done_calls == [{"run_id": "run-1", "step_id": "auth_link"}]
    assert data == {
        "run_id": "run-1",
        "step_id": "auth_link",
        "status": "DONE",
        "done": True,
        "changed": True,
    }


def test_input_receive_stores_input_and_resumes_matched_runs(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    worker_process_service = _FakeWorkerProcessService()
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=worker_process_service,
    )

    exit_code = cli_main.main(["input", "receive", "run-1", "--text", "database timeout"])

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert controller.receive_input_calls == [("run-1", "database timeout")]
    assert worker_process_service.calls == [("resume", "run-1")]
    assert data["resumed_runs"] == ["run-1"]


@pytest.mark.parametrize(
    ("query_name", "failure_call"), [("status", 1), ("status", 2), ("status", 4), ("logs", 1)]
)
def test_input_receive_waits_for_resumed_run_status(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
    query_name: str,
    failure_call: int,
) -> None:
    controller = _FakeController()
    controller.status_results = [
        {
            "run_id": "run-1",
            "status": "WAITING",
            "last_event_sequence": 5,
        },
        {
            "run_id": "run-1",
            "status": "WAITING",
            "last_event_sequence": 5,
        },
        {
            "run_id": "run-1",
            "status": "WAITING",
            "last_event_sequence": 7,
            "wait_type": "input",
            "prompt": "Next input",
        },
    ]
    controller.logs_results = [
        [],
        [
            {
                "sequence": 6,
                "id": "evt-resume",
                "type": "RUN_RESUME",
                "payload": {"source": "manual"},
            },
            {
                "sequence": 7,
                "id": "evt-waiting",
                "type": "RUN_WAITING",
                "payload": {},
            },
        ],
    ]
    original_query = getattr(controller, query_name)
    query_calls = 0

    def fail_once(*args: object, **kwargs: object) -> object:
        nonlocal query_calls
        query_calls += 1
        if query_calls == failure_call:
            raise RuntimeQueryError("Runtime query failed: database is locked")
        return original_query(*args, **kwargs)

    monkeypatch.setattr(controller, query_name, fail_once)
    monkeypatch.setattr(cli_main.time, "sleep", lambda _seconds: None)
    worker_process_service = _FakeWorkerProcessService()
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=worker_process_service,
    )

    exit_code = cli_main.main(["input", "receive", "run-1", "--text", "next", "--wait"])

    data, stderr = _read_json(capsys)
    assert "still waiting, retrying" in stderr
    assert "Runtime query recovered" in stderr
    assert exit_code == 0
    assert worker_process_service.calls == [("resume", "run-1")]
    assert controller.logs_calls == [
        {"run_id": "run-1", "after_sequence": 5, "limit": None},
        {"run_id": "run-1", "after_sequence": 5, "limit": None},
    ]
    assert data["wait_results"] == [
        {
            "run_id": "run-1",
            "status": "WAITING",
            "wait_type": "input",
            "prompt": "Next input",
        }
    ]


def test_input_receive_wait_handles_fast_finished_run(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    controller.status_results = [
        {
            "run_id": "run-1",
            "status": "WAITING",
            "last_event_sequence": 5,
        },
        {
            "run_id": "run-1",
            "status": "SUCCEEDED",
            "last_event_sequence": 8,
        },
    ]
    controller.logs_results = [
        [
            {
                "sequence": 8,
                "id": "evt-finished",
                "type": "RUN_FINISHED",
                "payload": {"status": "SUCCEEDED"},
            }
        ]
    ]
    worker_process_service = _FakeWorkerProcessService()
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=worker_process_service,
    )

    exit_code = cli_main.main(["input", "receive", "run-1", "--text", "next", "--wait"])

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert controller.logs_calls == [{"run_id": "run-1", "after_sequence": 5, "limit": None}]
    assert data["wait_results"] == [{"run_id": "run-1", "status": "SUCCEEDED"}]


def test_channel_receive_forwards_payload_and_resumes_matched_runs(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    worker_process_service = _FakeWorkerProcessService()
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=worker_process_service,
    )

    exit_code = cli_main.main(
        [
            "channel",
            "receive",
            "whatsapp",
            "172584771580071@lid",
            "--json",
            '{"text":"hola"}',
            "--external-id",
            "msg-1",
            "--dedup-key",
            "dedup-1",
        ]
    )

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert controller.receive_channel_calls == [
        ("whatsapp", "172584771580071@lid", {"text": "hola"}, "msg-1", "dedup-1")
    ]
    assert worker_process_service.calls == [("resume", "run-1")]
    assert data["resumed_runs"] == ["run-1"]


def test_webhook_receive_forwards_payload_and_resumes_matched_runs(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    worker_process_service = _FakeWorkerProcessService()
    _install_runtime(
        monkeypatch,
        fake_container,
        controller,
        worker_process_service=worker_process_service,
    )

    exit_code = cli_main.main(
        [
            "webhook",
            "receive",
            "github-pr-merged",
            "42",
            "--json",
            '{"ok":true}',
            "--dedup-key",
            "delivery-1",
        ]
    )

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert controller.receive_webhook_calls == [
        ("github-pr-merged", "42", {"ok": True}, "delivery-1")
    ]
    assert worker_process_service.calls == [("resume", "run-1")]
    assert data["resumed_runs"] == ["run-1"]


def test_webhook_register_forwards_token_header(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    _install_runtime(monkeypatch, fake_container, controller)

    exit_code = cli_main.main(
        [
            "webhook",
            "register",
            "provider-events",
            "--auth",
            "token",
            "--token-header",
            "X-Webhook-Token",
        ]
    )

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert controller.register_webhook_calls == [
        ("provider-events", "POST", "token", "body_json", "X-Webhook-Token")
    ]
    assert data["auth"] == "token"


def test_webhook_register_forwards_ingress_options_and_prints_url(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    _install_runtime(monkeypatch, fake_container, controller)

    exit_code = cli_main.main(
        [
            "webhook",
            "register",
            "example-auth",
            "--method",
            "GET",
            "--auth",
            "none",
            "--payload-source",
            "query",
        ]
    )

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert controller.register_webhook_calls == [("example-auth", "GET", "none", "query", None)]
    assert data["webhook_url"] == "http://127.0.0.1:8001/webhooks/example-auth/{key}"


def test_webhook_secret_forwards_the_environment_variable_name(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    _install_runtime(monkeypatch, fake_container, controller)
    exit_code = cli_main.main(
        [
            "webhook",
            "secret",
            "telegram",
            "--secret-env",
            "SK_TELEGRAM_WEBHOOK_SECRET",
        ]
    )

    data, captured = _read_json(capsys)
    assert exit_code == 0
    assert controller.update_webhook_secret_calls == [
        ("telegram", "SK_TELEGRAM_WEBHOOK_SECRET")
    ]
    assert data == {"webhook": "telegram", "status": "UPDATED", "updated": True}
    assert "SK_TELEGRAM_WEBHOOK_SECRET" not in captured


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["webhook", "list"], {"webhook": "github-ci", "enabled": True}),
        (["webhook", "remove", "github-ci"], {"webhook": "github-ci", "removed": True}),
    ],
)
def test_webhook_list_and_remove_are_controller_passthroughs(
    argv: list[str],
    expected: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    _install_runtime(monkeypatch, fake_container, controller)

    exit_code = cli_main.main(argv)

    captured = capsys.readouterr()
    data = json.loads(captured.out)
    if isinstance(data, list):
        data = data[0]
    assert exit_code == 0
    for key, value in expected.items():
        assert data[key] == value


@pytest.mark.parametrize(
    ("argv", "controller_calls", "expected_status"),
    [
        (
            ["agent", "interrupt", "run-1"],
            "interrupt_agent_calls",
            "ENQUEUED",
        ),
        (
            ["agent", "stats", "run-1", "--agent", "support_agent"],
            "agent_stats_calls",
            "OK",
        ),
        (
            ["agent", "tools", "run-1"],
            "agent_tools_calls",
            "OK",
        ),
        (
            ["agent", "providers"],
            "agent_providers_calls",
            "OK",
        ),
    ],
)
def test_agent_commands_delegate_to_runtime_controller(
    argv: list[str],
    controller_calls: str,
    expected_status: str,
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    _install_runtime(monkeypatch, fake_container, controller)

    exit_code = cli_main.main(argv)

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert getattr(controller, controller_calls)
    assert data["status"] == expected_status


def test_agent_model_command_delegates_to_runtime_controller(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    _install_runtime(monkeypatch, fake_container, controller)

    exit_code = cli_main.main(
        [
            "agent",
            "model",
            "run-1",
            "--provider",
            "codex",
            "--model",
            "gpt-5.4",
        ]
    )

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert controller.agent_model_calls == [
        {
            "run_id": "run-1",
            "provider": "codex",
            "model": "gpt-5.4",
        }
    ]
    assert data == {
        "run_id": "run-1",
        "provider": "codex",
        "model": "gpt-5.4",
        "status": "OK",
        "ok": True,
    }


def _local_process_result() -> SimpleNamespace:
    return SimpleNamespace(
        authenticated=True,
        endpoint="http://127.0.0.1:8001/health",
        home="/virtual/service-home",
        log_path="/virtual/service.log",
        managed=True,
        origin_url="http://127.0.0.1:8001",
        paired=True,
        pid=1234,
        qr_count=1,
        queue_length=2,
        running=False,
        session_path="/virtual/whatsapp/session",
        started=True,
        state="ready",
        stopped=True,
        tunnel_name="skillerwh",
    )


def _local_process_service_class(result: SimpleNamespace):
    class _FakeLocalProcessService:
        calls: list[tuple[str, object]] = []

        def __init__(self, settings: object) -> None:
            self.settings = settings

        def start(self) -> SimpleNamespace:
            self.__class__.calls.append(("start", self.settings))
            return result

        def status(self) -> SimpleNamespace:
            self.__class__.calls.append(("status", self.settings))
            return result

        def stop(self) -> SimpleNamespace:
            self.__class__.calls.append(("stop", self.settings))
            return result

    return _FakeLocalProcessService


@pytest.mark.parametrize(
    ("argv", "service_name", "method", "expected_key"),
    [
        (["server", "start"], "WebhookProcessService", "start", "started"),
        (["server", "status"], "WebhookProcessService", "status", "running"),
        (["server", "stop"], "WebhookProcessService", "stop", "stopped"),
    ],
)
def test_local_process_commands_dispatch_to_selected_service(
    argv: list[str],
    service_name: str,
    method: str,
    expected_key: str,
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    _install_runtime(monkeypatch, fake_container, controller)
    service_class = _local_process_service_class(_local_process_result())
    monkeypatch.setattr(cli_main, service_name, service_class)

    exit_code = cli_main.main(argv)

    data, _ = _read_json(capsys)
    assert exit_code == 0
    assert service_class.calls == [(method, fake_container.settings)]
    assert expected_key in data


@pytest.mark.parametrize("detach", [False, True])
def test_last_returns_waiting_run_without_worker(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
    detach: bool,
) -> None:
    controller = _FakeController()
    worker = _FakeWorkerProcessService()
    _install_runtime(monkeypatch, fake_container, controller, worker_process_service=worker)
    calls = []

    def create(flow_reference, inputs, *, last):
        calls.append((flow_reference, inputs, last))
        return {"run_id": "run-1", "status": "WAITING",
                "wait_type": "input", "prompt": "Start or stop"}

    controller.create_run = create
    controller.status_results = [{"run_id": "run-1", "status": "WAITING",
                                  "wait_type": "input", "prompt": "Start or stop"}]
    args = ["run", SKILL_NAME, "--last", "--logs"]
    if detach:
        args.append("--detach")
    assert cli_main.main(args) == 0
    data, _ = _read_json(capsys)
    assert calls == [(f"@{SKILL_NAME}", {}, True)]
    assert worker.calls == []
    assert data["prompt"] == "Start or stop"
    assert data["worker_pid"] is None
    assert controller.status_calls == []
    assert "logs" in data


def test_last_no_match_starts_normal_worker(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    controller = _FakeController()
    worker = _FakeWorkerProcessService()
    _install_runtime(monkeypatch, fake_container, controller, worker_process_service=worker)
    create = controller.create_run

    def create_last(flow_reference, inputs, *, last):
        assert last is True
        return create(flow_reference, inputs, last=last)

    controller.create_run = create_last
    assert cli_main.main(["run", SKILL_NAME, "--last", "--arg", "message=ok", "--detach"]) == 0
    data, _ = _read_json(capsys)
    assert controller.create_run_calls == [(f"@{SKILL_NAME}", {"message": "ok"})]
    assert worker.calls == [("start", "run-1")]
    assert data["status"] == "CREATED"


@pytest.mark.parametrize(
    ("error_message", "error_name", "error_code"),
    [("database is locked", "SQLITE_BUSY", 5), ("no such table: runs", "SQLITE_ERROR", 1)],
)
def test_wait_query_timeout_includes_original_cause(
    monkeypatch: pytest.MonkeyPatch,
    error_message: str,
    error_name: str,
    error_code: int,
) -> None:
    clock = [0.0]
    attempts = []
    sleeps = []
    original_error = sqlite3.OperationalError(error_message)
    original_error.sqlite_errorname = error_name
    original_error.sqlite_errorcode = error_code

    def fail_query() -> None:
        attempts.append(clock[0])
        clock[0] += 5.0
        raise RuntimeQueryError("Runtime query failed") from original_error

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock[0] += seconds

    monkeypatch.setattr(cli_main.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(cli_main.time, "sleep", sleep)

    with pytest.raises(RuntimeQueryError, match="timeout exhausted") as caught:
        cli_main._query_while_waiting("run-1", fail_query)

    assert "60 s" in str(caught.value)
    assert f"{error_name} ({error_code}): {error_message}" in str(caught.value)
    assert clock[0] == 60.0
    assert len(attempts) == 11
    assert all(0 <= seconds <= 0.5 for seconds in sleeps)
    assert caught.value.__cause__.__cause__ is original_error


def test_wait_query_recovery_starts_a_new_timeout_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = [0.0]
    calls = [0]

    def query() -> str:
        calls[0] += 1
        clock[0] += 20.0
        if calls[0] % 2:
            raise RuntimeQueryError("temporary failure")
        return "RUNNING"

    monkeypatch.setattr(cli_main.time, "monotonic", lambda: clock[0])
    def sleep(seconds: float) -> None:
        clock[0] += seconds

    monkeypatch.setattr(cli_main.time, "sleep", sleep)

    assert cli_main._query_while_waiting("run-1", query) == "RUNNING"
    assert cli_main._query_while_waiting("run-1", query) == "RUNNING"
    assert clock[0] == 81.0


@pytest.mark.parametrize(
    "command",
    [["run", SKILL_NAME], ["input", "receive", "run-1", "--text", "next", "--wait"]],
)
def test_wait_timeout_returns_cli_error_without_traceback(
    monkeypatch: pytest.MonkeyPatch,
    fake_container: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
    command: list[str],
) -> None:
    controller = _FakeController()
    clock = [0.0]

    def fail_status(run_id: str) -> None:
        clock[0] += 60.0
        raise RuntimeQueryError("Runtime query failed: database is locked")

    monkeypatch.setattr(controller, "status", fail_status)
    monkeypatch.setattr(cli_main.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(cli_main.time, "sleep", lambda seconds: None)
    _install_runtime(
        monkeypatch, fake_container, controller,
        worker_process_service=_FakeWorkerProcessService(),
    )

    assert cli_main.main(command) == 1
    captured = capsys.readouterr()
    assert "timeout exhausted (60 s)" in captured.out + captured.err
    assert "database is locked" in captured.out + captured.err
    assert "Traceback" not in captured.err
    assert controller.run_result["status"] == "CREATED"
