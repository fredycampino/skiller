import asyncio
from unittest.mock import Mock

import pytest

from stui.port.agent_port import ToolApprovalDecision
from stui.port.event_models import (
    AgentLifecyclePayload,
    AgentStopReason,
    AgentToolApprovalRequestedPayload,
    AgentToolApprovalResolvedPayload,
    LogEvent,
    LogEventType,
    ToolApprovalResolution,
)
from stui.port.run_port import CommandAck, CommandAckStatus
from stui.usecase.tool_approval_use_case import DecideToolApprovalUseCase, pending_approval
from stui.viewmodel.console_screen_state import ConsoleScreenState, ToolApprovalState

pytestmark = pytest.mark.unit


def test_pending_requests_advance_by_id_and_clear_on_interrupt() -> None:
    events = [
        LogEvent(
            i,
            str(i),
            "run",
            LogEventType.AGENT_TOOL_APPROVAL_REQUESTED,
            "agent",
            "agent",
            None,
            "now",
            AgentToolApprovalRequestedPayload("turn", key, "oneshot", key, {"command": "pwd"}),
        )
        for i, key in enumerate(("a", "b"), 1)
    ]
    first = pending_approval(events, None)
    assert first.approval_id == "a"
    events.append(
        LogEvent(
            3,
            "3",
            "run",
            LogEventType.AGENT_TOOL_APPROVAL_RESOLVED,
            "agent",
            "agent",
            None,
            "now",
            AgentToolApprovalResolvedPayload(
                "turn", "a", "oneshot", "a", ToolApprovalResolution.DENIED
            ),
        )
    )
    second = pending_approval(events, first)
    assert second.approval_id == "b"
    events.append(
        LogEvent(
            4,
            "4",
            "run",
            LogEventType.AGENT_INTERRUPTED,
            "agent",
            "agent",
            None,
            "now",
            AgentLifecyclePayload("turn", AgentStopReason.INTERRUPTED),
        )
    )
    assert pending_approval(events, second) is None


def test_failed_submission_allows_retry_but_enqueued_decision_cannot_be_repeated() -> None:
    port = Mock()
    port.decide_tool_approval.side_effect = [
        CommandAck(CommandAckStatus.ERROR, "run", "failed"),
        CommandAck(CommandAckStatus.ACCEPTED, "run"),
    ]
    use_case = DecideToolApprovalUseCase(port)
    state = ConsoleScreenState(tool_approval=ToolApprovalState("run", "a", "$ pwd"))

    def submit():
        asyncio.run(
            use_case.execute(
                state=state,
                approval=state.tool_approval,
                decision=ToolApprovalDecision.DENY,
                on_state_changed=Mock(),
            )
        )

    submit()
    assert state.tool_approval.error == "failed"
    assert not state.tool_approval.submitted
    submit()
    submit()
    assert state.tool_approval.submitted
    assert port.decide_tool_approval.call_count == 2
