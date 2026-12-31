from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ValidationError

from stui.adapter.agent_interrupt_mapper import AgentInterruptMapper
from stui.adapter.agent_stats_mapper import AgentStatsMapper
from stui.adapter.cli_invoker import CliInvoker
from stui.port.agent_port import (
    AgentPort,
    AgentStatsResult,
    ToolApprovalDecision,
)
from stui.port.run_port import CommandAck, CommandAckStatus


class ApprovalItem(BaseModel):
    type: Literal["tool_approval_decision"]
    approval_id: str
    decision: ToolApprovalDecision


class ApprovalAck(BaseModel):
    run_id: str
    status: Literal["ENQUEUED"]
    enqueued: Literal[True]
    item: ApprovalItem


class CliAgentAdapter(AgentPort):
    def __init__(
        self,
        *,
        invoker: CliInvoker | None = None,
        interrupt_mapper: AgentInterruptMapper | None = None,
        stats_mapper: AgentStatsMapper | None = None,
    ) -> None:
        self.invoker = invoker or CliInvoker()
        self.interrupt_mapper = interrupt_mapper or AgentInterruptMapper()
        self.stats_mapper = stats_mapper or AgentStatsMapper()

    def decide_tool_approval(
        self, run_id: str, approval_id: str, decision: ToolApprovalDecision
    ) -> CommandAck:
        result = self.invoker.run("tool", decision.value, run_id, approval_id)
        if result.returncode:
            return CommandAck(
                CommandAckStatus.ERROR, run_id, result.stderr.strip() or result.stdout.strip()
            )
        try:
            ack = ApprovalAck.model_validate_json(result.stdout)
        except ValidationError:
            return CommandAck(CommandAckStatus.ERROR, run_id, "Invalid tool approval response")
        if (ack.run_id, ack.item.approval_id, ack.item.decision) != (run_id, approval_id, decision):
            return CommandAck(CommandAckStatus.ERROR, run_id, "Mismatched tool approval response")
        return CommandAck(CommandAckStatus.ACCEPTED, run_id)

    def interrupt(self, run_id: str) -> CommandAck:
        if not run_id:
            raise RuntimeError("agent interrupt command requires run_id")

        completed = self.invoker.run("agent", "interrupt", run_id)
        return self.interrupt_mapper.map(completed.stdout)

    def stats(self, *, run_id: str, agent_id: str) -> AgentStatsResult:
        if not run_id or not agent_id:
            raise RuntimeError("agent stats command requires run_id and agent_id")

        completed = self.invoker.run(
            "agent",
            "stats",
            run_id,
            "--agent",
            agent_id,
        )
        return self.stats_mapper.map(completed.stdout)
