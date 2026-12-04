from dataclasses import dataclass
from enum import StrEnum

from skiller.domain.agent.llm.model import LLMUsage
from skiller.domain.event.event_agent_model import AgentEventPayload, AgentMessageEventBody
from skiller.domain.event.event_model import RuntimeEventType
from skiller.domain.event.runtime_event_store_port import RuntimeEventStorePort
from skiller.domain.run.run_agent_store_port import RunAgentStorePort
from skiller.domain.run.run_store_port import RunStorePort


class ListAgentUsageStatus(StrEnum):
    OK = "OK"
    RUN_NOT_FOUND = "RUN_NOT_FOUND"
    AGENT_NOT_FOUND = "AGENT_NOT_FOUND"


@dataclass(frozen=True)
class ListAgentUsageInput:
    run_id: str
    after: int | None
    until: int | None


@dataclass(frozen=True)
class AgentUsageItem:
    sequence: int
    event_type: RuntimeEventType
    usage: LLMUsage


@dataclass(frozen=True)
class ListAgentUsageResult:
    run_id: str
    agent_id: str | None
    status: ListAgentUsageStatus
    usages: tuple[AgentUsageItem, ...]
    error: str | None


class ListAgentUsageUseCase:
    def __init__(
        self,
        *,
        run_store: RunStorePort,
        run_agent_store: RunAgentStorePort,
        event_store: RuntimeEventStorePort,
    ) -> None:
        self.run_store = run_store
        self.run_agent_store = run_agent_store
        self.event_store = event_store

    def execute(self, request: ListAgentUsageInput) -> ListAgentUsageResult:
        if self.run_store.get_status(request.run_id) is None:
            return ListAgentUsageResult(
                run_id=request.run_id,
                agent_id=None,
                status=ListAgentUsageStatus.RUN_NOT_FOUND,
                usages=(),
                error=f"Run '{request.run_id}' not found",
            )
        agent = self.run_agent_store.get_first_agent(run_id=request.run_id)
        if agent is None:
            return ListAgentUsageResult(
                run_id=request.run_id,
                agent_id=None,
                status=ListAgentUsageStatus.AGENT_NOT_FOUND,
                usages=(),
                error=f"Run '{request.run_id}' has no attached agents",
            )

        usages: list[AgentUsageItem] = []
        cursor = request.after
        while True:
            events = self.event_store.list_events(
                request.run_id, after_sequence=cursor, limit=500
            )
            if not events:
                break
            for event in events:
                if request.until is not None and event.sequence > request.until:
                    return self._result(request.run_id, agent.agent_id, usages)
                if event.step_id != agent.agent_id:
                    continue
                if event.type not in {
                    RuntimeEventType.AGENT_ASSISTANT_MESSAGE,
                    RuntimeEventType.AGENT_FINAL_ASSISTANT_MESSAGE,
                }:
                    continue
                payload = event.payload
                if not isinstance(payload, AgentEventPayload):
                    continue
                body = payload.body
                if not isinstance(body, AgentMessageEventBody) or body.usage is None:
                    continue
                usages.append(AgentUsageItem(event.sequence, event.type, body.usage))
            cursor = events[-1].sequence
            if request.until is not None and cursor >= request.until:
                break
        return self._result(request.run_id, agent.agent_id, usages)

    def _result(
        self, run_id: str, agent_id: str, usages: list[AgentUsageItem]
    ) -> ListAgentUsageResult:
        return ListAgentUsageResult(
            run_id=run_id,
            agent_id=agent_id,
            status=ListAgentUsageStatus.OK,
            usages=tuple(usages),
            error=None,
        )
