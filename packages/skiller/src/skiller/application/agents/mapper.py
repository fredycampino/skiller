from dataclasses import asdict
from typing import Any

from skiller.application.use_cases.agent.decide_tool_approval import (
    DecideToolApprovalInput,
    DecideToolApprovalResult,
    DecideToolApprovalStatus,
)
from skiller.application.use_cases.agent.get_agent_stats import (
    GetAgentStatsResult,
    GetAgentStatsStatus,
)
from skiller.application.use_cases.agent.get_agent_tools import (
    GetAgentToolsResult,
    GetAgentToolsStatus,
)
from skiller.application.use_cases.agent.interrupt_agent import (
    InterruptAgentResult,
    InterruptAgentStatus,
)
from skiller.application.use_cases.agent.list_agent_context import (
    ListAgentContextResult,
    ListAgentContextStatus,
)
from skiller.application.use_cases.agent.list_agent_models import (
    ListAgentModelsResult,
    ListAgentModelsStatus,
)
from skiller.application.use_cases.agent.list_agent_usage import (
    ListAgentUsageInput,
    ListAgentUsageResult,
    ListAgentUsageStatus,
)
from skiller.application.use_cases.agent.list_llm_providers import (
    ListLLMProvidersResult,
    ListLLMProvidersStatus,
)
from skiller.application.use_cases.agent.select_agent_model import (
    SelectAgentModelResult,
    SelectAgentModelStatus,
)
from skiller.domain.agent.context.stats_model import AgentStats
from skiller.domain.run.steering_model import ToolApprovalDecision


