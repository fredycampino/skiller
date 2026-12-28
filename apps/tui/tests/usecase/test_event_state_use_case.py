from __future__ import annotations

import pytest

from apps.tui.tests.support import FakeSessionStorePort
from stui.port.event_models import (
    AgentOutputValue,
    ErrorPayload,
    InputReceivedPayload,
    LogEvent,
    LogEventPayload,
    LogEventType,
    OutputPayload,
    RunFinishedPayload,
    RunWaitingPayload,
    StepErrorPayload,
    StepStartedPayload,
    StepSuccessPayload,
    WaitInputOutputValue,
    WaitWebhookOutputValue,
)
from stui.port.run_port import CommandAck, CommandAckStatus
from stui.usecase.event_state_use_case import EventStateUseCase
from stui.usecase.event_transcript_mapper import EventTranscriptMapper
from stui.usecase.run_event_context import RunEventContext, RunMode, RunStatus
from stui.viewmodel.console_screen_state import (
    ConsoleScreenState,
    PromptMode,
    UserInputItem,
    ViewStatusKind,
)

pytestmark = pytest.mark.unit


class FakeAgentPort:
    def __init__(self) -> None:
        self.interrupt_calls: list[str] = []

    def interrupt(self, run_id: str) -> CommandAck:
        self.interrupt_calls.append(run_id)
        return CommandAck(status=CommandAckStatus.ACCEPTED, run_id=run_id)


def test_event_state_maps_transcript_and_projects_most_recent_event() -> None:
    state = ConsoleScreenState()
    context = _context()
    use_case = _use_case(context=context)

    use_case.execute(
        state=state,
        events=[
            _event(
                LogEventType.RUN_WAITING,
                step_type="wait_input",
                sequence=2,
                created_at="2026-05-12T10:30:15Z",
                payload=_run_waiting_payload("Write a message."),
            ),
            _event(
                LogEventType.INPUT_RECEIVED,
                sequence=1,
                created_at="2026-05-12T10:30:16Z",
                payload=InputReceivedPayload(payload={"text": "hola"}),
            ),
        ],
    )

    assert len(state.transcript.items) == 2
    assert isinstance(state.transcript.items[-1], UserInputItem)
    assert state.transcript.items[-1].text == "hola"
    assert state.view_status.kind == ViewStatusKind.HIDDEN
    assert context.status == RunStatus.RUNNING


def test_event_state_waiting_input_sets_prompt_and_context() -> None:
    state = ConsoleScreenState()
    context = _context()
    use_case = _use_case(context=context)

    use_case.execute(
        state=state,
        events=[
            _event(
                LogEventType.RUN_WAITING,
                step_type="wait_input",
                payload=_run_waiting_payload("Write a message."),
            )
        ],
    )

    assert state.view_status.kind == ViewStatusKind.WAITING
    assert state.view_status.message == "Write a message."
    assert context.status == RunStatus.WAITING_INPUT


def test_event_state_waiting_webhook_sets_waiting_status() -> None:
    state = ConsoleScreenState()
    context = _context()
    use_case = _use_case(context=context)

    use_case.execute(
        state=state,
        events=[
            _event(
                LogEventType.RUN_WAITING,
                step_type="wait_webhook",
                payload=_run_waiting_webhook_payload(),
            )
        ],
    )

    assert state.view_status.kind == ViewStatusKind.WAITING
    assert state.view_status.message == ""
    assert context.status == RunStatus.WAITING_WEBHOOK


def test_event_state_waiting_without_step_type_defaults_to_webhook() -> None:
    state = ConsoleScreenState()
    context = _context()
    use_case = _use_case(context=context)

    use_case.execute(
        state=state,
        events=[
            _event(
                LogEventType.RUN_WAITING,
                step_type="",
                payload=_run_waiting_payload("Write a message."),
            )
        ],
    )

    assert state.view_status.kind == ViewStatusKind.WAITING
    assert state.view_status.message == ""
    assert context.status == RunStatus.WAITING_WEBHOOK


def test_event_state_step_error_sets_error_and_preserves_prompt_text() -> None:
    state = ConsoleScreenState()
    state.set_prompt(text="draft", cursor_position=5)
    state.set_status(kind=ViewStatusKind.WAITING, message="old")
    context = _context()
    use_case = _use_case(context=context)

    use_case.execute(
        state=state,
        events=[
            _event(
                LogEventType.STEP_ERROR,
                payload=StepErrorPayload(error="boom"),
            )
        ],
    )

    assert state.view_status.kind == ViewStatusKind.ERROR
    assert state.view_status.message == "boom"
    assert state.prompt.text == "draft"
    assert state.prompt.cursor_position == 5
    assert context.status == RunStatus.FAILED


