from __future__ import annotations

import asyncio
from unittest.mock import Mock

import pytest

from apps.tui.tests.support import FakeAgentPort
from stui.port.run_port import CommandAck, CommandAckStatus
from stui.usecase import (
    interrupt_agent_turn_use_case as interrupt_agent_turn_use_case_module,
)
from stui.usecase.interrupt_agent_turn_use_case import (
    InterruptAgentTurnUseCase,
)
from stui.viewmodel.console_screen_state import (
    ConsoleScreenState,
    DispatchErrorItem,
    PromptMode,
    ViewStatusKind,
)

pytestmark = pytest.mark.unit


def test_interrupt_agent_turn_use_case_accepts_interrupt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_to_thread(function, *args, **kwargs):  # noqa: ANN001, ANN002, ANN003
        return function(*args, **kwargs)

    monkeypatch.setattr(interrupt_agent_turn_use_case_module.asyncio, "to_thread", fake_to_thread)

    async def run() -> None:
        port = FakeAgentPort(
            ack=CommandAck(status=CommandAckStatus.ACCEPTED, message="[agent-interrupt] ok")
        )
        state = ConsoleScreenState(session_key="main")

        result = await InterruptAgentTurnUseCase(agent_port=port).execute(
            state=state,
            run_id="run-1234",
            on_state_changed=lambda: None,
        )

        assert result.state is state
        assert result.interrupted is True
        assert port.called_with == ["run-1234"]
        assert state.transcript.items == []

    asyncio.run(run())


def test_interrupt_agent_turn_use_case_records_error_on_rejected_ack(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_to_thread(function, *args, **kwargs):  # noqa: ANN001, ANN002, ANN003
        return function(*args, **kwargs)

    monkeypatch.setattr(interrupt_agent_turn_use_case_module.asyncio, "to_thread", fake_to_thread)

    async def run() -> None:
        port = FakeAgentPort(
            ack=CommandAck(status=CommandAckStatus.ERROR, message="error: interrupt failed")
        )
        state = ConsoleScreenState(session_key="main")

        result = await InterruptAgentTurnUseCase(agent_port=port).execute(
            state=state,
            run_id="run-1234",
            on_state_changed=lambda: None,
        )

        assert result.state is state
        assert result.interrupted is False
        assert port.called_with == ["run-1234"]
        assert isinstance(state.transcript.items[-1], DispatchErrorItem)
        assert state.transcript.items[-1].message == "error: interrupt failed"
        assert state.view_status.kind == ViewStatusKind.HIDDEN

    asyncio.run(run())


@pytest.mark.parametrize("outcome", ["accepted", "rejected", "exception", "waiting"])
def test_interrupt_publishes_pending_status_and_recovers(outcome: str) -> None:
    async def run() -> None:
        state = ConsoleScreenState()
        state.set_status(kind=ViewStatusKind.RUNNING)
        published = []
        port = Mock()

        def interrupt(run_id):
            assert published == [ViewStatusKind.INTERRUPTING]
            assert state.prompt.mode == PromptMode.INTERRUPT_PENDING
            if outcome == "exception":
                raise RuntimeError("transport unavailable")
            if outcome == "waiting":
                state.set_status(kind=ViewStatusKind.WAITING, message="New task")
            return CommandAck(
                status=(
                    CommandAckStatus.ACCEPTED if outcome == "accepted" else CommandAckStatus.ERROR
                ),
                message="rejected",
            )

        port.interrupt.side_effect = interrupt
        result = await InterruptAgentTurnUseCase(agent_port=port).execute(
            state=state, run_id="run-1",
            on_state_changed=lambda: published.append(state.view_status.kind),
        )
        if outcome == "accepted":
            assert result.interrupted
            assert state.view_status.kind == ViewStatusKind.INTERRUPTING
        else:
            assert not result.interrupted
            assert state.prompt.mode == PromptMode.DEFAULT
            expected = ViewStatusKind.WAITING if outcome == "waiting" else ViewStatusKind.RUNNING
            assert state.view_status.kind == expected
            assert isinstance(state.transcript.items[-1], DispatchErrorItem)

    asyncio.run(run())
