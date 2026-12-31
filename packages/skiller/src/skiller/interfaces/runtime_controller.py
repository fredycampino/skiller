from collections.abc import Iterator
from typing import Any

from skiller.application.agents.mapper import AgentServiceMapper
from skiller.application.agents.service import AgentApplicationService
from skiller.application.config.service import RuntimeConfigApplicationService
from skiller.application.observations.mapper import ObserveRunMapper
from skiller.application.observations.service import ObserveRunApplicationService
from skiller.application.query_mapper import RunStatusMapper
from skiller.application.query_service import RunQueryService
from skiller.application.runs.mapper import RunServiceMapper
from skiller.application.runs.service import RunApplicationService
from skiller.application.waits.channel_mapper import ChannelWaitMapper
from skiller.application.waits.input_mapper import InputWaitMapper
from skiller.application.waits.service import WaitApplicationService
from skiller.application.waits.webhook_mapper import WebhookWaitMapper
from skiller.domain.config.skiller_config import SkillerConfig


class RuntimeController:
    """Interface adapter: normalizes calls from CLI/HTTP into application services."""

    def __init__(
        self,
        agent_service: AgentApplicationService,
        agent_mapper: AgentServiceMapper,
        run_service: RunApplicationService,
        run_mapper: RunServiceMapper,
        query_service: RunQueryService,
        status_mapper: RunStatusMapper,
        observe_service: ObserveRunApplicationService,
        observe_mapper: ObserveRunMapper,
        wait_service: WaitApplicationService,
        input_wait_mapper: InputWaitMapper,
        channel_wait_mapper: ChannelWaitMapper,
        webhook_wait_mapper: WebhookWaitMapper,
        runtime_config_service: RuntimeConfigApplicationService,
    ) -> None:
        self.agent_service = agent_service
        self.agent_mapper = agent_mapper
        self.run_service = run_service
        self.run_mapper = run_mapper
        self.query_service = query_service
        self.status_mapper = status_mapper
        self.observe_service = observe_service
        self.observe_mapper = observe_mapper
        self.wait_service = wait_service
        self.input_wait_mapper = input_wait_mapper
        self.channel_wait_mapper = channel_wait_mapper
        self.webhook_wait_mapper = webhook_wait_mapper
        self.runtime_config_service = runtime_config_service

    def initialize(self) -> None:
        self.run_service.initialize()

    def config(self) -> SkillerConfig:
        return self.runtime_config_service.get_runtime_config()

    def create_run(
        self,
        flow_reference: str,
        inputs: dict[str, Any],
        *,
        last: bool,
    ) -> dict[str, str]:
        request = self.run_mapper.to_create_input(
            flow_reference,
            inputs,
            last=last,
        )
        result = self.run_service.create_run(request)
        return self.run_mapper.to_run_dict(result)

    def start_worker(self, run_id: str) -> dict[str, str]:
        result = self.run_service.start_worker(run_id.strip())
        return self.run_mapper.to_worker_start_dict(result)

    def run_worker(self, run_id: str) -> dict[str, str]:
        result = self.run_service.run_worker(run_id.strip())
        return self.run_mapper.to_run_dict(result)

    def receive_webhook(
        self,
        webhook: str,
        key: str,
        payload: dict[str, Any],
        dedup_key: str | None = None,
    ) -> dict[str, Any]:
        request = self.webhook_wait_mapper.to_handle_input(webhook, key, payload, dedup_key)
        result = self.wait_service.handle_webhook(request)
        return self.webhook_wait_mapper.to_handle_dict(request, result)

    def receive_input(self, run_id: str, *, text: str) -> dict[str, Any]:
        request = self.input_wait_mapper.to_handle_input(run_id, text=text)
        result = self.wait_service.handle_input(request)
        return self.input_wait_mapper.to_handle_dict(request, result)

    def receive_channel(
        self,
        channel: str,
        key: str,
        payload: dict[str, Any],
        *,
        external_id: str | None = None,
        dedup_key: str | None = None,
    ) -> dict[str, Any]:
        request = self.channel_wait_mapper.to_handle_input(
            channel,
            key,
            payload,
            external_id=external_id,
            dedup_key=dedup_key,
        )
        result = self.wait_service.handle_channel(request)
        return self.channel_wait_mapper.to_handle_dict(request, result)

    def resume(self, run_id: str) -> dict[str, Any]:
        result = self.run_service.resume_run(run_id.strip())
        return self.run_mapper.to_resume_dict(result)

    def decide_tool_approval(self, run_id: str, approval_id: str, decision: str) -> dict[str, Any]:
        request = self.agent_mapper.to_tool_approval_input(run_id, approval_id, decision)
        result = self.agent_service.decide_tool_approval(request)
        return self.agent_mapper.to_tool_approval_dict(result)

    def interrupt_agent(self, run_id: str) -> dict[str, Any]:
        request = self.agent_mapper.to_interrupt_input(run_id)
        result = self.agent_service.interrupt_agent(request)
        return self.agent_mapper.to_interrupt_dict(result)

    def agent_usage(
        self, run_id: str, after: int | None, until: int | None
    ) -> dict[str, Any]:
        try:
            request = self.agent_mapper.to_usage_input(run_id, after, until)
        except ValueError as exc:
            return self.agent_mapper.to_usage_error_dict(str(exc))
        result = self.agent_service.list_agent_usage(request)
        return self.agent_mapper.to_usage_dict(result)

    def agent_stats(self, run_id: str, agent_id: str) -> dict[str, Any]:
        final_run_id, final_agent_id = self.agent_mapper.to_stats_input(run_id, agent_id)
        result = self.agent_service.get_agent_stats(final_run_id, final_agent_id)
        return self.agent_mapper.to_stats_dict(result)

    def agent_context(self, run_id: str, agent_id: str) -> dict[str, Any]:
        final_run_id, final_agent_id = self.agent_mapper.to_context_input(run_id, agent_id)
        result = self.agent_service.list_agent_context(final_run_id, final_agent_id)
        return self.agent_mapper.to_context_dict(result)

    def agent_models(self, run_id: str) -> dict[str, Any]:
        final_run_id = self.agent_mapper.to_models_input(run_id)
        result = self.agent_service.list_agent_models(final_run_id)
        return self.agent_mapper.to_models_dict(result)

    def agent_providers(self) -> dict[str, Any]:
        result = self.agent_service.list_llm_providers()
        return self.agent_mapper.to_llm_providers_dict(result)

    def agent_tools(self, run_id: str) -> dict[str, Any]:
        final_run_id = self.agent_mapper.to_tools_input(run_id)
        result = self.agent_service.get_agent_tools(final_run_id)
        return self.agent_mapper.to_tools_dict(result)

    def agent_model(self, run_id: str, provider: str, model: str) -> dict[str, Any]:
        final_run_id, final_provider, final_model = self.agent_mapper.to_select_model_input(
            run_id,
            provider,
            model,
        )
        result = self.agent_service.select_agent_model(
            run_id=final_run_id,
            provider=final_provider,
            model=final_model,
        )
        return self.agent_mapper.to_select_model_dict(result)

    def delete_run(self, run_id: str) -> dict[str, Any]:
        result = self.run_service.delete_run(run_id.strip())
        return self.run_mapper.to_delete_dict(result)

    def action_done(self, run_id: str, action_uid: str) -> dict[str, Any]:
        request = self.run_mapper.to_action_done_input(run_id, action_uid)
        result = self.run_service.mark_notify_action_done(
            request,
        )
        return self.run_mapper.to_action_done_dict(result)

    def register_webhook(
        self,
        webhook: str,
        *,
        method: str = "POST",
        auth: str = "signed",
        payload_source: str = "body_json",
        token_header: str | None = None,
    ) -> dict[str, Any]:
        try:
            request = self.webhook_wait_mapper.to_register_input(
                webhook,
                method=method,
                auth=auth,
                payload_source=payload_source,
                token_header=token_header,
            )
        except ValueError as exc:
            return self.webhook_wait_mapper.to_register_error_dict(webhook, str(exc))
        result = self.wait_service.register_webhook(request)
        return self.webhook_wait_mapper.to_register_dict(result)

    def list_webhooks(self) -> list[dict[str, Any]]:
        result = self.wait_service.list_webhooks()
        return self.webhook_wait_mapper.to_list_dict(result)

    def remove_webhook(self, webhook: str) -> dict[str, Any]:
        request = self.webhook_wait_mapper.to_remove_input(webhook)
        result = self.wait_service.remove_webhook(request)
        return self.webhook_wait_mapper.to_remove_dict(result)

    def update_webhook_secret(self, webhook: str, secret_env_name: str) -> dict[str, Any]:
        try:
            request = self.webhook_wait_mapper.to_update_secret_input(webhook, secret_env_name)
        except ValueError as exc:
            return self.webhook_wait_mapper.to_update_secret_error_dict(webhook, str(exc))
        result = self.wait_service.update_webhook_secret(request)
        return self.webhook_wait_mapper.to_update_secret_dict(result)

    def status(self, run_id: str) -> dict[str, object] | None:
        result = self.query_service.get_status(run_id.strip())
        if result is None:
            return None
        return self.status_mapper.to_status_dict(result)

    def logs(
        self,
        run_id: str,
        *,
        after_sequence: int | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        return self.query_service.get_logs(
            run_id,
            after_sequence=after_sequence,
            limit=limit,
        )

    def observe(
        self,
        run_id: str,
        *,
        after_sequence: int | None = None,
        tail: int | None = None,
    ) -> Iterator[dict[str, Any] | None]:
        request = self.observe_mapper.to_observe_input(
            run_id,
            after=after_sequence,
            tail=tail,
        )
        results = self.observe_service.observe(request)
        return map(self.observe_mapper.to_frame, results)

    def list_runs(
        self,
        *,
        limit: int = 20,
        statuses: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        return self.query_service.list_runs(limit=limit, statuses=statuses)
