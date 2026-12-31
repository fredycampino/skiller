from __future__ import annotations

from dataclasses import dataclass
from typing import cast

from stui.port.agent_port import AgentPort
from stui.port.event_models import (
    LogEvent,
    LogEventType,
    OutputPayload,
    RunFinishedPayload,
    RunWaitingPayload,
    StepErrorPayload,
    WaitInputOutputValue,
)
from stui.port.session_store_port import SessionStorePort
from stui.usecase.event_transcript_mapper import EventTranscriptMapper
from stui.usecase.run_event_context import RunEventContext, RunStatus
from stui.usecase.tool_approval_use_case import pending_approval
from stui.viewmodel.console_screen_state import (
    ConsoleScreenState,
    PromptMode,
    ViewStatusKind,
)


@dataclass(frozen=True)
class EventStateResult:
    state: ConsoleScreenState


@dataclass(frozen=True)
class EventStateUseCase:
    context: RunEventContext
    agent_port: AgentPort
    session_store_port: SessionStorePort
    transcript_mapper: EventTranscriptMapper

    def execute(
        self,
        *,
        state: ConsoleScreenState,
        events: list[LogEvent],
    ) -> EventStateResult:
        if not events:
            return EventStateResult(state=state)

        state.tool_approval = pending_approval(events, state.tool_approval)
        transcript_items = self.transcript_mapper.to_transcript(events)
        state.transcript.items = transcript_items
        self._project_event(
            state=state,
            event=_most_recent_event(events),
        )
        return EventStateResult(state=state)

    def _project_event(
        self,
        *,
        state: ConsoleScreenState,
        event: LogEvent,
    ) -> None:
        if event.event_type in {LogEventType.RUN_CREATE, LogEventType.RUN_RESUME}:
            return

        if event.event_type == LogEventType.INPUT_RECEIVED:
            return

        keeps_interrupting = (
            event.event_type in {LogEventType.AGENT_INTERRUPTED, LogEventType.STEP_SUCCESS}
            or (
                event.event_type == LogEventType.STEP_STARTED
                and event.step_type in {"agent", "wait_input", "wait_webhook", "wait_channel"}
            )
        )
        if state.view_status.kind == ViewStatusKind.INTERRUPTING and keeps_interrupting:
            return

        resolves_interrupt = event.event_type in {
            LogEventType.AGENT_INTERRUPTED,
            LogEventType.STEP_STARTED,
            LogEventType.STEP_SUCCESS,
        }
        if resolves_interrupt and state.prompt.mode == PromptMode.INTERRUPT_PENDING:
            state.prompt.mode = PromptMode.DEFAULT

        if resolves_interrupt:
            state.set_status(kind=ViewStatusKind.RUNNING)
            self.context.status = RunStatus.RUNNING
            return

        if event.event_type in {
            LogEventType.AGENT_ASSISTANT_MESSAGE,
            LogEventType.AGENT_FINAL_ASSISTANT_MESSAGE,
            LogEventType.AGENT_TOOL_CALL,
            LogEventType.AGENT_TOOL_APPROVAL_REQUESTED,
            LogEventType.AGENT_TOOL_APPROVAL_RESOLVED,
            LogEventType.AGENT_TOOL_RESULT,
            LogEventType.AGENT_MAX_TURNS_EXHAUSTED,
            LogEventType.AGENT_CONTEXT_COMPACTED,
        }:
            if state.view_status.kind != ViewStatusKind.INTERRUPTING:
                state.set_status(kind=ViewStatusKind.RUNNING)
            self.context.status = RunStatus.RUNNING
            return

        if event.event_type == LogEventType.STEP_ERROR:
            payload: StepErrorPayload = event.payload
            state.set_prompt(
                text=state.prompt.text,
                cursor_position=state.prompt.cursor_position,
                mode=PromptMode.DEFAULT,
            )
            self.context.status = RunStatus.FAILED
            state.set_status(kind=ViewStatusKind.ERROR, message=payload.error or "step failed")
            return

        if event.event_type == LogEventType.OBSERVER_LOOP_ERROR:
            if self.context.status == RunStatus.RUNNING:
                self.agent_port.interrupt(self.context.run_id)
            state.set_status(kind=ViewStatusKind.ERROR, message="Observer error")
            return

        if (
            event.event_type == LogEventType.RUN_WAITING
            and event.step_type == "wait_webhook"
        ):
            self.context.status = RunStatus.WAITING_WEBHOOK
            state.set_status(kind=ViewStatusKind.WAITING)
            state.set_prompt(
                text=state.prompt.text,
                cursor_position=state.prompt.cursor_position,
                mode=PromptMode.DEFAULT,
            )
            return

        if (
            event.event_type == LogEventType.RUN_WAITING
            and event.step_type == "wait_input"
        ):
            payload: RunWaitingPayload = event.payload
            self.context.status = RunStatus.WAITING_INPUT
            state.set_status(
                kind=ViewStatusKind.WAITING,
                message=_waiting_prompt(payload.output),
            )
            state.set_prompt(
                text=state.prompt.text,
                cursor_position=state.prompt.cursor_position,
                mode=PromptMode.DEFAULT,
            )
            return

        if event.event_type == LogEventType.RUN_WAITING:
            waiting_status = _resolve_waiting_status(event)
            self.context.status = waiting_status
            state.set_status(kind=ViewStatusKind.WAITING)
            state.set_prompt(
                text=state.prompt.text,
                cursor_position=state.prompt.cursor_position,
                mode=PromptMode.DEFAULT,
            )
            return

        if event.event_type == LogEventType.RUN_FINISHED:
            payload: RunFinishedPayload = event.payload
            normalized_status = payload.status.strip().lower()
            state.set_prompt(
                text=state.prompt.text,
                cursor_position=state.prompt.cursor_position,
                mode=PromptMode.DEFAULT,
            )
            if normalized_status == "succeeded":
                state.set_status(kind=ViewStatusKind.HIDDEN)
                self.context.status = RunStatus.SUCCESS
                self.session_store_port.clear()
                return
            state.set_status(kind=ViewStatusKind.ERROR, message=normalized_status or "failed")
            self.context.status = RunStatus.FAILED
            self.session_store_port.clear()


def _waiting_prompt(output: OutputPayload) -> str:
    value = cast(WaitInputOutputValue, output.value)
    return value.prompt.strip()


def _resolve_waiting_status(event: LogEvent) -> RunStatus:
    normalized = (event.step_type or "").strip().lower()
    if normalized == "wait_input":
        return RunStatus.WAITING_INPUT
    if normalized == "wait_webhook":
        return RunStatus.WAITING_WEBHOOK
    if normalized == "wait_channel":
        return RunStatus.WAITING_CHANNEL
    return RunStatus.WAITING_WEBHOOK


def _most_recent_event(events: list[LogEvent]) -> LogEvent:
    return max(events, key=lambda event: (event.created_at, event.sequence))
