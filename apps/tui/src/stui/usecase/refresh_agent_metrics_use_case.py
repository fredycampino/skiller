from __future__ import annotations

from dataclasses import dataclass, replace

from stui.viewmodel.console_screen_state import AgentMetricsState, ConsoleScreenState


@dataclass(frozen=True)
class RefreshAgentMetricsResult:
    state: ConsoleScreenState


@dataclass(frozen=True)
class RefreshAgentMetricsUseCase:
    def execute(
        self,
        *,
        state: ConsoleScreenState,
        metrics: AgentMetricsState | None,
    ) -> RefreshAgentMetricsResult:
        previous = state.agent_metrics
        if metrics is None:
            return RefreshAgentMetricsResult(state=state)
        if previous is not None and metrics.usage is None:
            metrics = replace(
                metrics,
                initial_model=previous.initial_model,
                usage=previous.usage,
                generation_metrics=metrics.generation_metrics or previous.generation_metrics,
                context=metrics.context or previous.context,
                pending_model=metrics.pending_model or previous.pending_model,
            )
        state.set_agent_metrics(metrics)
        return RefreshAgentMetricsResult(state=state)
