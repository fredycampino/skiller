from __future__ import annotations

import json
import time
from dataclasses import replace

from skiller.application.agent.context.agent_context_publisher import (
    AgentContextPublisher,
)
from skiller.application.agent.event.agent_event_publisher import (
    AgentEventPublisher,
)
from skiller.application.agent.mapper.feedback import AgentRunnerFeedback
from skiller.application.agent.tools.tool_execution_list import ToolExecutionList
from skiller.application.agent.tools.tool_execution_list_model import ToolExecution
from skiller.application.agent.tools.tool_manager import (
    ToolManager,
    ToolPrepareFailure,
)
from skiller.domain.event.event_agent_model import (
    ToolApprovalRequestedPayload,
    ToolApprovalResolution,
    ToolApprovalResolvedPayload,
)
from skiller.domain.run.steering_model import SteeringAgentInterrupt, SteeringToolApprovalDecision
from skiller.domain.shared.steering_port import SteeringPort
from skiller.domain.tool.tool_contract import ToolResult, ToolResultStatus
from skiller.domain.tool.tool_execution_model import (
    AgentToolCall,
    AgentToolResult,
    ToolExecutionRequest,
    ToolExecutionResult,
    ToolExecutionResults,
    ToolExecutionStatus,
)
from skiller.domain.tool.tool_process_port import ToolProcessPort

TOOL_POLL_INTERVAL_SECONDS = 0.1


