from dataclasses import replace

from skiller.application.agent.llmodel.llm_generate_executor import LLMGenerateExecutor
from skiller.application.agent.llmodel.llm_generator import LLMGenerator
from skiller.domain.agent.llm.finish_type import LLMFinishType
from skiller.domain.agent.llm.model import LLMResponse
from skiller.domain.agent.llm.provider_catalog import LLMProviderDefinition
from skiller.domain.agent.llm.request import LLMRequest
from skiller.domain.run.steering_model import SteeringAgentInterrupt
from skiller.domain.shared.steering_port import SteeringPort

LLM_POLL_INTERVAL_SECONDS = 0.1


class LLMGeneratorProcess(LLMGenerator):
    def __init__(self, *, executor: LLMGenerateExecutor, steering: SteeringPort) -> None:
        self.executor = executor
        self.steering = steering

    def generate(
        self,
        *,
        run_id: str,
        provider: LLMProviderDefinition,
        request: LLMRequest,
    ) -> LLMResponse:
        interrupted = LLMResponse(
            model=request.model,
            finish_type=LLMFinishType.INTERRUPTED,
            generation_metrics=None,
        )
        if self.steering.pop(run_id, SteeringAgentInterrupt):
            return interrupted

        self.executor.start(provider, request)
        try:
            while True:
                response = self.executor.poll(LLM_POLL_INTERVAL_SECONDS)
                if self.steering.pop(run_id, SteeringAgentInterrupt):
                    self.executor.stop()
                    return interrupted
                if response is not None:
                    break
        except Exception:
            self.executor.stop()
            raise

        if response.usage is None:
            return response
        usage = replace(response.usage, provider=provider.name, model=response.model.value)
        return replace(response, usage=usage)

    def stop(self) -> None:
        self.executor.stop()
