from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait
from enum import Enum
from multiprocessing import get_context
from multiprocessing.connection import Connection

from skiller.domain.agent.llm.client_resolver import LLMClientResolver
from skiller.domain.agent.llm.model import LLMResponse
from skiller.domain.agent.llm.provider_catalog import LLMProviderDefinition
from skiller.domain.agent.llm.request import LLMRequest

_STOP_TIMEOUT_SECONDS = 2.0


class _State(Enum):
    STOPPED = "stopped"
    READY = "ready"
    RUNNING = "running"


class LLMGenerateExecutor:
    def __init__(self, *, client_resolver: LLMClientResolver) -> None:
        self._client_resolver = client_resolver
        self._state = _State.STOPPED

    def start(self, provider: LLMProviderDefinition, request: LLMRequest) -> None:
        if self._state is _State.RUNNING:
            raise RuntimeError("LLM generation already pending")
        if self._state is _State.STOPPED:
            self._spawn()
        # Keep large pipe writes and partial reads off the polling thread.
        self._future = self._transport.submit(_exchange, self._connection, provider, request)
        self._state = _State.RUNNING

    def poll(self, timeout: float) -> LLMResponse | None:
        if self._state is not _State.RUNNING:
            raise RuntimeError("No pending LLM generation")
        if not wait([self._future], timeout=timeout).done:
            return None
        try:
            response = self._future.result()
        except Exception:
            self.stop()
            raise
        del self._future
        self._state = _State.READY
        return response

    def stop(self) -> None:
        if self._state is _State.STOPPED:
            return
        if self._state is _State.READY:
            self._connection.close()
            self._process.join(_STOP_TIMEOUT_SECONDS)
        if self._process.is_alive():
            self._process.terminate()
            self._process.join(_STOP_TIMEOUT_SECONDS)
        if self._process.is_alive():
            self._process.kill()
        self._process.join()
        self._transport.shutdown()
        self._connection.close()
        self._process.close()
        if self._state is _State.RUNNING:
            del self._future
        self._state = _State.STOPPED

    def _spawn(self) -> None:
        context = get_context("spawn")
        parent, child = context.Pipe()
        process = context.Process(target=_serve, args=(self._client_resolver, child), daemon=True)
        try:
            process.start()
        except Exception:
            parent.close()
            raise
        finally:
            child.close()
        self._connection = parent
        self._process = process
        self._transport = ThreadPoolExecutor(max_workers=1, thread_name_prefix="llm-pipe")
        self._state = _State.READY


def _exchange(
    connection: Connection, provider: LLMProviderDefinition, request: LLMRequest
) -> LLMResponse:
    try:
        connection.send((provider, request))
        response = connection.recv()
    except (EOFError, OSError) as exc:
        raise RuntimeError("LLM process stopped unexpectedly") from exc
    if isinstance(response, RuntimeError):
        raise response
    return response


def _serve(client_resolver: LLMClientResolver, connection: Connection) -> None:
    with connection:
        try:
            while True:
                try:
                    provider, request = connection.recv()
                except EOFError:
                    return
                client = client_resolver.resolve(provider)
                response = client.generate(request)
                connection.send(response)
        except Exception as exc:
            connection.send(RuntimeError(f"LLM generation failed: {exc}"))
