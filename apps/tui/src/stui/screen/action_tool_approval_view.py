from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.widgets import Button, Static

from stui.di.strings import TuiStrings
from stui.port.agent_port import ToolApprovalDecision
from stui.viewmodel.console_screen_state import ToolApprovalState


class ActionToolApprovalView(Vertical):
    class Decided(Message):
        def __init__(self, approval: ToolApprovalState, decision: ToolApprovalDecision) -> None:
            super().__init__()
            self.approval = approval
            self.decision = decision

    def __init__(self, *, strings: TuiStrings) -> None:
        super().__init__(id="tool-approval")
        self.strings = strings
        self.approval: ToolApprovalState | None = None
        self.display = False

    def compose(self) -> ComposeResult:
        yield Static(self.strings.tool_approval_title)
        yield VerticalScroll(Static(id="approval-details", markup=False), id="approval-scroll")
        yield Horizontal(
            Button(self.strings.tool_approval_deny, id="approval-deny", compact=True),
            Static("", id="approval-spacer"),
            Button(self.strings.tool_approval_allow, id="approval-allow", compact=True),
            id="approval-actions",
        )

    def set_state(self, approval: ToolApprovalState | None) -> None:
        if self.approval == approval:
            return
        self.approval = approval
        self.display = approval is not None
        if approval is None:
            return
        details = Text(approval.details)
        if approval.error:
            details.append("\n" + approval.error, style="bold red")
        self.query_one("#approval-details", Static).update(details)
        self.query_one("#approval-scroll", VerticalScroll).scroll_home(animate=False)
        for button in self.query(Button):
            button.disabled = approval.submitted
        if not approval.submitted:
            self.query_one("#approval-deny", Button).focus()

    @on(Button.Pressed)
    def decide(self, event: Button.Pressed) -> None:
        event.stop()
        if self.approval is None or self.approval.submitted:
            return
        decision = (
            ToolApprovalDecision.APPROVE
            if event.button.id == "approval-allow"
            else ToolApprovalDecision.DENY
        )
        self.post_message(self.Decided(self.approval, decision))
