from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum

from stui.adapter.cli_invoker import CliInvoker
from stui.port.waiting_port import WaitingInputAck, WaitingInputStatus


@dataclass(frozen=True)
class CliWaitingAdapter:
    invoker: CliInvoker = field(default_factory=CliInvoker)

    def send_input(self, *, run_id: str, text: str) -> WaitingInputAck:
        normalized_run_id = run_id.strip()
        normalized_text = text.strip()
        if not normalized_run_id:
            return WaitingInputAck(
                status=WaitingInputStatus.REJECTED,
                accepted=False,
                run_id="",
                message="error: run_id is required",
            )
        if not normalized_text:
            return WaitingInputAck(
                status=WaitingInputStatus.REJECTED,
                accepted=False,
                run_id=normalized_run_id,
                message="error: reply text is required",
            )

        completed = self.invoker.run("input", "receive", normalized_run_id, "--text", text)
        payload = _parse_waiting_input_payload(completed.stdout)
        if payload is None:
            return WaitingInputAck(
                status=WaitingInputStatus.ERROR,
                accepted=None,
                run_id=normalized_run_id,
                message="error: runtime command returned an invalid input response",
            )

        if payload.error is not None:
            status = WaitingInputStatus.ERROR
            if not payload.accepted and payload.error.code == WaitingInputErrorCode.INPUT_REJECTED:
                status = WaitingInputStatus.REJECTED
            return WaitingInputAck(
                status=status,
                accepted=payload.accepted,
                run_id=payload.run_id,
                message=f"error: {payload.error.message}",
            )
        if completed.returncode != 0 or not payload.accepted:
            return WaitingInputAck(
                status=WaitingInputStatus.ERROR,
                accepted=payload.accepted,
                run_id=payload.run_id,
                message="error: runtime command returned an inconsistent input response",
            )
        return WaitingInputAck(
            status=WaitingInputStatus.ACCEPTED, accepted=payload.accepted,
            run_id=payload.run_id, message="",
        )


class WaitingInputErrorCode(StrEnum):
    INPUT_REJECTED = "INPUT_REJECTED"
    WORKER_START_FAILED = "WORKER_START_FAILED"
    RUNTIME_QUERY_ERROR = "RUNTIME_QUERY_ERROR"
    RUNTIME_INITIALIZATION_ERROR = "RUNTIME_INITIALIZATION_ERROR"


@dataclass(frozen=True)
class WaitingInputError:
    code: WaitingInputErrorCode
    message: str


@dataclass(frozen=True)
class WaitingInputPayload:
    accepted: bool
    run_id: str
    error: WaitingInputError | None


def _parse_waiting_input_payload(raw: str) -> WaitingInputPayload | None:
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    accepted = payload.get("accepted")
    run_id = payload.get("run_id")
    if not isinstance(accepted, bool) or not isinstance(run_id, str) or not run_id.strip():
        return None
    error = None
    if "error" in payload:
        raw_error = payload["error"]
        if not isinstance(raw_error, dict):
            return None
        message = raw_error.get("message")
        if not isinstance(message, str) or not message.strip():
            return None
        try:
            code = WaitingInputErrorCode(raw_error.get("code"))
        except (ValueError, TypeError):
            return None
        error = WaitingInputError(code=code, message=message.strip())
    return WaitingInputPayload(accepted=accepted, run_id=run_id.strip(), error=error)
