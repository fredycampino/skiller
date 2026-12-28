from __future__ import annotations

import asyncio
from dataclasses import dataclass

from stui.port.models_port import ModelsPort
from stui.viewmodel.console_screen_state import AgentMetricsState, ConsoleScreenState


@dataclass(frozen=True)
class LoadActiveModelUseCase:
    models_port: ModelsPort

    async def execute(self, *, state: ConsoleScreenState, run_id: str) -> None:
        if not run_id or state.session_key != run_id or state.agent_metrics is not None:
            return
        try:
            providers = await asyncio.to_thread(self.models_port.list_models, run_id=run_id)
        except RuntimeError:
            # The footer is optional; a catalog failure must not block the session.
            return
        if state.session_key != run_id or state.agent_metrics is not None:
            return
        active = next((m.name for provider in providers for m in provider.models if m.active), None)
        if active is not None:
            state.set_agent_metrics(
                AgentMetricsState(
                    usage=None, context=None, generation_metrics=None, initial_model=active
                )
            )
