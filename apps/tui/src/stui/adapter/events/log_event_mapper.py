from __future__ import annotations

from typing import Literal, TypeAlias, TypeVar

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError

from stui.adapter.events.cli_log_event import CliLogEvent
from stui.port.event_models import (
    ActionBaseValue,
    ActionDonePayload,
    ActionOpenUrlValue,
    ActionPostArg,
    ActionPostValue,
    ActionRunValue,
    AgentAssistantMessagePayload,
    AgentContextCompactedPayload,
    AgentContextPayload,
    AgentFinalAssistantMessagePayload,
    AgentGenerationMetricsPayload,
    AgentLifecyclePayload,
    AgentOutputValue,
    AgentStopReason,
    AgentToolApprovalRequestedPayload,
    AgentToolApprovalResolvedPayload,
    AgentToolCallPayload,
    AgentToolResultPayload,
    AgentToolResultStatus,
    AgentUsagePayload,
    AssignOutputValue,
    InputReceivedPayload,
    LogEvent,
    LogEventPayload,
    LogEventType,
    McpOutputValue,
    NotifyActionStatus,
    NotifyActionValue,
    NotifyOutputFormat,
    NotifyOutputValue,
    OutputPayload,
    OutputValue,
    RouteOutputValue,
    RunCreatePayload,
    RunFinishedPayload,
    RunModelUpdatedPayload,
    RunResumePayload,
    RunSnapshotFailedPayload,
    RunSnapshotUpdatedPayload,
    RunWaitingPayload,
    SendOutputValue,
    ShellOutputValue,
    StepErrorPayload,
    StepStartedPayload,
    StepSuccessPayload,
    ToolApprovalResolution,
    WaitChannelOutputValue,
    WaitInputOutputValue,
    WaitWebhookOutputValue,
)

JsonObject: TypeAlias = dict[str, JsonValue]
ModelT = TypeVar("ModelT", bound=BaseModel)


class OutputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    value: JsonObject | None = None
    body_ref: str | None = None
    text_ref: str | None = None


class NotifyOutputValueModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = ""
    format: NotifyOutputFormat = NotifyOutputFormat.SIMPLE


class ActionValueModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    uid: str
    type: str
    label: str


class ActionOpenUrlValueModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    uid: str
    type: Literal["open_url", "show_url"]
    label: str
    message: str | None = None
    url: str
    auto: bool = False


class ActionRunValueModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    uid: str
    type: Literal["run"]
    label: str
    arg: str
    params: str | None = None
    auto: bool = False


class ActionPostValueModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    uid: str
    type: Literal["post"]
    label: str
    arg: str
    params: str | None = None
    auto: bool = False


class NotifyActionValueModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = ""
    format: NotifyOutputFormat = NotifyOutputFormat.SIMPLE
    action: JsonObject


class RunCreateModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    flow_path: str


class RunResumeModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str


class RunSnapshotUpdatedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    flow_path: str


class RunSnapshotFailedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    flow_path: str
    error: str


class RunModelUpdatedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    model: str


class AgentContextCompactedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context_id: str
    compaction_id: int
    system_tokens: int
    estimated_request_tokens: int
    estimated_request_compacted_tokens: int
    target_tokens: int
    window_tokens: int


class StepStartedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StepSuccessModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    output: OutputModel
    next_step_id: str | None = Field(default=None, alias="next")


class RunWaitingModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    output: OutputModel


class StepErrorModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error: str


class AgentOutputValueModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: JsonObject | None = None


class AssignOutputValueModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assigned: JsonValue = None


class SendOutputValueModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel: str = ""
    key: str = ""
    message: str = ""
    message_id: str | None = None


class ShellOutputValueModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = False
    exit_code: int = 0
    stdout: str = ""
    stderr: str = ""


class RouteOutputValueModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    next_step_id: str = ""


class WaitInputOutputValueModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = ""
    payload: JsonObject | None = None


class WaitWebhookOutputValueModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    webhook: str = ""
    key: str = ""
    payload: JsonObject | None = None


class WaitChannelOutputValueModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel: str = ""
    key: str = ""
    payload: JsonObject | None = None


class McpOutputValueModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: JsonObject | None = None


class RunFinishedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str
    error: str | None = None
    action: JsonObject | None = None


class InputReceivedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    payload: JsonObject


class ActionDoneModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    uid: str
    type: str
    status: NotifyActionStatus


class AgentUsageModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt_tokens: int | None
    estimated_system_tokens: int | None = None
    output_tokens: int | None
    total_tokens: int | None
    cache_read_tokens: int | None
    cache_write_tokens: int | None
    provider: str | None
    model: str | None


class AgentContextModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    effective_window_tokens: int | None
    max_total_tokens_ratio: float | None
    window_width_tokens: int | None = None
    model_context_window_tokens: int | None = None


class AgentGenerationMetricsModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_duration_ns: int | None
    model_load_duration_ns: int | None
    input_tokens: int | None
    input_processing_duration_ns: int | None
    output_tokens: int | None
    output_generation_duration_ns: int | None


class AgentAssistantMessageModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    total_tokens: int
    usage: AgentUsageModel | None
    generation_metrics: AgentGenerationMetricsModel | None = None
    context: AgentContextModel | None


class AgentFinalAssistantMessageModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    total_tokens: int
    usage: AgentUsageModel | None
    generation_metrics: AgentGenerationMetricsModel | None = None
    context: AgentContextModel | None


class AgentToolCallModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["tool_call"]
    turn_id: str
    parent_sequence: int | None = None
    tool_call_id: str
    tool: str
    args: JsonObject


class AgentToolApprovalModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    turn_id: str
    tool_call_id: str
    tool: str
    approval_id: str = Field(min_length=1)


class AgentToolApprovalRequestedModel(AgentToolApprovalModel):
    args: JsonObject


class AgentToolApprovalResolvedModel(AgentToolApprovalModel):
    resolution: ToolApprovalResolution


class AgentToolResultModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["tool_result"]
    turn_id: str
    parent_sequence: int | None = None
    tool_call_id: str
    tool: str
    status: AgentToolResultStatus
    data: JsonObject
    text: str | None = None
    error: str | None = None


class AgentLifecycleModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    turn_id: str
    stop_reason: AgentStopReason


