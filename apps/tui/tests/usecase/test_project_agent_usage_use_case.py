from __future__ import annotations

from dataclasses import replace

import pytest

from stui.usecase.project_agent_metrics_use_case import ProjectAgentMetricsUseCase
from stui.viewmodel.console_screen_state import (
    AgentStepFinalOutputItem,
    AgentStepStopReason,
    AgentStepUsage,
    ConsoleScreenState,
    OutputFormat,
    RunModelUpdatedItem,
)

pytestmark = pytest.mark.unit


def test_project_agent_metrics_from_latest_agent_step_final_output() -> None:
    state = ConsoleScreenState()
    state.transcript.items.append(
        AgentStepFinalOutputItem(
            output_tokens_per_second=None,
            generation_metrics=None,
            run_id="run-1234",
            step_id="support_agent",
            stop_reason=AgentStepStopReason.FINAL,
            final="Done",
            format=OutputFormat.MARKDOWN,
            usage=AgentStepUsage(
                estimated_system_tokens=None,
                prompt_tokens=3000,
                output_tokens=155,
                total_tokens=3155,
                cache_read_tokens=2000,
                cache_write_tokens=None,
                provider="minimax",
                model="MiniMax-M2.5",
            ),
            context=None,
        )
    )

    metrics = ProjectAgentMetricsUseCase().execute(items=state.transcript.items)

    assert metrics is not None
    assert metrics.usage is not None
    assert metrics.usage.model == "MiniMax-M2.5"
    assert metrics.usage.prompt_tokens == 3000
    assert metrics.usage.total_tokens == 3155
    assert metrics.usage.cache_read_tokens == 2000
    assert metrics.context is None


def test_project_agent_metrics_clears_when_agent_step_has_no_metrics() -> None:
    state = ConsoleScreenState()
    state.transcript.items.append(
        AgentStepFinalOutputItem(
            output_tokens_per_second=None,
            generation_metrics=None,
            run_id="run-1234",
            step_id="support_agent",
            stop_reason=AgentStepStopReason.FINAL,
            final="Done",
            usage=None,
            context=None,
            format=OutputFormat.MARKDOWN,
        )
    )

    metrics = ProjectAgentMetricsUseCase().execute(items=state.transcript.items)

    assert metrics is None


def test_model_selection_stays_pending_until_matching_usage() -> None:
    project = ProjectAgentMetricsUseCase()
    selection = RunModelUpdatedItem(run_id="run-1", provider="new", model="selected")
    pending = project.execute(items=[selection])
    assert pending.pending_model == "selected"
    assert pending.usage is None

    usage = AgentStepUsage(
        provider="old", model="previous", prompt_tokens=3000, output_tokens=5,
        total_tokens=3005, estimated_system_tokens=None, cache_read_tokens=None,
        cache_write_tokens=None,
    )
    previous = AgentStepFinalOutputItem(
        run_id="run-1", step_id="agent", stop_reason=AgentStepStopReason.FINAL,
        final="Done", usage=usage, context=None, generation_metrics=None,
        output_tokens_per_second=None,
    )
    items = [previous, selection]
    pending = project.execute(items=items)
    assert pending.pending_model == "selected"
    assert pending.usage == usage
    other = replace(previous, usage=replace(usage, model="selected"))
    assert project.execute(items=[*items, other]).pending_model == "selected"
    confirmed = replace(previous, usage=replace(usage, provider="new", model="selected"))
    assert project.execute(items=[*items, confirmed]).pending_model is None
