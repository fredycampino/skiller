from __future__ import annotations

from skiller.application.agent.context.agent_context_manager import AgentContextManager
from skiller.application.agent.context.agent_context_publisher import (
    AgentContextPublisher,
)
from skiller.application.agent.event.agent_event_publisher import AgentEventPublisher
from skiller.application.agent.llmodel.llm_generator import LLMGenerator
from skiller.application.agent.mapper.error_mapper import AgentErrorMapper
from skiller.application.agent.mapper.feedback import AgentRunnerFeedback
from skiller.application.agent.runner_state import (
    AgentRunnerRequest,
    AgentRunnerResult,
    AgentRunnerState,
)
from skiller.application.agent.tools.agent_tool_executor import AgentToolExecutor
from skiller.domain.agent.context.context_store_port import AgentContextStorePort
from skiller.domain.agent.llm.finish_type import LLMFinishType
from skiller.domain.agent.run.loop import AgentLoop
from skiller.domain.agent.run.model import AgentStopReason
from skiller.domain.tool.tool_execution_model import (
    ToolExecutionRequest,
)


class AgentRunner:
    def __init__(
        self,
        *,
        agent_context_store: AgentContextStorePort,
        llm_generator: LLMGenerator,
        context_manager: AgentContextManager,
        error_mapper: AgentErrorMapper,
        feedback: AgentRunnerFeedback,
        context_publisher: AgentContextPublisher,
        event_publisher: AgentEventPublisher,
        tool_execution: AgentToolExecutor,
    ) -> None:
        self.agent_context_store = agent_context_store
        self.llm_generator = llm_generator
        self.context_manager = context_manager
        self.error_mapper = error_mapper
        self.feedback = feedback
        self.context_publisher = context_publisher
        self.event_publisher = event_publisher
        self.tool_execution = tool_execution

    def execute(self, request: AgentRunnerRequest) -> AgentRunnerResult:
        try:
            return self.generate(request)
        finally:
            self.llm_generator.stop()

    def generate(self, request: AgentRunnerRequest) -> AgentRunnerResult:
        config = request.config
        tools_enabled = bool(config.tools)
        context_metrics = config.context_metrics()
        context = self.context_publisher.attach_context(
            agent=request.agent,
        )
        self.context_publisher.publish_user_message(
            context=context,
            text=config.task,
        )

        state = AgentRunnerState()
        turn_loop = AgentLoop(max_turns=config.config.loop.max_turns)

        while turn_loop.has_next():
            if tools_enabled and turn_loop.is_last_turn():
                self.context_publisher.publish_last_turn_warning(
                    context=context,
                )

            context_request = self.context_manager.build_context(
                context=context,
                config=config,
            )
            turn_id = context_request.turn_id
            response = self.llm_generator.generate(
                run_id=context.run_id,
                provider=config.provider_definition,
                request=context_request.llm_request,
            )
            if response.finish_type == LLMFinishType.INTERRUPTED:
                state.finish_interrupted()
                self.event_publisher.emit_interrupted(
                    run_id=context.run_id,
                    step_id=context.agent_id,
                    turn_id=turn_id,
                )
                break
            state.record_llm_response(response)
            if response.finish_type not in {
                LLMFinishType.STOP,
                LLMFinishType.TOOL_CALLS,
            }:
                state.fail_llm_request(
                    self.error_mapper.llm_request(
                        agent_id=context.agent_id,
                        response=response,
                    )
                )
                break

            final_content = response.content
            has_invalid_final_content = final_content is None or not final_content.strip()

            if response.finish_type == LLMFinishType.STOP and has_invalid_final_content:
                error = self.error_mapper.invalid_final_message(
                    agent_id=context.agent_id,
                    response=response,
                )
                state.fail_invalid_final_message(error)
                break

            if response.finish_type == LLMFinishType.STOP:
                assert final_content is not None
                final_text = final_content.strip()
                entry = self.context_publisher.publish_final_assistant_message(
                    context=context,
                    turn_id=turn_id,
                    text=final_text,
                    usage=response.usage,
                )
                self.event_publisher.emit_final_assistant_message(
                    entry=entry,
                    config=config.config.event_output,
                    context_metrics=context_metrics,
                    generation_metrics=response.generation_metrics,
                )
                state.finish_final(final_text)
                turn_loop.advance()
                break

            if not tools_enabled:
                error = self.error_mapper.invalid_final_message(
                    agent_id=context.agent_id,
                    response=response,
                )
                state.fail_invalid_final_message(error)
                break

            allowed_tools = [tool.name for tool in config.tools]
            max_tool_calls = config.config.loop.max_tool_calls
            model = config.model_definition()
            context_config = config.config.context
            tool_execution_request = ToolExecutionRequest(
                context=context,
                turn_id=turn_id,
                response=response,
                allowed_tools=allowed_tools,
                runtime_configs=config.config.tools,
                event_config=config.config.event_output,
                max_tool_calls=max_tool_calls,
                max_tool_result_bytes=context_config.tool_result_max_bytes(
                    model_context_window_tokens=model.context_window_tokens,
                ),
                context_metrics=context_metrics,
                turn_loop=turn_loop,
            )
            tool_execution_results = self.tool_execution.execute(tool_execution_request)
            turn_loop.advance()
            state.record_tool_execution(tool_execution_results)
            if state.finish is None:
                continue
            if state.finish == AgentStopReason.INTERRUPTED:
                self.event_publisher.emit_interrupted(
                    run_id=context.run_id,
                    step_id=context.agent_id,
                    turn_id=turn_id,
                )
                break
            break

        if state.finish is None:
            turn_id = self.agent_context_store.next_turn_id(
                context_id=context.context_id,
            )
            self.context_publisher.publish_user_message(
                context=context,
                text=self.feedback.max_turns_exhausted(),
            )
            state.finish_max_turns_exhausted()
            self.event_publisher.emit_max_turns_exhausted(
                run_id=context.run_id,
                step_id=context.agent_id,
                turn_id=turn_id,
            )

        return AgentRunnerResult(
            context_id=context.context_id,
            final_text=state.final_text,
            turn_count=turn_loop.turn_count,
            tool_call_count=state.tool_call_count,
            finish=state.finish or AgentStopReason.FINAL,
            response_model=state.response_model,
            usage=state.usage,
            generation_metrics=state.generation_metrics,
            context_metrics=context_metrics,
            error=state.error,
        )
