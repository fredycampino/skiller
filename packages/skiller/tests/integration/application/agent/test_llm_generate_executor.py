import os
import time
from multiprocessing import active_children
from pathlib import Path
from unittest.mock import create_autospec

import pytest

from skiller.application.agent.llmodel.llm_client_resolve_factory import LLMClientResolveFactory
from skiller.application.agent.llmodel.llm_generate_executor import LLMGenerateExecutor
from skiller.application.agent.llmodel.llm_generator_process import LLMGeneratorProcess
from skiller.domain.agent.llm.finish_type import LLMFinishType
from skiller.domain.agent.llm.model import LLMResponse, LLMToolChoiceMode, LLMUserMessage
from skiller.domain.agent.llm.provider_catalog import (
    CodexLLMProviderDefinition,
    LLMProviderDefinition,
    OpenAILLMProviderDefinition,
)
from skiller.domain.agent.llm.provider_codex import CodexLLMRequest
from skiller.domain.agent.llm.request import LLMRequest, OpenAILLMRequest
from skiller.domain.run.steering_model import SteeringAgentInterrupt
from skiller.domain.shared.steering_port import SteeringPort
from skiller.infrastructure.llm.default_llm_client_resolver import DefaultLLMClientResolver
from skiller.infrastructure.llm.defaults.fake_llm_port import FAKE_LLM_MODEL
from skiller.infrastructure.llm.openai.openai_api_key_datasource import OpenAIApiKeyDatasource

pytestmark = pytest.mark.integration

PROVIDER = OpenAILLMProviderDefinition(
    name="test",
    timeout_seconds=10,
    models=(FAKE_LLM_MODEL,),
    enabled=True,
    base_url="http://localhost",
    temperature=0,
    top_p=1,
    parallel_tool_calls=False,
    tool_choice=LLMToolChoiceMode.AUTO,
    api_key_source=None,
    options={},
)


class _Resolver:
    def __init__(self, marker: Path) -> None:
        self.marker = marker

    def resolve(self, provider: LLMProviderDefinition) -> "_Client":
        return _Client(self.marker, provider.name)


class _Client:
    def __init__(self, marker: Path, name: str) -> None:
        self.marker = marker
        self.name = name
        self.pid = os.getpid()
        self.count = 0

    def generate(self, request: LLMRequest) -> LLMResponse:
        self.count += 1
        if request.messages == (LLMUserMessage("block"),):
            self.marker.write_text(str(self.pid))
            time.sleep(60)
        if request.messages == (LLMUserMessage("crash"),):
            os._exit(1)
        if request.messages == (LLMUserMessage("error"),):
            raise ValueError("invalid request")
        return LLMResponse(
            model=request.model,
            content=f"{self.pid}:{self.name}:{self.count}",
            generation_metrics=None,
            finish_type=LLMFinishType.STOP,
        )


def _request(text: str) -> LLMRequest:
    return OpenAILLMRequest(
        model=FAKE_LLM_MODEL,
        messages=(LLMUserMessage(text),),
        parallel_tool_calls=False,
        temperature=0,
        top_p=1,
        tool_choice=LLMToolChoiceMode.AUTO,
    )


def _result(executor: LLMGenerateExecutor) -> str:
    response = executor.poll(10)
    assert response is not None and response.content is not None
    return response.content


def test_stop_reaps_blocked_worker_and_restarts_with_fresh_session(tmp_path: Path) -> None:
    marker = tmp_path / "started"
    resolver = LLMClientResolveFactory(client_resolver=_Resolver(marker))
    resolver.resolve(PROVIDER)
    executor = LLMGenerateExecutor(client_resolver=resolver)
    try:
        executor.start(PROVIDER, _request("block"))
        deadline = time.monotonic() + 10
        while not marker.exists() or not marker.read_text():
            assert time.monotonic() < deadline
            assert executor.poll(0.05) is None
        blocked_pid = int(marker.read_text())
        assert blocked_pid != os.getpid()
        with pytest.raises(RuntimeError, match="already pending"):
            executor.start(PROVIDER, _request("other"))
        executor.stop()
        assert blocked_pid not in {child.pid for child in active_children()}
        with pytest.raises(RuntimeError, match="No pending"):
            executor.poll(0)
        executor.start(PROVIDER, _request("new"))
        pid, name, count = _result(executor).split(":")
        assert int(pid) != blocked_pid
        assert (name, count) == ("test", "1")
        codex = CodexLLMProviderDefinition(
            name="codex",
            timeout_seconds=10,
            models=(FAKE_LLM_MODEL,),
            enabled=True,
            credentials_file="unused",
            parallel_tool_calls=False,
        )
        request = CodexLLMRequest(
            model=FAKE_LLM_MODEL,
            messages=(LLMUserMessage("switch"),),
            session_id="test",
            parallel_tool_calls=False,
        )
        executor.start(codex, request)
        assert _result(executor) == f"{pid}:codex:1"
        executor.start(PROVIDER, _request("continue"))
        assert _result(executor) == f"{pid}:test:2"
        executor.stop()
        assert int(pid) not in {child.pid for child in active_children()}
        executor.stop()
        executor.start(PROVIDER, _request("restart"))
        assert _result(executor).endswith(":test:1")
    finally:
        executor.stop()


@pytest.mark.parametrize(
    ("text", "message"), [("error", "invalid request"), ("crash", "stopped unexpectedly")]
)
def test_failed_worker_does_not_block_next_generation(
    tmp_path: Path, text: str, message: str
) -> None:
    executor = LLMGenerateExecutor(client_resolver=_Resolver(tmp_path / "started"))
    try:
        executor.start(PROVIDER, _request(text))
        with pytest.raises(RuntimeError, match=message):
            executor.poll(10)
        executor.start(PROVIDER, _request("recover"))
        assert _result(executor).endswith(":1")
    finally:
        executor.stop()


def test_spawn_with_runtime_resolver_without_network() -> None:
    resolver = DefaultLLMClientResolver(api_key_datasource=OpenAIApiKeyDatasource(env=os.environ))
    cached = LLMClientResolveFactory(client_resolver=resolver)
    executor = LLMGenerateExecutor(client_resolver=cached)
    try:
        executor.start(PROVIDER, _request("offline"))
        response = executor.poll(10)
        assert response is not None
        assert response.finish_type == LLMFinishType.ERROR_API_KEY_MISSING
    finally:
        executor.stop()


def test_steering_stops_blocked_process_and_allows_next_task(tmp_path: Path) -> None:
    marker = tmp_path / "started"
    deadline = time.monotonic() + 10

    def interrupt_when_blocked(run_id, item_type):
        assert time.monotonic() < deadline
        if run_id == "first" and marker.exists() and marker.read_text():
            assert item_type is SteeringAgentInterrupt
            return [SteeringAgentInterrupt()]
        return []

    steering = create_autospec(SteeringPort, instance=True)
    steering.pop.side_effect = interrupt_when_blocked
    executor = LLMGenerateExecutor(client_resolver=_Resolver(marker))
    generator = LLMGeneratorProcess(executor=executor, steering=steering)
    try:
        result = generator.generate(run_id="first", provider=PROVIDER, request=_request("block"))
        assert result.finish_type == LLMFinishType.INTERRUPTED
        assert int(marker.read_text()) not in {child.pid for child in active_children()}
    finally:
        generator.stop()
    try:
        result = generator.generate(run_id="second", provider=PROVIDER, request=_request("next"))
        assert result.finish_type == LLMFinishType.STOP
        pid = int(result.content.split(":")[0])
    finally:
        generator.stop()
    assert pid not in {child.pid for child in active_children()}
