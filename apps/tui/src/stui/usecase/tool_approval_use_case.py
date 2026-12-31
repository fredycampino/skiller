import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass, replace

from stui.port.agent_port import AgentPort, ToolApprovalDecision
from stui.port.event_models import (
    AgentToolApprovalRequestedPayload,
    AgentToolApprovalResolvedPayload,
    LogEvent,
    LogEventType,
)
from stui.port.run_port import CommandAckStatus
from stui.viewmodel.console_screen_state import ConsoleScreenState, ToolApprovalState


def pending_approval(
    events: list[LogEvent], current: ToolApprovalState | None
) -> ToolApprovalState | None:
    pending: dict[str, AgentToolApprovalRequestedPayload] = {}
    if not events:
        return None
    ordered = sorted(events, key=lambda event: event.sequence)
    run_id = ordered[-1].run_id
    for event in ordered:
        if event.run_id != run_id:
            continue
        payload = event.payload
        if isinstance(payload, AgentToolApprovalRequestedPayload):
            pending[payload.approval_id] = payload
        elif isinstance(payload, AgentToolApprovalResolvedPayload):
            pending.pop(payload.approval_id, None)
        elif event.event_type in {
            LogEventType.AGENT_INTERRUPTED,
            LogEventType.RUN_FINISHED,
            LogEventType.STEP_ERROR,
            LogEventType.STEP_SUCCESS,
            LogEventType.OBSERVER_LOOP_ERROR,
        }:
            pending.clear()
    if not pending:
        return None
    request = next(iter(pending.values()))
    if current and (current.run_id, current.approval_id) == (run_id, request.approval_id):
        return current
    args = request.args.copy()
    command = args.pop("command", None)
    if isinstance(command, str) and command.isprintable():
        details = f"$ {command}"
        if args:
            details += "\n" + json.dumps(args)
    else:
        details = f"{request.tool} {json.dumps(request.args)}"
    return ToolApprovalState(run_id, request.approval_id, details)


@dataclass(frozen=True)
class DecideToolApprovalUseCase:
    agent_port: AgentPort

    async def execute(
        self,
        *,
        state: ConsoleScreenState,
        approval: ToolApprovalState,
        decision: ToolApprovalDecision,
        on_state_changed: Callable[[], None],
    ) -> None:
        if state.tool_approval != approval or approval.submitted:
            return
        sending = replace(approval, submitted=True, error="")
        state.tool_approval = sending
        on_state_changed()
        try:
            ack = await asyncio.to_thread(
                self.agent_port.decide_tool_approval,
                approval.run_id,
                approval.approval_id,
                decision,
            )
        except OSError as exc:
            error = str(exc)
        else:
            if ack.status == CommandAckStatus.ACCEPTED:
                return
            error = ack.message or "Tool decision rejected"
        if state.tool_approval is sending:
            state.tool_approval = replace(approval, error=error)
            on_state_changed()
