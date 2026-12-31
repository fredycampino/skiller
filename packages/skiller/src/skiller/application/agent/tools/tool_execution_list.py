import time
from collections import deque
from collections.abc import Callable, Iterable
from uuid import uuid4

from skiller.application.agent.tools.tool_execution_list_model import (
    ToolExecution,
    ToolExecutionState,
)
from skiller.application.agent.tools.tool_manager import (
    PreparedTool,
    ToolCallRequest,
    ToolManager,
)
from skiller.domain.event.event_agent_model import ToolApprovalResolution
from skiller.domain.run.steering_model import SteeringToolApprovalDecision, ToolApprovalDecision
from skiller.domain.tool.tool_contract import (
    ProcessTool,
    ToolPolicyStatus,
    ToolResult,
    ToolResultStatus,
)
from skiller.domain.tool.tool_execution_model import (
    ToolExecutionRequest,
    ToolExecutionResult,
    ToolExecutionResults,
    ToolExecutionStatus,
)
from skiller.domain.tool.tool_process_model import (
    ToolProcessStartFailed,
    ToolProcessTimedOut,
    ToolProcessWaitFailed,
)
from skiller.domain.tool.tool_process_port import ToolProcessPort


class ToolExecutionList:
    def __init__(
        self,
        process_runner: ToolProcessPort,
        tool_manager: ToolManager,
        *,
        on_resolved: Callable[[ToolExecution, ToolApprovalResolution], None],
    ) -> None:
        self.on_resolved = on_resolved
        self.process_runner = process_runner
        self.tool_manager = tool_manager
        self.items: list[ToolExecution] = []
        self._idle: deque[ToolExecution] = deque()
        self._completed: deque[ToolExecution] = deque()

    def build(
        self,
        calls: list[ToolCallRequest],
        *,
        request: ToolExecutionRequest,
        on_error: Callable[[ToolExecution], None],
    ) -> bool:
        if self.has_pending():
            raise ValueError("Cannot reset executions while tools are running")
        self._idle.clear()
        self._completed.clear()
        self.items = []
        for call in calls:
            execution = ToolExecution(request=request, call=call)
            self.items.append(execution)
            if execution.status == ToolExecutionState.IDLE:
                self._idle.append(execution)
                continue
            on_error(execution)
            if execution.result is not None and execution.result.status.is_terminal():
                return False
        return True

    def has_idle(self) -> bool:
        return bool(self._idle)

    def run_next(self, on_run: Callable[[ToolExecution], None]) -> None:
        if not self._idle:
            return
        execution = self._idle[0]
        prepared = execution.prepared
        if prepared is None:
            raise ValueError("Execution has no prepared tool")

        if prepared.policy_status == ToolPolicyStatus.WAIT_APPROVAL:
            execution.status = ToolExecutionState.WAIT_APPROVAL
            execution.approval_id = uuid4().hex
        on_run(execution)
        self._idle.popleft()
        if execution.status != ToolExecutionState.WAIT_APPROVAL:
            self._start_execution(execution, prepared)

    def has_pending_approvals(self) -> bool:
        return any(item.status == ToolExecutionState.WAIT_APPROVAL for item in self.items)

    def approvals(self, decisions: Iterable[SteeringToolApprovalDecision]) -> None:
        pending = {
            item.approval_id: item
            for item in self.items
            if item.status == ToolExecutionState.WAIT_APPROVAL
        }
        for decision in decisions:
            execution = pending.pop(decision.approval_id, None)
            if execution is None:
                continue
            prepared = execution.prepared
            if prepared is None:
                raise ValueError("Execution has no prepared tool")
            if decision.decision == ToolApprovalDecision.APPROVE:
                self.on_resolved(execution, ToolApprovalResolution.APPROVED)
                self._start_execution(execution, prepared)
            else:
                self.on_resolved(execution, ToolApprovalResolution.DENIED)
                execution.fail("approval_denied", "Tool execution denied by user")
                self._completed.append(execution)
            execution.approval_id = None

    def _start_execution(self, execution: ToolExecution, prepared: PreparedTool) -> None:
        if isinstance(prepared.tool, ProcessTool):
            self._run_process(execution, prepared)
        else:
            self._run_direct(execution, prepared)
        if execution.status == ToolExecutionState.EXECUTED:
            self._completed.append(execution)

    def _run_direct(self, execution: ToolExecution, prepared: PreparedTool) -> None:
        execution.status = ToolExecutionState.RUNNING
        result = self.tool_manager.execute_direct_tool(prepared)
        execution.complete(result)

    def _run_process(self, execution: ToolExecution, prepared: PreparedTool) -> None:
        try:
            process_request = prepared.tool.call(config=prepared.config, request=prepared.request)
        except (RuntimeError, ValueError) as error:
            execution.fail("process_request_failed", str(error))
            return

        started_at = time.monotonic()
        started = self.process_runner.popen(process_request)
        if isinstance(started, ToolProcessStartFailed):
            execution.fail("process_start_failed", started.error)
            return

        execution.process = started.handle
        execution.timeout = process_request.timeout
        if process_request.timeout is not None:
            execution.deadline = started_at + process_request.timeout
        execution.status = ToolExecutionState.RUNNING

    def has_pending(self) -> bool:
        """Pending approvals, active processes or results awaiting delivery."""
        return bool(self._completed) or any(
            item.status in {ToolExecutionState.WAIT_APPROVAL, ToolExecutionState.RUNNING}
            for item in self.items
        )

    def update(self, on_complete: Callable[[ToolExecution], None]) -> None:
        for execution in self.items:
            if execution.status != ToolExecutionState.RUNNING or execution.process is None:
                continue
            self._collect(execution)
            if execution.status == ToolExecutionState.EXECUTED:
                self._completed.append(execution)

        while self._completed:
            on_complete(self._completed[0])
            self._completed.popleft()

    def _collect(self, execution: ToolExecution) -> None:
        outcome = self.process_runner.poll_result(execution.process, deadline=execution.deadline)
        if outcome is None:
            return
        if isinstance(outcome, ToolProcessWaitFailed):
            execution.fail("process_wait_failed", outcome.error)
            return
        if isinstance(outcome, ToolProcessTimedOut):
            name = execution.call.prepare_result.tool_name
            timeout = ToolResult(
                name=name,
                status=ToolResultStatus.TIMEOUT,
                data={"error": "timeout", "timeout": execution.timeout},
                text=None,
                error=f"Tool '{name}' timed out after {execution.timeout}s",
            )
            execution.complete(timeout)
            return

        result = execution.prepared.tool.result(outcome.output)
        execution.complete(result)

    def cancel(
        self, on_cancel: Callable[[ToolExecutionRequest, list[ToolExecution]], None]
    ) -> ToolExecutionResults:
        if not self.has_idle() and not self.has_pending():
            return self.results()

        request = self.items[0].request
        self._idle.clear()
        self.items = [item for item in self.items if item.status != ToolExecutionState.IDLE]
        for execution in self.items:
            if execution.status == ToolExecutionState.WAIT_APPROVAL:
                execution.approval_id = None
            elif execution.status == ToolExecutionState.RUNNING:
                self.process_runner.terminate(execution.process)
            else:
                continue
            execution.complete(
                ToolResult(
                    name=execution.call.prepare_result.tool_name,
                    status=ToolResultStatus.INTERRUPTED,
                    data={"error": "interrupted"},
                    text=None,
                    error="Tool execution interrupted by user",
                )
            )
            self._completed.append(execution)

        on_cancel(request, list(self._completed))
        self._completed.clear()
        results = self.results()
        if not results.is_interrupted():
            results.items.append(
                ToolExecutionResult(
                    tool_call_id=request.turn_id,
                    tool="agent",
                    status=ToolExecutionStatus.INTERRUPTED,
                )
            )
        return results

    def results(self) -> ToolExecutionResults:
        return ToolExecutionResults(
            items=[item.result for item in self.items if item.result is not None]
        )
