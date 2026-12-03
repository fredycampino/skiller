from unittest.mock import Mock

import pytest

from skiller.application.agents.mapper import AgentServiceMapper
from skiller.application.use_cases.agent.list_agent_usage import (
    ListAgentUsageInput,
    ListAgentUsageStatus,
    ListAgentUsageUseCase,
)
from skiller.domain.event.event_model import (
    RuntimeEvent,
    RuntimeEventType,
    runtime_event_payload_from_dict,
)
from skiller.domain.event.runtime_event_store_port import RuntimeEventStorePort
from skiller.domain.run.run_agent_store_port import RunAgentStorePort
from skiller.domain.run.run_model import RunAgent
from skiller.domain.run.run_store_port import RunStorePort


def event(sequence, kind=RuntimeEventType.AGENT_ASSISTANT_MESSAGE, agent="first", usage=True):
    body = {"text": "response", "total_tokens": 12}
    if usage:
        body["usage"] = {"prompt_tokens": 10, "output_tokens": 2, "total_tokens": 12}
    payload = runtime_event_payload_from_dict(event_type=kind, value=body)
    return RuntimeEvent(
        sequence, f"event-{sequence}", "run", kind, agent, "agent", None, "now", payload
    )


def use_case(events):
    runs = Mock(spec=RunStorePort)
    agents = Mock(spec=RunAgentStorePort)
    agents.get_first_agent.return_value = RunAgent("first")
    store = Mock(spec=RuntimeEventStorePort)
    store.list_events.side_effect = lambda run_id, after_sequence, limit: [
        item for item in events if after_sequence is None or item.sequence > after_sequence
    ][:limit]
    return ListAgentUsageUseCase(run_store=runs, run_agent_store=agents, event_store=store)


def test_usage_filters_bounds_agent_missing_usage_and_step_success():
    events = [
        event(1),
        event(2, agent="second"),
        event(3, usage=False),
        event(4),
        event(5, RuntimeEventType.AGENT_FINAL_ASSISTANT_MESSAGE),
        event(6, RuntimeEventType.STEP_SUCCESS),
        event(7),
    ]
    case = use_case(events)
    result = case.execute(ListAgentUsageInput("run", 1, 6))
    assert result.status == ListAgentUsageStatus.OK
    assert [item.sequence for item in result.usages] == [4, 5]
    public = AgentServiceMapper().to_usage_dict(result)
    assert public["agent_id"] == "first"
    assert public["usages"][0]["usage"]["total_tokens"] == 12


def test_usage_reads_all_pages_and_inclusive_upper_bound():
    case = use_case([event(i) for i in range(1, 1003)])
    result = case.execute(ListAgentUsageInput("run", None, 1001))
    assert [item.sequence for item in result.usages] == list(range(1, 1002))
    assert case.event_store.list_events.call_count == 3


def test_usage_returns_empty_array():
    result = use_case([]).execute(ListAgentUsageInput("run", None, None))
    assert result.status == ListAgentUsageStatus.OK
    assert AgentServiceMapper().to_usage_dict(result)["usages"] == []


@pytest.mark.parametrize("missing", ["run", "agent"])
def test_usage_reports_missing_run_or_agent(missing):
    case = use_case([])
    if missing == "run":
        case.run_store.get_status.return_value = None
    else:
        case.run_agent_store.get_first_agent.return_value = None
    result = case.execute(ListAgentUsageInput("run", None, None))
    assert result.status == (
        ListAgentUsageStatus.RUN_NOT_FOUND
        if missing == "run"
        else ListAgentUsageStatus.AGENT_NOT_FOUND
    )
    case.event_store.list_events.assert_not_called()


@pytest.mark.parametrize(
    "run_id,after,until", [("", None, None), ("run", -1, None), ("run", None, -1), ("run", 5, 4)]
)
def test_usage_mapper_rejects_invalid_interval(run_id, after, until):
    with pytest.raises(ValueError):
        AgentServiceMapper().to_usage_input(run_id, after, until)
