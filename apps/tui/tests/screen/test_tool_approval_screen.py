import asyncio
from unittest.mock import Mock

import pytest
from textual.widgets import Static

from apps.tui.tests.support import (
    FakeAgentPort,
    NeverCalledRunPort,
    NeverCalledWaitingPort,
    build_viewmodel,
)
from stui.port.agent_port import ToolApprovalDecision
from stui.port.event_models import (
    AgentToolApprovalRequestedPayload,
    AgentToolApprovalResolvedPayload,
    LogEvent,
    LogEventType,
    ToolApprovalResolution,
)
from stui.port.run_port import CommandAck, CommandAckStatus
from stui.screen.console_screen import ConsoleScreen

pytestmark = pytest.mark.unit


def event(sequence, kind, payload):
    return LogEvent(
        sequence, str(sequence), "run", kind, "agent", "agent", None, "2026-01-01", payload
    )


@pytest.mark.parametrize("allow", [False, True])
def test_dialog_submits_once_and_waits_for_matching_resolution(allow):
    async def run():
        port = FakeAgentPort()
        port.decide_tool_approval = Mock(return_value=CommandAck(CommandAckStatus.ACCEPTED, "run"))
        vm = build_viewmodel(
            run_port=NeverCalledRunPort(), waiting_port=NeverCalledWaitingPort(), agent_port=port
        )
        app = ConsoleScreen(viewmodel=vm)
        async with app.run_test(size=(90, 34)) as pilot:
            args = {"command": "ls [abc]", "timeout": 30}
            request = event(
                1,
                LogEventType.AGENT_TOOL_APPROVAL_REQUESTED,
                AgentToolApprovalRequestedPayload("turn", "call", "oneshot", "id", args),
            )
            vm.notify([request])
            await pilot.pause()
            assert app.focused.id == "approval-deny"
            details = str(app.query_one("#approval-details", Static).content)
            assert app.query_one("#approval-scroll").size.height >= 2
            assert "$ ls [abc]" in details and "30" in details
            if allow:
                await pilot.press("right")
            await pilot.press("enter")
            await pilot.pause()
            decision = ToolApprovalDecision.APPROVE if allow else ToolApprovalDecision.DENY
            port.decide_tool_approval.assert_called_once_with("run", "id", decision)
            assert app.state.tool_approval.submitted
            resolution = ToolApprovalResolution.APPROVED if allow else ToolApprovalResolution.DENIED
            resolved = event(
                2,
                LogEventType.AGENT_TOOL_APPROVAL_RESOLVED,
                AgentToolApprovalResolvedPayload("turn", "call", "oneshot", "id", resolution),
            )
            vm.notify([request, resolved])
            await pilot.pause()
            assert not app.query_one("#tool-approval").display
            assert app.focused.id == "prompt"

    asyncio.run(run())
