from typing import overload

from skiller.domain.agent.llm.client_resolver import LLMClientResolver
from skiller.domain.agent.llm.port import LLMPort, ResolvedLLMPort
from skiller.domain.agent.llm.provider_bedrock import BedrockLLMRequest
from skiller.domain.agent.llm.provider_catalog import (
    BedrockLLMProviderDefinition,
    CodexLLMProviderDefinition,
    LLMProviderDefinition,
    OllamaLLMProviderDefinition,
    OpenAILLMProviderDefinition,
)
from skiller.domain.agent.llm.provider_codex import CodexLLMRequest
from skiller.domain.agent.llm.provider_ollama import OllamaLLMRequest
from skiller.domain.agent.llm.request import OpenAILLMRequest


class LLMClientResolveFactory(LLMClientResolver):
    def __init__(self, *, client_resolver: LLMClientResolver) -> None:
        self.client_resolver = client_resolver
        self.clients: dict[str, tuple[LLMProviderDefinition, ResolvedLLMPort]] = {}

    def __getstate__(self) -> dict[str, object]:
        # SDK clients and their sessions belong to the process that created them.
        return {"client_resolver": self.client_resolver, "clients": {}}

    @overload
    def resolve(self, provider: OpenAILLMProviderDefinition) -> LLMPort[OpenAILLMRequest]: ...

    @overload
    def resolve(self, provider: CodexLLMProviderDefinition) -> LLMPort[CodexLLMRequest]: ...

    @overload
    def resolve(self, provider: BedrockLLMProviderDefinition) -> LLMPort[BedrockLLMRequest]: ...

    @overload
    def resolve(self, provider: OllamaLLMProviderDefinition) -> LLMPort[OllamaLLMRequest]: ...

    @overload
    def resolve(self, provider: LLMProviderDefinition) -> ResolvedLLMPort: ...

    def resolve(self, provider: LLMProviderDefinition) -> ResolvedLLMPort:
        cached = self.clients.get(provider.name)
        if cached is not None and cached[0] == provider:
            return cached[1]

        client = self.client_resolver.resolve(provider)
        self.clients[provider.name] = (provider, client)
        return client