def test_event_state_step_success_sets_running_status() -> None:
    state = ConsoleScreenState()
    context = _context()
    use_case = _use_case(context=context)

    use_case.execute(
        state=state,
        events=[
            _event(
                LogEventType.STEP_SUCCESS,
                sequence=2,
                step_type="agent",
                payload=StepSuccessPayload(
                    output=OutputPayload(
                        text="Done",
                        value=AgentOutputValue(
                            data={
                                "final": "Done",
                                "stop_reason": "final",
                            }
                        ),
                        body_ref=None,
                    ),
                ),
            )
        ],
    )

    assert state.view_status.kind == ViewStatusKind.RUNNING
    assert context.status == RunStatus.RUNNING


def test_event_state_projects_waiting_after_recoverable_agent_failure() -> None:
    state = ConsoleScreenState()
    context = _context()
    use_case = _use_case(context=context)

    use_case.execute(
        state=state,
        events=[
            _event(
                LogEventType.STEP_SUCCESS,
                sequence=2,
                step_id="verify_minimax",
                step_type="agent",
                payload=StepSuccessPayload(
                    output=OutputPayload(
                        text="LLM request failed",
                        value=AgentOutputValue(
                            data={
                                "message": "Invalid API key.",
                                "stop_reason": "llm_request_failed",
                            }
                        ),
                        body_ref=None,
                    ),
                    next_step_id="route_minimax_validation",
                ),
            ),
            _event(
                LogEventType.RUN_WAITING,
                sequence=3,
                step_id="select_validation_action",
                step_type="wait_input",
                payload=_run_waiting_payload("Choose 1 or 2"),
            ),
        ],
    )

    assert state.view_status.kind == ViewStatusKind.WAITING
    assert state.view_status.message == "Choose 1 or 2"
    assert context.status == RunStatus.WAITING_INPUT


@pytest.mark.parametrize(
    (
        "event_type",
        "payload",
        "expected_view_status",
        "expected_context_status",
        "expected_message",
    ),
    [
        (
            LogEventType.RUN_FINISHED,
            RunFinishedPayload(status="succeeded"),
            ViewStatusKind.HIDDEN,
            RunStatus.SUCCESS,
            "",
        ),
        (
            LogEventType.RUN_FINISHED,
            RunFinishedPayload(status="failed", error="bad run"),
            ViewStatusKind.ERROR,
            RunStatus.FAILED,
            "failed",
        ),
        (
            LogEventType.OBSERVER_LOOP_ERROR,
            ErrorPayload(error="RuntimeError: boom"),
            ViewStatusKind.ERROR,
            RunStatus.RUNNING,
            "Observer error",
        ),
    ],
)
def test_event_state_projects_terminal_and_observer_status(
    event_type: LogEventType,
    payload: LogEventPayload,
    expected_view_status: ViewStatusKind,
    expected_context_status: RunStatus,
    expected_message: str,
) -> None:
    state = ConsoleScreenState()
    context = _context()
    use_case = _use_case(context=context)

    use_case.execute(state=state, events=[_event(event_type, payload=payload)])

    assert state.view_status.kind == expected_view_status
    assert state.view_status.message == expected_message
    assert context.status == expected_context_status


def test_event_state_clears_stored_session_when_run_finishes() -> None:
    state = ConsoleScreenState()
    context = _context()
    session_store = FakeSessionStorePort()
    use_case = _use_case(context=context, session_store=session_store)

    use_case.execute(
        state=state,
        events=[
            _event(
                LogEventType.RUN_FINISHED,
                payload=RunFinishedPayload(status="succeeded"),
            )
        ],
    )

    assert session_store.clear_calls == 1


def test_event_state_interrupts_running_run_on_observer_error() -> None:
    state = ConsoleScreenState()
    context = _context()
    context.run_id = "run-1"
    agent_port = FakeAgentPort()
    use_case = _use_case(context=context, agent_port=agent_port)

    use_case.execute(
        state=state,
        events=[
            _event(
                LogEventType.OBSERVER_LOOP_ERROR,
                payload=ErrorPayload(error="RuntimeError: boom"),
            )
        ],
    )

    assert agent_port.interrupt_calls == ["run-1"]


def test_event_state_does_not_interrupt_waiting_run_on_observer_error() -> None:
    state = ConsoleScreenState()
    context = _context()
    context.run_id = "run-1"
    context.status = RunStatus.WAITING_INPUT
    agent_port = FakeAgentPort()
    use_case = _use_case(context=context, agent_port=agent_port)

    use_case.execute(
        state=state,
        events=[
            _event(
                LogEventType.OBSERVER_LOOP_ERROR,
                payload=ErrorPayload(error="RuntimeError: boom"),
            )
        ],
    )

    assert agent_port.interrupt_calls == []


def _use_case(
    *,
    context: RunEventContext,
    agent_port: FakeAgentPort | None = None,
    session_store: FakeSessionStorePort | None = None,
) -> EventStateUseCase:
    return EventStateUseCase(
        context=context,
        agent_port=agent_port or FakeAgentPort(),
        session_store_port=session_store or FakeSessionStorePort(),
        transcript_mapper=EventTranscriptMapper(),
    )