class LogEventMapper:
    def map(self, event: CliLogEvent) -> LogEvent:
        return LogEvent(
            sequence=event.sequence,
            event_id=event.event_id,
            run_id=event.run_id,
            event_type=event.event_type,
            step_id=event.step_id,
            step_type=event.step_type,
            agent_sequence=event.agent_sequence,
            created_at=event.created_at,
            payload=self._payload(event),
        )

    def _payload(self, event: CliLogEvent) -> LogEventPayload:
        event_type = event.event_type
        payload = event.payload

        if event_type == LogEventType.RUN_CREATE:
            model = _validate_model(RunCreateModel, payload, "payload")
            return RunCreatePayload(flow_path=model.flow_path)

        if event_type == LogEventType.RUN_RESUME:
            model = _validate_model(RunResumeModel, payload, "payload")
            return RunResumePayload(source=model.source)

        if event_type == LogEventType.RUN_SNAPSHOT_UPDATED:
            model = _validate_model(RunSnapshotUpdatedModel, payload, "payload")
            return RunSnapshotUpdatedPayload(flow_path=model.flow_path)

        if event_type == LogEventType.RUN_SNAPSHOT_FAILED:
            model = _validate_model(RunSnapshotFailedModel, payload, "payload")
            return RunSnapshotFailedPayload(
                flow_path=model.flow_path,
                error=model.error,
            )

        if event_type == LogEventType.RUN_MODEL_UPDATED:
            model = _validate_model(RunModelUpdatedModel, payload, "payload")
            return RunModelUpdatedPayload(provider=model.provider, model=model.model)

        if event_type == LogEventType.AGENT_CONTEXT_COMPACTED:
            model = _validate_model(AgentContextCompactedModel, payload, "payload")
            return AgentContextCompactedPayload(
                context_id=model.context_id,
                compaction_id=model.compaction_id,
                system_tokens=model.system_tokens,
                estimated_request_tokens=model.estimated_request_tokens,
                estimated_request_compacted_tokens=model.estimated_request_compacted_tokens,
                target_tokens=model.target_tokens,
                window_tokens=model.window_tokens,
            )

        if event_type == LogEventType.STEP_STARTED:
            _validate_model(StepStartedModel, payload, "payload")
            return StepStartedPayload()

        if event_type == LogEventType.STEP_SUCCESS:
            model = _validate_model(StepSuccessModel, payload, "payload")
            return StepSuccessPayload(
                output=_to_output_payload(event.step_type, model.output),
                next_step_id=model.next_step_id,
            )

        if event_type == LogEventType.STEP_ERROR:
            model = _validate_model(StepErrorModel, payload, "payload")
            return StepErrorPayload(error=model.error)

        if event_type == LogEventType.RUN_WAITING:
            model = _validate_model(RunWaitingModel, payload, "payload")
            return RunWaitingPayload(output=_to_output_payload(event.step_type, model.output))

        if event_type == LogEventType.RUN_FINISHED:
            model = _validate_model(RunFinishedModel, payload, "payload")
            action = (
                _to_action_value(model.action, "payload.action")
                if model.action is not None
                else None
            )
            return RunFinishedPayload(
                status=model.status,
                error=model.error,
                action=action,
            )

        if event_type == LogEventType.ACTION_DONE:
            model = _validate_model(ActionDoneModel, payload, "payload")
            uid = model.uid.strip()
            if not uid:
                raise RuntimeError("logs command returned invalid payload: action uid is required")
            return ActionDonePayload(
                uid=uid,
                type=model.type,
                status=model.status,
            )

        if event_type == LogEventType.INPUT_RECEIVED:
            model = _validate_model(InputReceivedModel, payload, "payload")
            return InputReceivedPayload(payload=model.payload)

        if event_type == LogEventType.AGENT_ASSISTANT_MESSAGE:
            model = _validate_model(
                AgentAssistantMessageModel,
                _agent_message_payload(payload),
                "payload",
            )
            return AgentAssistantMessagePayload(
                text=model.text,
                total_tokens=model.total_tokens,
                usage=_to_agent_usage_payload(model.usage),
                generation_metrics=_to_generation_metrics_payload(model.generation_metrics),
                context=_to_agent_context_payload(model.context),
            )

        if event_type == LogEventType.AGENT_FINAL_ASSISTANT_MESSAGE:
            model = _validate_model(
                AgentFinalAssistantMessageModel,
                _agent_message_payload(payload),
                "payload",
            )
            return AgentFinalAssistantMessagePayload(
                text=model.text,
                total_tokens=model.total_tokens,
                usage=_to_agent_usage_payload(model.usage),
                generation_metrics=_to_generation_metrics_payload(model.generation_metrics),
                context=_to_agent_context_payload(model.context),
            )

        if event_type == LogEventType.AGENT_TOOL_CALL:
            model = _validate_model(AgentToolCallModel, payload, "payload")
            return AgentToolCallPayload(
                type=model.type,
                turn_id=model.turn_id,
                parent_sequence=model.parent_sequence,
                tool_call_id=model.tool_call_id,
                tool=model.tool,
                args=model.args,
            )

        if event_type == LogEventType.AGENT_TOOL_APPROVAL_REQUESTED:
            model = _validate_model(AgentToolApprovalRequestedModel, payload, "payload")
            return AgentToolApprovalRequestedPayload(
                turn_id=model.turn_id,
                tool_call_id=model.tool_call_id,
                tool=model.tool,
                approval_id=model.approval_id,
                args=model.args,
            )

        if event_type == LogEventType.AGENT_TOOL_APPROVAL_RESOLVED:
            model = _validate_model(AgentToolApprovalResolvedModel, payload, "payload")
            return AgentToolApprovalResolvedPayload(
                turn_id=model.turn_id,
                tool_call_id=model.tool_call_id,
                tool=model.tool,
                approval_id=model.approval_id,
                resolution=model.resolution,
            )

        if event_type == LogEventType.AGENT_TOOL_RESULT:
            model = _validate_model(AgentToolResultModel, payload, "payload")
            return AgentToolResultPayload(
                type=model.type,
                turn_id=model.turn_id,
                parent_sequence=model.parent_sequence,
                tool_call_id=model.tool_call_id,
                tool=model.tool,
                status=model.status,
                data=model.data,
                text=model.text,
                error=model.error,
            )

        if event_type in {
            LogEventType.AGENT_INTERRUPTED,
            LogEventType.AGENT_MAX_TURNS_EXHAUSTED,
        }:
            model = _validate_model(AgentLifecycleModel, payload, "payload")
            return AgentLifecyclePayload(
                turn_id=model.turn_id,
                stop_reason=model.stop_reason,
            )

        raise RuntimeError(f"unsupported log event type: {event_type}")


