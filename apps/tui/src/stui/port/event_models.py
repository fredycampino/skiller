from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TypeAlias

JsonScalar: TypeAlias = str | int | float | bool | None
JsonValue: TypeAlias = JsonScalar | list["JsonValue"] | dict[str, "JsonValue"]
JsonObject: TypeAlias = dict[str, JsonValue]


@dataclass(frozen=True)
class AgentOutputValue:
    data: JsonObject | None = None


@dataclass(frozen=True)
class AssignOutputValue:
    assigned: JsonValue = None


@dataclass(frozen=True)
class SendOutputValue:
    channel: str = ""
    key: str = ""
    message: str = ""
    message_id: str | None = None


class NotifyOutputFormat(StrEnum):
    SIMPLE = "simple"
    STRUCTURED = "structured"
    MARKDOWN = "markdown"


class NotifyActionStatus(StrEnum):
    DONE = "done"


class ActionPostArg(StrEnum):
    LOAD_SESSION = "load_session"


@dataclass(frozen=True)
class ActionBaseValue:
    uid: str
    type: str
    label: str


@dataclass(frozen=True)
class ActionOpenUrlValue(ActionBaseValue):
    message: str | None = None
    url: str = ""
    auto: bool = False


@dataclass(frozen=True)
class ActionRunValue(ActionBaseValue):
    arg: str
    params: str | None = None
    auto: bool = False


@dataclass(frozen=True)
class ActionPostValue(ActionBaseValue):
    arg: ActionPostArg
    params: str | None = None
    auto: bool = False


ActionValue: TypeAlias = ActionBaseValue | ActionOpenUrlValue | ActionRunValue | ActionPostValue


@dataclass(frozen=True)
class NotifyOutputValue:
    message: str
    format: NotifyOutputFormat = NotifyOutputFormat.SIMPLE


@dataclass(frozen=True)
class NotifyActionValue:
    message: str
    action: ActionValue
    format: NotifyOutputFormat = NotifyOutputFormat.SIMPLE


@dataclass(frozen=True)
class ShellOutputValue:
    ok: bool = False
    exit_code: int = 0
    stdout: str = ""
    stderr: str = ""


@dataclass(frozen=True)
class RouteOutputValue:
    next_step_id: str = ""


@dataclass(frozen=True)
class WaitInputOutputValue:
    prompt: str = ""
    payload: JsonObject | None = None


@dataclass(frozen=True)
class WaitWebhookOutputValue:
    webhook: str = ""
    key: str = ""
    payload: JsonObject | None = None


@dataclass(frozen=True)
class WaitChannelOutputValue:
    channel: str = ""
    key: str = ""
    payload: JsonObject | None = None


@dataclass(frozen=True)
class McpOutputValue:
    data: JsonObject | None = None


OutputValue: TypeAlias = (
    AgentOutputValue
    | AssignOutputValue
    | SendOutputValue
    | NotifyOutputValue
    | NotifyActionValue
    | ShellOutputValue
    | RouteOutputValue
    | WaitInputOutputValue
    | WaitWebhookOutputValue
    | WaitChannelOutputValue
    | McpOutputValue
)


class LogEventType(StrEnum):
    RUN_CREATE = "RUN_CREATE"
    RUN_RESUME = "RUN_RESUME"
    RUN_SNAPSHOT_UPDATED = "RUN_SNAPSHOT_UPDATED"
    RUN_SNAPSHOT_FAILED = "RUN_SNAPSHOT_FAILED"
    RUN_MODEL_UPDATED = "RUN_MODEL_UPDATED"
    STEP_STARTED = "STEP_STARTED"
    STEP_SUCCESS = "STEP_SUCCESS"
    STEP_ERROR = "STEP_ERROR"
    RUN_WAITING = "RUN_WAITING"
    RUN_FINISHED = "RUN_FINISHED"
    ACTION_DONE = "ACTION_DONE"
    INPUT_RECEIVED = "INPUT_RECEIVED"
    AGENT_ASSISTANT_MESSAGE = "AGENT_ASSISTANT_MESSAGE"
    AGENT_FINAL_ASSISTANT_MESSAGE = "AGENT_FINAL_ASSISTANT_MESSAGE"
    AGENT_TOOL_CALL = "AGENT_TOOL_CALL"
    AGENT_TOOL_APPROVAL_REQUESTED = "AGENT_TOOL_APPROVAL_REQUESTED"
    AGENT_TOOL_APPROVAL_RESOLVED = "AGENT_TOOL_APPROVAL_RESOLVED"
    AGENT_TOOL_RESULT = "AGENT_TOOL_RESULT"
    AGENT_INTERRUPTED = "AGENT_INTERRUPTED"
    AGENT_MAX_TURNS_EXHAUSTED = "AGENT_MAX_TURNS_EXHAUSTED"
    AGENT_CONTEXT_COMPACTED = "AGENT_CONTEXT_COMPACTED"
    OBSERVER_LOOP_ERROR = "OBSERVER_LOOP_ERROR"


@dataclass(frozen=True)
class OutputPayload:
    text: str
    value: OutputValue | None
    body_ref: str | None
    text_ref: str | None = None


