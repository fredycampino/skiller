from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass

import pytest

from stui.adapter.cli_waiting_adapter import CliWaitingAdapter
from stui.port.waiting_port import WaitingInputStatus

pytestmark = pytest.mark.unit


@dataclass
class FakeInvoker:
    completed: subprocess.CompletedProcess[str]

    def run(self, *args: str) -> subprocess.CompletedProcess[str]:
        _ = args
        return self.completed


def test_cli_waiting_adapter_rejects_empty_run_id() -> None:
    adapter = CliWaitingAdapter()

    result = adapter.send_input(run_id="", text="hello")

    assert result.status == WaitingInputStatus.REJECTED
    assert result.message == "error: run_id is required"


def test_cli_waiting_adapter_rejects_empty_text() -> None:
    adapter = CliWaitingAdapter()

    result = adapter.send_input(run_id="run-1234", text="   ")

    assert result.status == WaitingInputStatus.REJECTED
    assert result.message == "error: reply text is required"


def test_cli_waiting_adapter_accepts_response(monkeypatch: pytest.MonkeyPatch) -> None:
    _ = monkeypatch
    adapter = CliWaitingAdapter(
        invoker=FakeInvoker(
            subprocess.CompletedProcess(
            args=["python", "-m", "skiller"],
            returncode=0,
            stdout='{"accepted": true, "run_id": "run-1234"}',
            stderr="",
        ))
    )
    result = adapter.send_input(run_id="run-1234", text="hello")

    assert result.status == WaitingInputStatus.ACCEPTED
    assert result.run_id == "run-1234"


def test_cli_waiting_adapter_maps_rejection(monkeypatch: pytest.MonkeyPatch) -> None:
    _ = monkeypatch
    adapter = CliWaitingAdapter(
        invoker=FakeInvoker(
            subprocess.CompletedProcess(
            args=["python", "-m", "skiller"],
            returncode=1,
            stdout=json.dumps({
                "accepted": False, "run_id": "run-1234",
                "error": {"code": "INPUT_REJECTED", "message": "no waiting input"},
            }),
            stderr="",
        ))
    )
    result = adapter.send_input(run_id="run-1234", text="hello")

    assert result.status == WaitingInputStatus.REJECTED
    assert result.message == "error: no waiting input"


@pytest.mark.parametrize(
    ("accepted", "code"),
    [(True, "WORKER_START_FAILED"), (False, "RUNTIME_QUERY_ERROR"),
     (False, "RUNTIME_INITIALIZATION_ERROR"), (True, "INPUT_REJECTED")],
)
def test_cli_waiting_adapter_maps_runtime_failure_to_error(accepted: bool, code: str) -> None:
    adapter = CliWaitingAdapter(invoker=FakeInvoker(subprocess.CompletedProcess(
        args=[], returncode=1,
        stdout=json.dumps({
            "accepted": accepted, "run_id": "run-1234",
            "error": {"code": code, "message": "Runtime failure"},
        }), stderr="",
    )))

    result = adapter.send_input(run_id="run-1234", text="hello")

    assert result.status == WaitingInputStatus.ERROR
    assert result.run_id == "run-1234"
    assert result.message == "error: Runtime failure"
    assert result.accepted is accepted


@pytest.mark.parametrize("error", [
    "old string format", {}, {"code": "INPUT_REJECTED"},
    {"code": "UNKNOWN", "message": "detail"},
    {"code": "INPUT_REJECTED", "message": ""},
])
def test_cli_waiting_adapter_rejects_malformed_error(error: object) -> None:
    adapter = CliWaitingAdapter(invoker=FakeInvoker(subprocess.CompletedProcess(
        args=[], returncode=1,
        stdout=json.dumps({"accepted": False, "run_id": "run-1234", "error": error}),
        stderr="",
    )))
    result = adapter.send_input(run_id="run-1234", text="hello")
    assert result.status == WaitingInputStatus.ERROR

    assert result.accepted is None
    assert result.message == "error: runtime command returned an invalid input response"