def _context() -> RunEventContext:
    return RunEventContext(
        run_id="",
        run_name="",
        mode=RunMode.FLOW,
        status=RunStatus.RUNNING,
    )


def _run_waiting_payload(prompt: str) -> RunWaitingPayload:
    return RunWaitingPayload(
        output=OutputPayload(
            text=prompt,
            value=WaitInputOutputValue(prompt=prompt),
            body_ref=None,
        )
    )


def _run_waiting_webhook_payload() -> RunWaitingPayload:
    return RunWaitingPayload(
        output=OutputPayload(
            text="Waiting webhook.",
            value=WaitWebhookOutputValue(webhook="auth", key="token"),
            body_ref=None,
        )
    )


def _event(
    event_type: LogEventType,
    *,
    sequence: int = 1,
    step_id: str | None = None,
    step_type: str | None = None,
    created_at: str = "2026-05-12T10:30:15Z",
    payload: LogEventPayload,
) -> LogEvent:
    return LogEvent(
        sequence=sequence,
        event_id=f"evt-{sequence}",
        run_id="run-1",
        event_type=event_type,
        step_id=step_id,
        step_type=step_type,
        agent_sequence=None,
        created_at=created_at,
        payload=payload,
    )


def test_waiting_event_resolves_interrupting_status() -> None:
    state = ConsoleScreenState()
    state.set_status(kind=ViewStatusKind.INTERRUPTING)
    context = _context()
    _use_case(context=context).execute(
        state=state,
        events=[_event(LogEventType.RUN_WAITING, step_type="wait_input",
                       payload=_run_waiting_payload("New task"))],
    )
    assert state.view_status.kind == ViewStatusKind.WAITING
    assert context.status == RunStatus.WAITING_INPUT


@pytest.mark.parametrize("mode", list(PromptMode))
def test_interrupted_event_only_resets_pending_interrupt_prompt(mode: PromptMode) -> None:
    state = ConsoleScreenState()
    state.prompt.mode = mode
    state.runs_table.visible = mode == PromptMode.RUNS_TABLE
    _use_case(context=_context()).execute(
        state=state,
        events=[_event(LogEventType.AGENT_INTERRUPTED, payload=ErrorPayload(error="interrupted"))],
    )
    expected = PromptMode.DEFAULT if mode == PromptMode.INTERRUPT_PENDING else mode
    assert state.prompt.mode == expected
    assert state.runs_table.visible == (mode == PromptMode.RUNS_TABLE)


@pytest.mark.parametrize("mode", [PromptMode.INTERRUPT_PENDING, PromptMode.RUNS_TABLE])
@pytest.mark.parametrize("shell_started", [False, True])
def test_completion_keeps_interrupting_until_next_work_step(
    mode: PromptMode, shell_started: bool,
) -> None:
    state = ConsoleScreenState()
    state.prompt.mode = mode
    state.runs_table.visible = mode == PromptMode.RUNS_TABLE
    state.set_status(kind=ViewStatusKind.INTERRUPTING)
    events = [
        _event(
            LogEventType.STEP_SUCCESS, sequence=1, step_type="agent",
            payload=StepSuccessPayload(output=OutputPayload(
                text="Done", value=AgentOutputValue(data={"stop_reason": "final", "final": "Done"}),
                body_ref=None,
            )),
        )
    ]
    if shell_started:
        events.append(_event(
            LogEventType.STEP_STARTED, sequence=2, step_type="shell",
            payload=StepStartedPayload(),
        ))
    context = _context()
    _use_case(context=context).execute(state=state, events=events)
    expected_status = ViewStatusKind.RUNNING if shell_started else ViewStatusKind.INTERRUPTING
    assert state.view_status.kind == expected_status
    assert context.status == RunStatus.RUNNING
    assert state.prompt.mode == (
        PromptMode.DEFAULT if shell_started and mode == PromptMode.INTERRUPT_PENDING else mode
    )
    assert state.runs_table.visible == (mode == PromptMode.RUNS_TABLE)


@pytest.mark.parametrize("event_type,step_type,payload", [
    (LogEventType.AGENT_INTERRUPTED, "agent", ErrorPayload(error="interrupted")),
    (LogEventType.STEP_STARTED, "agent", StepStartedPayload()),
    (LogEventType.STEP_STARTED, "wait_input", StepStartedPayload()),
])
def test_pending_interrupt_does_not_flash_running(
    event_type, step_type, payload,
) -> None:
    state = ConsoleScreenState()
    state.set_status(kind=ViewStatusKind.INTERRUPTING)
    state.prompt.mode = PromptMode.INTERRUPT_PENDING
    _use_case(context=_context()).execute(
        state=state, events=[_event(event_type, step_type=step_type, payload=payload)],
    )
    assert state.view_status.kind == ViewStatusKind.INTERRUPTING
    assert state.prompt.mode == PromptMode.INTERRUPT_PENDING