class AgentToolExecutor:
    def __init__(
        self,
        *,
        context_publisher: AgentContextPublisher,
        event_publisher: AgentEventPublisher,
        steering: SteeringPort,
        tool_manager: ToolManager,
        process_runner: ToolProcessPort,
        feedback: AgentRunnerFeedback,
    ) -> None:
        self.context_publisher = context_publisher
        self.event_publisher = event_publisher
        self.steering = steering
        self.tool_manager = tool_manager
        self.process_runner = process_runner
        self.feedback = feedback

    def execute(self, request: ToolExecutionRequest) -> ToolExecutionResults:
        raw_calls = request.response.tool_calls
        if not raw_calls:
            return ToolExecutionResults(items=[])
        if len(raw_calls) > request.max_tool_calls:
            self.context_publisher.publish_tool_limit_feedback(
                request=request, tool_call_count=len(raw_calls)
            )
            return ToolExecutionResults(
                items=[
                    ToolExecutionResult(
                        tool_call_id=request.turn_id,
                        tool="agent",
                        status=ToolExecutionStatus.INVALID,
                    )
                ]
            )

        parent_sequence = self.assistant_message_event(request)
        request = replace(request, parent_sequence=parent_sequence)
        calls = self.tool_manager.prepare_calls(request)
        executions = ToolExecutionList(
            self.process_runner, self.tool_manager, on_resolved=self.tool_approval_resolved_event
        )

        if not executions.build(
            calls,
            request=request,
            on_error=self.prepare_error_event,
        ):
            return executions.results()

        while executions.has_idle():
            executions.run_next(on_run=self.tool_call_event)
            if self.steering.pop(request.context.run_id, SteeringAgentInterrupt):
                return executions.cancel(on_cancel=self.interrupt_tool_calls_event)
        while executions.has_pending():
            if self.steering.pop(request.context.run_id, SteeringAgentInterrupt):
                return executions.cancel(on_cancel=self.interrupt_tool_calls_event)
            if executions.has_pending_approvals():
                decisions = self.steering.pop(request.context.run_id, SteeringToolApprovalDecision)
                if decisions:
                    executions.approvals(
                        item for item in decisions if isinstance(item, SteeringToolApprovalDecision)
                    )
            executions.update(on_complete=self.tool_result_event)
            if executions.has_pending():
                time.sleep(TOOL_POLL_INTERVAL_SECONDS)
        return executions.results()

    def interrupt_tool_calls_event(
        self, request: ToolExecutionRequest, executions: list[ToolExecution]
    ) -> None:
        for execution in executions:
            self.tool_result_event(execution)
        self.context_publisher.publish_interrupt_feedback(request=request)

    def prepare_error_event(self, execution: ToolExecution) -> None:
        failure = execution.call.prepare_result
        if failure.error == ToolPrepareFailure.ARGUMENTS_INVALID:
            self.context_publisher.publish_invalid_tool_call(
                request=execution.request,
                tool_name=failure.tool_name,
                error_message=failure.error_message,
            )
            return
        self.tool_call_event(execution)
        self.tool_result_event(execution)

    def assistant_message_event(self, request: ToolExecutionRequest) -> int | None:
        if not request.response.has_text_content and request.response.usage is None:
            return None
        entry = self.context_publisher.publish_tool_calls_assistant_message(
            context=request.context,
            turn_id=request.turn_id,
            text=request.response.content or "",
            usage=request.response.usage,
        )
        self.event_publisher.emit_assistant_message(
            entry=entry,
            config=request.event_config,
            context_metrics=request.context_metrics,
            generation_metrics=request.response.generation_metrics,
        )
        return entry.sequence

    def tool_call_event(self, execution: ToolExecution) -> None:
        request = execution.request
        call = AgentToolCall(
            turn_id=request.turn_id,
            tool_call_id=execution.call.tool_call_id,
            tool=execution.call.prepare_result.tool_name,
            parent_sequence=request.parent_sequence,
            args=execution.call.args,
        )
        entry = self.context_publisher.publish_tool_call(request=request, tool_call=call)
        self.event_publisher.emit_tool_call(entry=entry, config=request.event_config)

        if execution.approval_id is not None:
            self.event_publisher.emit_tool_approval(
                run_id=request.context.run_id,
                step_id=request.agent_id,
                payload=ToolApprovalRequestedPayload(
                    turn_id=request.turn_id,
                    tool_call_id=call.tool_call_id,
                    tool=call.tool,
                    approval_id=execution.approval_id,
                    args=call.args,
                ),
            )

    def tool_approval_resolved_event(
        self, execution: ToolExecution, resolution: ToolApprovalResolution
    ) -> None:
        if execution.approval_id is None:
            raise ValueError("Missing approval ID for pending tool")
        request = execution.request
        self.event_publisher.emit_tool_approval(
            run_id=request.context.run_id,
            step_id=request.agent_id,
            payload=ToolApprovalResolvedPayload(
                turn_id=request.turn_id,
                tool_call_id=execution.call.tool_call_id,
                tool=execution.call.prepare_result.tool_name,
                approval_id=execution.approval_id,
                resolution=resolution,
            ),
        )

    def tool_result_event(self, execution: ToolExecution) -> None:
        request = execution.request
        if execution.tool_result is None:
            return
        result = self._check_tool_result(
            execution.tool_result, max_bytes=request.max_tool_result_bytes
        )
        tool_result = AgentToolResult(
            turn_id=request.turn_id,
            tool_call_id=execution.call.tool_call_id,
            parent_sequence=request.parent_sequence,
            result=result,
        )
        entry = self.context_publisher.publish_tool_result(request=request, tool_result=tool_result)
        self.event_publisher.emit_tool_result(
            text=result.text, entry=entry, config=request.event_config
        )

    def _check_tool_result(
        self,
        tool_result: ToolResult,
        *,
        max_bytes: int,
    ) -> ToolResult:
        data_bytes = self._tool_result_field_bytes(tool_result.data)
        if data_bytes > max_bytes:
            return ToolResult(
                name=tool_result.name,
                status=ToolResultStatus.FAILED,
                data={},
                text=None,
                error=self.feedback.tool_result_too_large(
                    tool_name=tool_result.name,
                    field="data",
                    max_bytes=max_bytes,
                    actual_bytes=data_bytes,
                ),
            )

        error_bytes = 0
        if tool_result.error is not None:
            error_bytes = self._tool_result_field_bytes(tool_result.error)
        if error_bytes <= max_bytes:
            return tool_result

        return ToolResult(
            name=tool_result.name,
            status=ToolResultStatus.FAILED,
            data={},
            text=None,
            error=self.feedback.tool_result_too_large(
                tool_name=tool_result.name,
                field="error",
                max_bytes=max_bytes,
                actual_bytes=error_bytes,
            ),
        )

    def _tool_result_field_bytes(self, value: object) -> int:
        return len(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8"))