class AgentServiceMapper:
    def to_usage_input(
        self, run_id: str, after: int | None, until: int | None
    ) -> ListAgentUsageInput:
        normalized_run_id = run_id.strip()
        if not normalized_run_id:
            raise ValueError("run_id is required")
        if after is not None and after < 0:
            raise ValueError("--after must be greater than or equal to 0")
        if until is not None and until < 0:
            raise ValueError("--until must be greater than or equal to 0")
        if after is not None and until is not None and until < after:
            raise ValueError("--until must be greater than or equal to --after")
        return ListAgentUsageInput(run_id=normalized_run_id, after=after, until=until)

    def to_usage_error_dict(self, message: str) -> dict[str, Any]:
        return {"status": "INVALID_INPUT", "ok": False, "error": message}

    def to_usage_dict(self, result: ListAgentUsageResult) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "run_id": result.run_id,
            "agent_id": result.agent_id,
            "status": result.status.value,
            "ok": result.status == ListAgentUsageStatus.OK,
            "usages": [
                {
                    "sequence": item.sequence,
                    "type": item.event_type.value,
                    "usage": asdict(item.usage),
                }
                for item in result.usages
            ],
        }
        if result.error is not None:
            payload["error"] = result.error
        return payload

    def to_tool_approval_input(
        self, run_id: str, approval_id: str, decision: str
    ) -> DecideToolApprovalInput:
        return DecideToolApprovalInput(
            run_id.strip(), approval_id.strip(), ToolApprovalDecision(decision)
        )

    def to_tool_approval_dict(self, result: DecideToolApprovalResult) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "run_id": result.run_id,
            "status": result.status.value,
            "enqueued": result.status == DecideToolApprovalStatus.ENQUEUED,
        }
        if result.item is not None:
            payload["item"] = result.item.to_dict()
        if result.error is not None:
            payload["error"] = result.error
        return payload

    def to_interrupt_input(self, run_id: str) -> str:
        return run_id.strip()

    def to_interrupt_dict(self, result: InterruptAgentResult) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "run_id": result.run_id,
            "status": result.status.value,
            "enqueued": result.status == InterruptAgentStatus.ENQUEUED,
        }
        if result.item is not None:
            payload["item"] = result.item.to_dict()
        if result.error is not None:
            payload["error"] = result.error
        return payload

    def to_stats_input(self, run_id: str, agent_id: str) -> tuple[str, str]:
        return run_id.strip(), agent_id.strip()

    def to_stats_dict(self, result: GetAgentStatsResult) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "run_id": result.run_id,
            "agent_id": result.agent_id,
            "status": result.status.value,
            "ok": result.status == GetAgentStatsStatus.OK,
        }
        if result.stats is not None:
            payload["context_id"] = result.stats.context_id
            payload["context"] = self._context_to_dict(result.stats)
        if result.error is not None:
            payload["error"] = result.error
        return payload

    def to_context_input(self, run_id: str, agent_id: str) -> tuple[str, str]:
        return run_id.strip(), agent_id.strip()

    def to_context_dict(self, result: ListAgentContextResult) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "run_id": result.run_id,
            "agent_id": result.agent_id,
            "status": result.status.value,
            "ok": result.status == ListAgentContextStatus.OK,
        }
        if result.context_id is not None:
            payload["context_id"] = result.context_id
        if result.window is not None:
            payload["request_context"] = {
                "mode": result.window.mode,
                "entries": result.window.entries,
                "start_sequence": result.window.start_sequence,
                "end_sequence": result.window.end_sequence,
                "limit_tokens": result.window.limit_tokens,
                "estimated_tokens": result.window.estimated_tokens,
                "payload_bytes": result.window.payload_bytes,
                "keep_last": result.window.keep_last,
            }
        if result.entries:
            payload["entries"] = [
                {
                    "sequence": entry.sequence,
                    "role": entry.role,
                    "type": entry.type,
                    "delta_tokens": entry.delta_tokens,
                    "delta_compact_tokens": entry.delta_compact_tokens,
                    "compaction_id": entry.compaction_id,
                    "payload_bytes": entry.payload_bytes,
                    "usage": entry.usage,
                    "prunable": entry.prunable,
                }
                for entry in result.entries
            ]
        else:
            payload["entries"] = []
        if result.error is not None:
            payload["error"] = result.error
        return payload

    def to_models_input(self, run_id: str) -> str:
        return run_id.strip()

    def to_tools_input(self, run_id: str) -> str:
        return run_id.strip()

    def to_select_model_input(
        self,
        run_id: str,
        provider: str,
        model: str,
    ) -> tuple[str, str, str]:
        return run_id.strip(), provider.strip(), model.strip()

    def to_models_dict(self, result: ListAgentModelsResult) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "run_id": result.run_id,
            "status": result.status.value,
            "ok": result.status == ListAgentModelsStatus.OK,
        }
        if result.providers:
            payload["providers"] = [
                {
                    "name": provider.name,
                    "source": provider.source.value,
                    "models": [
                        {
                            "name": model.name,
                            "active": model.active,
                        }
                        for model in provider.models
                    ],
                }
                for provider in result.providers
            ]
        if result.error is not None:
            payload["error"] = result.error
        return payload

    def to_llm_providers_dict(self, result: ListLLMProvidersResult) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "status": result.status.value,
            "ok": result.status == ListLLMProvidersStatus.OK,
        }
        if result.providers or result.status == ListLLMProvidersStatus.OK:
            payload["providers"] = [
                {
                    "name": provider.name,
                    "source": provider.source.value,
                    "adapter": provider.adapter.value,
                    "enabled": provider.enabled,
                    "base_url": provider.base_url,
                    "timeout_seconds": provider.timeout_seconds,
                    "credentials_file": provider.credentials_file,
                    "profile": provider.profile,
                    "api_key_file": provider.api_key_file,
                    "models": [
                        {
                            "name": model.name,
                            "context_window_tokens": model.context_window_tokens,
                        }
                        for model in provider.models
                    ],
                }
                for provider in result.providers
            ]
        if result.error is not None:
            payload["error"] = result.error
        return payload

    def to_tools_dict(self, result: GetAgentToolsResult) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "run_id": result.run_id,
            "agent_id": result.agent_id,
            "status": result.status.value,
            "ok": result.status == GetAgentToolsStatus.OK,
            "flow_path": str(result.flow_path) if result.flow_path is not None else None,
            "config_path": str(result.config_path) if result.config_path is not None else None,
            "cwd": str(result.cwd) if result.cwd is not None else None,
        }
        if result.tools is not None:
            payload["tools"] = {
                "shell": {
                    "enabled": result.tools.shell.enabled,
                    "allowed_paths": [str(path) for path in result.tools.shell.allowed_paths],
                    "allowlist_enabled": result.tools.shell.allowlist_enabled,
                    "allow_env_prefix": result.tools.shell.allow_env_prefix,
                    "expand_paths": result.tools.shell.expand_paths,
                    "allowed_commands": list(result.tools.shell.allowed_commands),
                },
                "files": {
                    "enabled": result.tools.files.enabled,
                    "read": [str(path) for path in result.tools.files.read],
                    "write": [str(path) for path in result.tools.files.write],
                    "all": [str(path) for path in result.tools.files.all],
                },
            }
        if result.error is not None:
            payload["error"] = result.error
        return payload

    def to_select_model_dict(self, result: SelectAgentModelResult) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "run_id": result.run_id,
            "provider": result.provider,
            "model": result.model,
            "status": result.status.value,
            "ok": result.status == SelectAgentModelStatus.OK,
        }
        if result.error is not None:
            payload["error"] = result.error
        return payload

    def _context_to_dict(self, stats: AgentStats) -> dict[str, Any]:
        return {
            "entries": stats.context.entries,
            "estimated_tokens": stats.context.estimated_tokens,
            "window": {
                "start_sequence": stats.context.window.start_sequence,
                "end_sequence": stats.context.window.end_sequence,
                "current_tokens": stats.context.window.current_tokens,
                "limit_tokens": stats.context.window.limit_tokens,
                "capacity_tokens": stats.context.window.capacity_tokens,
            },
        }
