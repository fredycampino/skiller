from __future__ import annotations

from dataclasses import dataclass

from stui.viewmodel.console_screen_state import (
    AgentAssistantMessageItem,
    AgentMetricsState,
    AgentStepFinalOutputItem,
    RunModelUpdatedItem,
    TranscriptItem,
)


@dataclass(frozen=True)
class ProjectAgentMetricsUseCase:
    def execute(
        self,
        *,
        items: list[TranscriptItem],
    ) -> AgentMetricsState | None:
        return _agent_metrics(items=items)


def _agent_metrics(
    *,
    items: list[TranscriptItem],
) -> AgentMetricsState | None:
    latest = None
    selection = None
    for item in items:
        if isinstance(item, RunModelUpdatedItem):
            selection = item
            continue
        if not isinstance(item, (AgentAssistantMessageItem, AgentStepFinalOutputItem)):
            continue
        if item.usage is None and item.context is None:
            continue
        latest = item
        if (
            selection is not None
            and item.usage is not None
            and item.usage.provider == selection.provider
            and item.usage.model == selection.model
        ):
            selection = None

    if latest is None and selection is None:
        return None
    return AgentMetricsState(
        usage=latest.usage if latest else None,
        generation_metrics=latest.generation_metrics if latest else None,
        context=latest.context if latest else None,
        pending_model=selection.model if selection else None,
    )
