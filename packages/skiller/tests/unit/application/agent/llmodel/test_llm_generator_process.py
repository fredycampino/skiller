from unittest.mock import create_autospec

import pytest

from skiller.application.agent.llmodel.llm_generate_executor import LLMGenerateExecutor
from skiller.application.agent.llmodel.llm_generator_process import LLMGeneratorProcess
from skiller.domain.agent.llm.finish_type import LLMFinishType
from skiller.domain.agent.llm.model import LLMResponse, LLMUsage, LLMUserMessage
from skiller.domain.agent.llm.provider_catalog import CodexLLMProviderDefinition, LLMModelDefinition
from skiller.domain.agent.llm.provider_codex import CodexLLMRequest
from skiller.domain.run.steering_model import SteeringAgentInterrupt
from skiller.domain.shared.steering_port import SteeringPort

pytestmark = pytest.mark.unit
MODEL = LLMModelDefinition(model="model", context_window_tokens=1000, max_output_tokens=None)
PROVIDER = CodexLLMProviderDefinition(
    name="codex",
    models=(MODEL,),
    enabled=True,
    timeout_seconds=30,
    credentials_file="unused",
    parallel_tool_calls=False,
)
REQUEST = CodexLLMRequest(
    model=MODEL,
    messages=(LLMUserMessage("hello"),),
    session_id="session",
    parallel_tool_calls=False,
)


def test_pending_interrupt_prevents_generation() -> None:
    executor = create_autospec(LLMGenerateExecutor, instance=True)
    steering = create_autospec(SteeringPort, instance=True)
    steering.pop.return_value = [SteeringAgentInterrupt()]
    generator = LLMGeneratorProcess(executor=executor, steering=steering)
    response = generator.generate(run_id="run", provider=PROVIDER, request=REQUEST)
    assert response.finish_type == LLMFinishType.INTERRUPTED
    executor.start.assert_not_called()
    steering.pop.assert_called_once_with("run", SteeringAgentInterrupt)
    generator.generate(run_id="next-run", provider=PROVIDER, request=REQUEST)
    steering.pop.assert_called_with("next-run", SteeringAgentInterrupt)


@pytest.mark.parametrize("completed", [False, True])
def test_interrupt_discards_response_and_stops_polling(completed: bool) -> None:
    executor = create_autospec(LLMGenerateExecutor, instance=True)
    steering = create_autospec(SteeringPort, instance=True)
    steering.pop.side_effect = [[], [SteeringAgentInterrupt()]]
    response = LLMResponse(
        model=MODEL, finish_type=LLMFinishType.STOP, generation_metrics=None, content="late"
    )
    executor.poll.return_value = response if completed else None
    generator = LLMGeneratorProcess(executor=executor, steering=steering)
    result = generator.generate(run_id="run", provider=PROVIDER, request=REQUEST)
    assert result.finish_type == LLMFinishType.INTERRUPTED
    assert result.content is None
    executor.stop.assert_called_once_with()
    executor.start.assert_called_once_with(PROVIDER, REQUEST)


def test_poll_until_complete_preserves_usage_and_client() -> None:
    executor = create_autospec(LLMGenerateExecutor, instance=True)
    steering = create_autospec(SteeringPort, instance=True)
    steering.pop.return_value = []
    usage = LLMUsage(
        prompt_tokens=3,
        estimated_system_tokens=None,
        output_tokens=2,
        total_tokens=5,
        cache_read_tokens=None,
        cache_write_tokens=None,
        provider=None,
        model=None,
    )
    response = LLMResponse(
        model=MODEL,
        finish_type=LLMFinishType.STOP,
        generation_metrics=None,
        content="ok",
        usage=usage,
    )
    executor.poll.side_effect = [None, response]
    generator = LLMGeneratorProcess(executor=executor, steering=steering)
    result = generator.generate(run_id="run", provider=PROVIDER, request=REQUEST)
    assert result.content == "ok"
    assert result.usage.provider == PROVIDER.name
    assert result.usage.model == MODEL.value
    assert result.usage.total_tokens == 5
    executor.stop.assert_not_called()


def test_steering_failure_stops_pending_generation() -> None:
    executor = create_autospec(LLMGenerateExecutor, instance=True)
    steering = create_autospec(SteeringPort, instance=True)
    steering.pop.side_effect = [[], OSError("unavailable")]
    executor.poll.return_value = None
    generator = LLMGeneratorProcess(executor=executor, steering=steering)
    with pytest.raises(OSError, match="unavailable"):
        generator.generate(run_id="run", provider=PROVIDER, request=REQUEST)
    executor.stop.assert_called_once_with()
