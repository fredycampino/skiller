from dataclasses import dataclass
from enum import Enum

from skiller.application.agent.tools.tool_manager import (
    PreparedTool,
    ToolCallRequest,
    ToolPrepareFailure,
)
from skiller.domain.tool.tool_contract import ToolResult, ToolResultStatus
from skiller.domain.tool.tool_execution_model import (
    ToolExecutionRequest,
    ToolExecutionResult,
    ToolExecutionStatus,
)
from skiller.domain.tool.tool_process_model import ToolProcessHandle


class ToolExecutionState(str, Enum):
    IDLE = "idle"
    WAIT_APPROVAL = "wait_approval"
    RUNNING = "running"
    EXECUTED = "executed"


@dataclass
class ToolExecution:
    request: ToolExecutionRequest
    call: ToolCallRequest
    status: ToolExecutionState = ToolExecutionState.IDLE
    result: ToolExecutionResult | None = None
    tool_result: ToolResult | None = None
    approval_id: str | None = None
    process: ToolProcessHandle | None = None
    deadline: float | None = None
    timeout: int | float | None = None

    def __post_init__(self) -> None:
        preparation = self.call.prepare_result
        name = preparation.tool_name
        error = preparation.error
        if error is None:
            return

        if error in {ToolPrepareFailure.REQUEST_INVALID, ToolPrepareFailure.POLICY_BLOCKED}:
            self.fail(error.value, preparation.error_message)
            return

        self.result = ToolExecutionResult(
            tool_call_id=self.call.tool_call_id,
            tool=name,
            status=ToolExecutionStatus.INVALID
            if error == ToolPrepareFailure.ARGUMENTS_INVALID
            else ToolExecutionStatus(error.value),
            error_message=preparation.error_message,
        )
        self.status = ToolExecutionState.EXECUTED

    @property
    def prepared(self) -> PreparedTool | None:
        return self.call.prepare_result.prepared

    def fail(self, code: str, message: str | None) -> None:
        failure = ToolResult(
            name=self.call.prepare_result.tool_name,
            status=ToolResultStatus.FAILED,
            data={"error": code},
            text=None,
            error=message,
        )
        self.complete(failure)

    def complete(self, result: ToolResult) -> None:
        self.tool_result = result
        self.result = ToolExecutionResult(
            tool_call_id=self.call.tool_call_id,
            tool=self.call.prepare_result.tool_name,
            status=ToolExecutionStatus.INTERRUPTED
            if result.status == ToolResultStatus.INTERRUPTED
            else ToolExecutionStatus.EXECUTED,
        )
        self.status = ToolExecutionState.EXECUTED