@dataclass(frozen=True)
class RunCreatePayload:
    flow_path: str


@dataclass(frozen=True)
class RunResumePayload:
    source: str


@dataclass(frozen=True)
class RunSnapshotUpdatedPayload:
    flow_path: str


@dataclass(frozen=True)
class RunSnapshotFailedPayload:
    flow_path: str
    error: str


@dataclass(frozen=True)
class RunModelUpdatedPayload:
    provider: str
    model: str


@dataclass(frozen=True)
class AgentContextCompactedPayload:
    context_id: str
    compaction_id: int
    system_tokens: int
    estimated_request_tokens: int
    estimated_request_compacted_tokens: int
    target_tokens: int
    window_tokens: int


@dataclass(frozen=True)
class StepStartedPayload:
    pass


@dataclass(frozen=True)
class StepSuccessPayload:
    output: OutputPayload
    next_step_id: str | None = None


@dataclass(frozen=True)
class StepErrorPayload:
    error: str


@dataclass(frozen=True)
class RunWaitingPayload:
    output: OutputPayload


@dataclass(frozen=True)
class RunFinishedPayload:
    status: str
    error: str | None = None
    action: ActionValue | None = None


@dataclass(frozen=True)
class InputReceivedPayload:
    payload: dict[str, JsonValue]


@dataclass(frozen=True)
class ActionDonePayload:
    uid: str
    type: str
    status: NotifyActionStatus


@dataclass(frozen=True)
class AgentGenerationMetricsPayload:
    total_duration_ns: int | None
    model_load_duration_ns: int | None
    input_tokens: int | None
    input_processing_duration_ns: int | None
    output_tokens: int | None
    output_generation_duration_ns: int | None


@dataclass(frozen=True)
class AgentAssistantMessagePayload:
    text: str
    total_tokens: int
    usage: AgentUsagePayload | None
    generation_metrics: AgentGenerationMetricsPayload | None
    context: AgentContextPayload | None


@dataclass(frozen=True)
class AgentFinalAssistantMessagePayload:
    text: str
    total_tokens: int
    usage: AgentUsagePayload | None
    generation_metrics: AgentGenerationMetricsPayload | None
    context: AgentContextPayload | None


@dataclass(frozen=True)
class AgentUsagePayload:
    prompt_tokens: int | None
    estimated_system_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    cache_read_tokens: int | None
    cache_write_tokens: int | None
    provider: str | None
    model: str | None


@dataclass(frozen=True)
class AgentContextPayload:
    effective_window_tokens: int | None
    max_total_tokens_ratio: float | None
    window_width_tokens: int | None = None
    model_context_window_tokens: int | None = None


@dataclass(frozen=True)
class AgentToolCallPayload:
    type: str
    turn_id: str
    parent_sequence: int | None
    tool_call_id: str
    tool: str
    args: dict[str, JsonValue]


class ToolApprovalResolution(StrEnum):
    APPROVED = "approved"
    DENIED = "denied"


@dataclass(frozen=True)
class AgentToolApprovalRequestedPayload:
    turn_id: str
    tool_call_id: str
    tool: str
    approval_id: str
    args: dict[str, JsonValue]


@dataclass(frozen=True)
class AgentToolApprovalResolvedPayload:
    turn_id: str
    tool_call_id: str
    tool: str
    approval_id: str
    resolution: ToolApprovalResolution


class AgentToolResultStatus(StrEnum):
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    TIMEOUT = "TIMEOUT"
    INTERRUPTED = "INTERRUPTED"


@dataclass(frozen=True)
class AgentToolResultPayload:
    type: str
    turn_id: str
    parent_sequence: int | None
    tool_call_id: str
    tool: str
    status: AgentToolResultStatus
    data: dict[str, JsonValue]
    text: str | None
    error: str | None


class AgentStopReason(StrEnum):
    INTERRUPTED = "interrupted"
    MAX_TURNS_EXHAUSTED = "max_turns_exhausted"


@dataclass(frozen=True)
class AgentLifecyclePayload:
    turn_id: str
    stop_reason: AgentStopReason


@dataclass(frozen=True)
class ErrorPayload:
    error: str


LogEventPayload: TypeAlias = (
    RunCreatePayload
    | RunResumePayload
    | RunSnapshotUpdatedPayload
    | RunSnapshotFailedPayload
    | RunModelUpdatedPayload
    | AgentContextCompactedPayload
    | StepStartedPayload
    | StepSuccessPayload
    | StepErrorPayload
    | RunWaitingPayload
    | RunFinishedPayload
    | InputReceivedPayload
    | ActionDonePayload
    | AgentAssistantMessagePayload
    | AgentFinalAssistantMessagePayload
    | AgentToolApprovalRequestedPayload
    | AgentToolApprovalResolvedPayload
    | AgentToolCallPayload
    | AgentToolResultPayload
    | AgentLifecyclePayload
    | ErrorPayload
)


@dataclass(frozen=True)
class LogEvent:
    sequence: int
    event_id: str
    run_id: str
    event_type: LogEventType
    step_id: str | None
    step_type: str | None
    agent_sequence: int | None
    created_at: str
    payload: LogEventPayload
