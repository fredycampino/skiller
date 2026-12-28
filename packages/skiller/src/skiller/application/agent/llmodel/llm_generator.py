from typing import Protocol

from skiller.domain.agent.llm.model import LLMResponse
from skiller.domain.agent.llm.provider_catalog import LLMProviderDefinition
from skiller.domain.agent.llm.request import LLMRequest


class LLMGenerator(Protocol):
    def generate(
        self,
        *,
        run_id: str,
        provider: LLMProviderDefinition,
        request: LLMRequest,
    ) -> LLMResponse: ...

    def stop(self) -> None: ...
