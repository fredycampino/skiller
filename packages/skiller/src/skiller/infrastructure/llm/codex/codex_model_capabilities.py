from dataclasses import dataclass
from enum import Enum
from typing import ClassVar

from skiller.infrastructure.llm.codex.codex_reasoning import CodexReasoningEffort


class CodexResponsesProtocol(str, Enum):
    GENERIC = "generic"
    LITE = "lite"


@dataclass(frozen=True)
class CodexModelCapabilities:
    protocol: CodexResponsesProtocol
    default_effort: CodexReasoningEffort
    effort_mapping: tuple[str, ...]

    def reasoning_effort(self, effort: int | None) -> str:
        if effort is None:
            return self.default_effort.value
        if type(effort) is not int or not 0 <= effort <= 5:
            raise ValueError("Codex effort must be an integer from 0 to 5")
        if not self.effort_mapping:
            raise ValueError("Codex model has no verified effort mapping")
        return self.effort_mapping[effort]


class CodexModelCapabilitiesResolver:
    _EFFORT_MAPPING: ClassVar[tuple[str, ...]] = (
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
        "max",
    )
    _MODEL_CAPABILITIES: ClassVar[dict[str, CodexModelCapabilities]] = {
        "gpt-6.3-astra": CodexModelCapabilities(
            CodexResponsesProtocol.LITE,
            CodexReasoningEffort.LOW,
            _EFFORT_MAPPING,
        ),
        "gpt-6.2-sol": CodexModelCapabilities(
            CodexResponsesProtocol.LITE,
            CodexReasoningEffort.LOW,
            _EFFORT_MAPPING,
        ),
        "gpt-6.2-astra": CodexModelCapabilities(
            CodexResponsesProtocol.LITE,
            CodexReasoningEffort.LOW,
            _EFFORT_MAPPING,
        ),
        "gpt-6.1-terra": CodexModelCapabilities(
            CodexResponsesProtocol.LITE,
            CodexReasoningEffort.LOW,
            _EFFORT_MAPPING,
        ),
        "gpt-6.1-sol": CodexModelCapabilities(
            CodexResponsesProtocol.LITE,
            CodexReasoningEffort.LOW,
            _EFFORT_MAPPING,
        ),
        "gpt-6-astra": CodexModelCapabilities(
            CodexResponsesProtocol.LITE,
            CodexReasoningEffort.LOW,
            _EFFORT_MAPPING,
        ),
        "gpt-6-luna": CodexModelCapabilities(
            CodexResponsesProtocol.LITE,
            CodexReasoningEffort.MEDIUM,
            _EFFORT_MAPPING,
        ),
        "gpt-5.6-sol": CodexModelCapabilities(
            CodexResponsesProtocol.LITE,
            CodexReasoningEffort.LOW,
            _EFFORT_MAPPING,
        ),
        "gpt-5.6-terra": CodexModelCapabilities(
            CodexResponsesProtocol.LITE,
            CodexReasoningEffort.MEDIUM,
            _EFFORT_MAPPING,
        ),
        "gpt-5.6-luna": CodexModelCapabilities(
            CodexResponsesProtocol.LITE,
            CodexReasoningEffort.MEDIUM,
            _EFFORT_MAPPING,
        ),
    }

    def resolve(self, model: str) -> CodexModelCapabilities:
        capabilities = self._MODEL_CAPABILITIES.get(model)
        if capabilities is not None:
            return capabilities
        protocol = CodexResponsesProtocol.GENERIC
        if model.startswith("gpt-5.6-"):
            protocol = CodexResponsesProtocol.LITE
        return CodexModelCapabilities(protocol, CodexReasoningEffort.MEDIUM, ())