def _to_output_payload(step_type: str | None, model: OutputModel) -> OutputPayload:
    return OutputPayload(
        text=model.text,
        value=_to_output_value(step_type, model.value),
        body_ref=model.body_ref,
        text_ref=model.text_ref,
    )


def _to_agent_usage_payload(model: AgentUsageModel | None) -> AgentUsagePayload | None:
    if model is None:
        return None
    return AgentUsagePayload(
        prompt_tokens=model.prompt_tokens,
        estimated_system_tokens=model.estimated_system_tokens,
        output_tokens=model.output_tokens,
        total_tokens=model.total_tokens,
        cache_read_tokens=model.cache_read_tokens,
        cache_write_tokens=model.cache_write_tokens,
        provider=model.provider,
        model=model.model,
    )


def _to_agent_context_payload(model: AgentContextModel | None) -> AgentContextPayload | None:
    if model is None:
        return None
    return AgentContextPayload(
        effective_window_tokens=model.effective_window_tokens,
        max_total_tokens_ratio=model.max_total_tokens_ratio,
        window_width_tokens=model.window_width_tokens,
        model_context_window_tokens=model.model_context_window_tokens,
    )


def _agent_message_payload(payload: JsonObject) -> JsonObject:
    normalized = dict(payload)
    if "usage" not in normalized:
        normalized["usage"] = None
    if "context" not in normalized:
        normalized["context"] = None
    return normalized


