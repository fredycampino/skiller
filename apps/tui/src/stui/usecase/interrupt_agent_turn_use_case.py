from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass

from stui.port.agent_port import AgentPort
from stui.port.run_port import CommandAckStatus
from stui.viewmodel.console_screen_state import (
    ConsoleScreenState,
    DispatchErrorItem,
    PromptMode,
    ViewStatusKind,
)


@dataclass(frozen=True)
class InterruptAgentTurnResult:
    state: ConsoleScreenState
    interrupted: bool


@dataclass(frozen=True)
class InterruptAgentTurnUseCase:
    agent_port: AgentPort

    async def execute(
        self,
        *,
        state: ConsoleScreenState,
        run_id: str,
        on_state_changed: Callable[[], None],
    ) -> InterruptAgentTurnResult:
        normalized_run_id = run_id.strip()
        if not normalized_run_id:
            return InterruptAgentTurnResult(state=state, interrupted=False)

        previous_kind = state.view_status.kind
        previous_message = state.view_status.message
        state.prompt.mode = PromptMode.INTERRUPT_PENDING
        state.set_status(kind=ViewStatusKind.INTERRUPTING)
        on_state_changed()

        try:
            ack = await asyncio.to_thread(self.agent_port.interrupt, normalized_run_id)
        except Exception as exc:
            message = str(exc)
        else:
            if ack.status == CommandAckStatus.ACCEPTED:
                return InterruptAgentTurnResult(state=state, interrupted=True)
            message = ack.message or "error: agent interrupt rejected"

        state.prompt.mode = PromptMode.DEFAULT
        if state.view_status.kind == ViewStatusKind.INTERRUPTING:
            state.set_status(kind=previous_kind, message=previous_message)
        state.transcript.items.append(
            DispatchErrorItem(
                message=message
            )
        )
        return InterruptAgentTurnResult(state=state, interrupted=False)