def _to_output_value(step_type: str | None, value: JsonObject | None) -> OutputValue:
    output_value = value or {}
    normalized_step_type = (step_type or "").strip().lower()

    if normalized_step_type == "agent":
        model = _validate_model(AgentOutputValueModel, output_value, "output.value")
        return AgentOutputValue(data=model.data)

    if normalized_step_type == "assign":
        model = _validate_model(AssignOutputValueModel, output_value, "output.value")
        return AssignOutputValue(assigned=model.assigned)

    if normalized_step_type == "send":
        model = _validate_model(SendOutputValueModel, output_value, "output.value")
        return SendOutputValue(
            channel=model.channel,
            key=model.key,
            message=model.message,
            message_id=model.message_id,
        )

    if normalized_step_type == "notify":
        if output_value.get("action") is not None:
            model = _validate_model(NotifyActionValueModel, output_value, "output.value")
            return NotifyActionValue(
                message=model.message,
                format=model.format,
                action=_to_action_value(model.action, "output.value.action"),
            )
        model = _validate_model(
            NotifyOutputValueModel,
            _notify_output_payload(output_value),
            "output.value",
        )
        return NotifyOutputValue(
            message=model.message,
            format=model.format,
        )

    if normalized_step_type == "shell":
        model = _validate_model(ShellOutputValueModel, output_value, "output.value")
        return ShellOutputValue(
            ok=model.ok,
            exit_code=model.exit_code,
            stdout=model.stdout,
            stderr=model.stderr,
        )

    if normalized_step_type in {"switch", "when"}:
        model = _validate_model(RouteOutputValueModel, output_value, "output.value")
        return RouteOutputValue(next_step_id=model.next_step_id)

    if normalized_step_type == "wait_input":
        model = _validate_model(WaitInputOutputValueModel, output_value, "output.value")
        return WaitInputOutputValue(prompt=model.prompt, payload=model.payload)

    if normalized_step_type == "wait_webhook":
        model = _validate_model(
            WaitWebhookOutputValueModel,
            output_value,
            "output.value",
        )
        return WaitWebhookOutputValue(
            webhook=model.webhook,
            key=model.key,
            payload=model.payload,
        )

    if normalized_step_type == "wait_channel":
        model = _validate_model(
            WaitChannelOutputValueModel,
            output_value,
            "output.value",
        )
        return WaitChannelOutputValue(
            channel=model.channel,
            key=model.key,
            payload=model.payload,
        )

    if normalized_step_type == "mcp":
        model = _validate_model(McpOutputValueModel, output_value, "output.value")
        return McpOutputValue(data=model.data)

    raise RuntimeError(f"unsupported output step type: {step_type}")


def _notify_output_payload(value: JsonObject) -> JsonObject:
    payload: JsonObject = {
        "message": value.get("message", ""),
    }
    if "format" in value:
        payload["format"] = value["format"]
    return payload


def _to_action_value(value: JsonObject, label: str) -> ActionBaseValue:
    model = _validate_model(ActionValueModel, value, label)
    uid = model.uid.strip()
    if not uid:
        raise RuntimeError(f"logs command returned invalid {label}: action uid is required")
    if model.type in ("open_url", "show_url"):
        open_url = _validate_model(
            ActionOpenUrlValueModel,
            value,
            label,
        )
        return ActionOpenUrlValue(
            uid=uid,
            type=open_url.type,
            label=open_url.label,
            message=open_url.message,
            url=open_url.url,
            auto=open_url.auto,
        )
    if model.type == "run":
        run = _validate_model(
            ActionRunValueModel,
            value,
            label,
        )
        return ActionRunValue(
            uid=uid,
            type=run.type,
            label=run.label,
            arg=run.arg,
            params=run.params,
            auto=run.auto,
        )
    if model.type == "post":
        post = _validate_model(
            ActionPostValueModel,
            value,
            label,
        )
        return ActionPostValue(
            uid=uid,
            type=post.type,
            label=post.label,
            arg=ActionPostArg(post.arg),
            params=post.params,
            auto=post.auto,
        )
    return ActionBaseValue(
        uid=uid,
        type=model.type,
        label=model.label,
    )


def _validate_model(
    model_type: type[ModelT],
    value: object,
    label: str,
) -> ModelT:
    try:
        return model_type.model_validate(value)
    except ValidationError as exc:
        raise RuntimeError(f"logs command returned invalid {label}: {exc}") from exc


def _to_generation_metrics_payload(
    model: AgentGenerationMetricsModel | None,
) -> AgentGenerationMetricsPayload | None:
    if model is None:
        return None
    return AgentGenerationMetricsPayload(
        total_duration_ns=model.total_duration_ns,
        model_load_duration_ns=model.model_load_duration_ns,
        input_tokens=model.input_tokens,
        input_processing_duration_ns=model.input_processing_duration_ns,
        output_tokens=model.output_tokens,
        output_generation_duration_ns=model.output_generation_duration_ns,
    )
