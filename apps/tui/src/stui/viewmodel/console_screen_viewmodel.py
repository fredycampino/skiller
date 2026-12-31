from __future__ import annotations

import asyncio
import shlex
from collections.abc import Callable

from stui.port.agent_port import ToolApprovalDecision
from stui.port.event_models import LogEvent
from stui.port.event_port import LogEventsListener
from stui.usecase.get_run_action_use_case import GetRunActionResult
from stui.usecase.load_session_from_post_use_case import LoadSessionFromPostStatus
from stui.usecase.normalize_command_use_case import (
    Command,
    CommandKind,
)
from stui.usecase.run_event_context import RunEventContext, RunMode, RunStatus
from stui.viewmodel.console_screen_event import InspectRunContextEvent
from stui.viewmodel.console_screen_state import (
    ConsoleScreenState,
    DispatchErrorItem,
    PromptMode,
    ToolApprovalState,
    UserInputItem,
    ViewStatusKind,
)
from stui.viewmodel.console_screen_use_cases import ConsoleScreenUseCases


class ConsoleScreenViewModel(LogEventsListener):
    def __init__(
        self,
        *,
        session_key: str,
        initial_run_args: tuple[str, ...],
        run_event_context: RunEventContext,
        use_cases: ConsoleScreenUseCases,
    ) -> None:
        self._run_event_context = run_event_context
        self._use_cases = use_cases
        self._initial_run_args = initial_run_args
        self.state = ConsoleScreenState(session_key=session_key)
        self._on_state: Callable[[ConsoleScreenState], None] | None = None
        self._on_event: Callable[[InspectRunContextEvent], None] | None = None

    def bind_on_state(self, callback: Callable[[ConsoleScreenState], None]) -> None:
        self._on_state = callback
        self._emit_state()

    def bind_on_event(self, callback: Callable[[InspectRunContextEvent], None]) -> None:
        self._on_event = callback

    async def on_start(self) -> None:
        start_result = await self._use_cases.start_console.execute(self, state=self.state)
        self.state = start_result.state
        resumed = False
        started_initial_run = False
        startup_failed = self.state.view_status.kind == ViewStatusKind.ERROR
        if (
            not start_result.started_auth
            and not startup_failed
            and self._initial_run_args
        ):
            raw_args = shlex.join(self._initial_run_args)
            command = Command(
                kind=CommandKind.RUN,
                name="/run",
                raw_text=f"/run {raw_args}",
                params=self._initial_run_args,
                args_text=raw_args,
            )
            run_result = await self._use_cases.run_command.execute(
                self,
                state=self.state,
                command=command,
            )
            self.state = run_result.state
            started_initial_run = True
        elif not start_result.started_auth and not startup_failed:
            resume_result = self._use_cases.resume_console.execute(self, state=self.state)
            self.state = resume_result.state
            resumed = resume_result.resumed
        self._emit_state()
        if start_result.started_auth or started_initial_run or resumed:
            self._schedule_refresh_agent_context_stats()

        if started_initial_run or resumed:
            await self._load_active_model()

    async def _load_active_model(self) -> None:
        await self._use_cases.load_active_model.execute(
            state=self.state, run_id=self._run_event_context.run_id,
        )
        self._emit_state()

    def notify(self, events: list[LogEvent]) -> None:
        result = self._use_cases.event_state.execute(
            state=self.state,
            events=events,
        )
        self._use_cases.agent_status.execute(
            context=self._run_event_context,
            events=events,
        )
        metrics = self._use_cases.project_agent_metrics.execute(
            items=result.state.transcript.items,
        )
        agent_metrics_result = self._use_cases.refresh_agent_metrics.execute(
            state=result.state,
            metrics=metrics,
        )
        notify_action_result = self._use_cases.notify_action.execute(
            state=agent_metrics_result.state,
        )
        post_result = self._use_cases.load_session_from_post.execute(
            self,
            state=notify_action_result.state,
        )
        run_action_result = self._use_cases.get_run_action.execute(
            state=post_result.state,
        )
        self.state = post_result.state

        self._emit_state()
        if post_result.status == LoadSessionFromPostStatus.INTRO_REQUIRED:
            intro_result = self._use_cases.get_intro_post_command.execute()
            asyncio.create_task(self._execute_post_command(intro_result.command))
            return

        if run_action_result.command is not None:
            asyncio.create_task(
                self._execute_run_action(run_action_result.command, run_action_result)
            )

    async def decide_tool_approval(
        self, approval: ToolApprovalState, decision: ToolApprovalDecision
    ) -> None:
        await self._use_cases.decide_tool_approval.execute(
            state=self.state,
            approval=approval,
            decision=decision,
            on_state_changed=self._emit_state,
        )

    def open_notify_action_link(
        self,
        *,
        run_id: str,
        action_uid: str,
        url: str,
    ) -> None:
        result = self._use_cases.open_notify_action.execute(
            state=self.state,
            run_id=run_id,
            action_uid=action_uid,
            url=url,
        )
        self.state = result.state
        self._emit_state()

    def done_notify_action(
        self,
        *,
        run_id: str,
        action_uid: str,
    ) -> None:
        result = self._use_cases.done_notify_action.execute(
            state=self.state,
            run_id=run_id,
            action_uid=action_uid,
        )
        self.state = result.state
        self._emit_state()

    def _schedule_refresh_agent_context_stats(self) -> None:
        if self.state.agent_context_stats is None:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        loop.create_task(self._refresh_agent_context_stats())

    async def _refresh_agent_context_stats(self) -> None:
        result = await self._use_cases.refresh_agent_context_stats.execute(
            state=self.state,
        )
        self.state = result.state
        self._emit_state()

    async def _execute_post_command(self, command: Command) -> None:
        result = await self._use_cases.run_command.execute(
            self,
            state=self.state,
            command=command,
        )
        self.state = result.state
        self._emit_state()

    async def _execute_run_action(
        self,
        command: Command,
        run_action: GetRunActionResult,
    ) -> None:
        result = await self._use_cases.run_command.execute(
            self,
            state=self.state,
            command=command,
        )
        self.state = result.state

        if run_action.action_uid:
            result = self._use_cases.done_notify_action.execute(
                state=self.state,
                run_id=run_action.run_id,
                action_uid=run_action.action_uid,
            )
            self.state = result.state

        self._emit_state()

    async def submit(self, text: str) -> None:
        command = self._use_cases.normalize_command.execute(text=text)
        if command.kind == CommandKind.EMPTY:
            self._clear_prompt_state()
            self._emit_state()
            return

        if command.kind == CommandKind.RUNS:
            result = await self._use_cases.list_runs.execute(
                state=self.state,
                command=command,
                limit=20,
            )
            self.state = result.state
            self._emit_state()
            return

        if command.kind == CommandKind.MODELS:
            result = await self._use_cases.list_models.execute(
                state=self.state,
                command=command,
            )
            self.state = result.state
            self._emit_state()
            return

        if command.kind == CommandKind.AUTH and not command.params:
            result = await self._use_cases.list_auth_providers.execute(
                state=self.state,
                command=command,
            )
            self.state = result.state
            self._emit_state()
            return

        if command.kind == CommandKind.QUIT:
            self._clear_prompt_state()
            self._emit_state()
            return

        if command.kind == CommandKind.RUN:
            result = await self._use_cases.run_command.execute(
                self,
                state=self.state,
                command=command,
            )
            self.state = result.state
            self._emit_state()
            await self._load_active_model()
            return

        if command.kind == CommandKind.AUTH:
            auth_result = await self._use_cases.auth_command.execute(command=command)
            if auth_result.command is None:
                self.state.transcript.items.append(UserInputItem(text=command.raw_text))
                self.state.transcript.items.append(
                    DispatchErrorItem(message=f"error: {auth_result.error_message}")
                )
                self.state.set_status(
                    kind=ViewStatusKind.ERROR,
                    message=auth_result.error_message,
                )
                self._clear_prompt_state()
                self._emit_state()
                return

            result = await self._use_cases.run_command.execute(
                self,
                state=self.state,
                command=auth_result.command,
            )
            self.state = result.state
            self._emit_state()
            return

        if (
            command.kind in {CommandKind.FREE_TEXT, CommandKind.UNKNOWN}
            and self._run_event_context.status == RunStatus.WAITING_INPUT
            and self._run_event_context.run_id
        ):
            result = await self._use_cases.submit_waiting_input.execute(
                self,
                state=self.state,
                text=text,
            )
            self.state = result.state
            self._emit_state()
            return

        if (
            command.kind == CommandKind.FREE_TEXT
            and self._run_event_context.status == RunStatus.WAITING_WEBHOOK
        ):
            self._emit_state()
            return

        result = self._use_cases.unsupported_input.execute(
            state=self.state,
            text=command.raw_text,
        )
        self.state = result.state
        self._emit_state()

    def prompt_change(self, *, text: str, cursor_position: int) -> None:
        self.state.prompt.text = text
        self.state.prompt.cursor_position = cursor_position
        self._refresh_prompt_autocompletion()
        self._emit_state()

    def move_completion(self, delta: int) -> bool:
        completion = self._use_cases.move_completion.execute(
            completion=self.state.autocompletion,
            delta=delta,
        )
        if completion is None:
            return False

        self.state.set_autocompletion(completion)
        self.state.prompt.mode = self._resolve_prompt_mode()
        self._emit_state()
        return True

    async def prompt_enter(self) -> None:
        result = self._use_cases.prompt_enter.execute(state=self.state)
        self.state = result.state
        if result.should_submit:
            await self.submit(result.submit_text)
            return

        self._refresh_prompt_autocompletion()
        self._emit_state()

    def inspect_run_context(self) -> None:
        if self._on_event is None:
            return

        self._on_event(
            InspectRunContextEvent(
                run_id=self._run_event_context.run_id,
                run_name=self._run_event_context.run_name,
                mode=self._run_event_context.mode,
                status=self._run_event_context.status,
                max_page=self._run_event_context.max_page,
            )
        )

    def get_max_page(self) -> int:
        return self._run_event_context.max_page

    def show_runs_table(self) -> None:
        self.state.runs_table.visible = True
        self.state.prompt.mode = self._resolve_prompt_mode()
        self._emit_state()

    def select_runs_table_row(
        self,
        *,
        prompt_text: str,
        run_id: str,
        run_name: str,
    ) -> None:
        result = self._use_cases.select_runs_table_row.execute(
            self,
            state=self.state,
            prompt_text=prompt_text,
            run_id=run_id,
            run_name=run_name,
        )
        self.state = result.state
        self._emit_state()

    def hide_runs_table(self) -> None:
        self.state.runs_table.visible = False
        self.state.runs_table.command = ""
        self.state.prompt.mode = self._resolve_prompt_mode()
        self._emit_state()

    def hide_models_table(self) -> None:
        self.state.models_table.visible = False
        self.state.models_table.command = ""
        self.state.prompt.mode = self._resolve_prompt_mode()
        self._emit_state()

    def hide_auth_table(self) -> None:
        self.state.auth_table.visible = False
        self.state.auth_table.command = ""
        self.state.prompt.mode = self._resolve_prompt_mode()
        self._emit_state()

    async def select_auth_provider(self, *, provider: str) -> bool:
        command = Command(
            kind=CommandKind.AUTH,
            name="/auth",
            raw_text=f"/auth {provider}",
            params=(provider,),
            args_text=provider,
        )
        auth_result = await self._use_cases.auth_command.execute(command=command)
        if auth_result.command is None:
            return False

        self.state.set_auth_table()
        result = await self._use_cases.run_command.execute(
            self,
            state=self.state,
            command=auth_result.command,
        )
        self.state = result.state
        self._emit_state()
        return True

    async def select_model(self, *, provider: str, model: str) -> bool:
        result = await self._use_cases.select_model.execute(
            state=self.state,
            provider=provider,
            model=model,
        )
        self.state = result.state
        self._emit_state()
        return result.selected

    async def interrupt_running_agent_turn(self) -> bool:
        if self._run_event_context.status != RunStatus.RUNNING:
            return False
        if self._run_event_context.mode != RunMode.CHAT:
            return False
        if not self._run_event_context.run_id.strip():
            return False
        if self.state.view_status.kind == ViewStatusKind.INTERRUPTING:
            return False

        result = await self._use_cases.interrupt_agent_turn.execute(
            state=self.state,
            run_id=self._run_event_context.run_id,
            on_state_changed=self._emit_state,
        )
        self.state = result.state
        if not result.interrupted:
            self.state.prompt.mode = self._resolve_prompt_mode()
        self._emit_state()
        return result.interrupted

    async def toggle_agent_stats(self) -> None:
        result = await self._use_cases.toggle_agent_stats.execute(
            state=self.state,
        )
        self.state = result.state
        self._emit_state()

    def _refresh_prompt_autocompletion(self) -> None:
        autocompletion = self._use_cases.autocomplete.execute(
            text=self.state.prompt.text,
            cursor_position=self.state.prompt.cursor_position,
        )
        self.state.set_autocompletion(autocompletion)
        if autocompletion is not None and autocompletion.visible:
            self.state.runs_table.visible = False
            self.state.runs_table.command = ""
            self.state.models_table.visible = False
            self.state.models_table.command = ""
            self.state.auth_table.visible = False
            self.state.auth_table.command = ""
            self.state.set_agent_context_stats()
        self.state.prompt.mode = self._resolve_prompt_mode()

    def _resolve_prompt_mode(self) -> PromptMode:
        if self.state.auth_table.visible:
            return PromptMode.AUTH_TABLE
        if self.state.models_table.visible:
            return PromptMode.MODELS_TABLE
        if self.state.runs_table.visible:
            return PromptMode.RUNS_TABLE
        if self._should_keep_interrupt_pending():
            return PromptMode.INTERRUPT_PENDING
        if (
            self.state.autocompletion is not None
            and self.state.autocompletion.visible
            and bool(self.state.autocompletion.items)
        ):
            return PromptMode.AUTOCOMPLETION
        return PromptMode.DEFAULT

    def _should_keep_interrupt_pending(self) -> bool:
        return (
            self.state.view_status.kind == ViewStatusKind.INTERRUPTING
            and self._run_event_context.status == RunStatus.RUNNING
            and self._run_event_context.mode == RunMode.CHAT
        )

    def _emit_state(self) -> None:
        if self._on_state is not None:
            self._on_state(self._build_screen_state())

    def _build_screen_state(self) -> ConsoleScreenState:
        state = ConsoleScreenState(
            session_key=self.state.session_key,
            run_name=self.state.run_name,
        )
        state.set_transcript(
            mode=self.state.transcript.mode,
            items=self._use_cases.transcript.execute(state=self.state),
        )
        state.set_prompt(
            text=self.state.prompt.text,
            cursor_position=self.state.prompt.cursor_position,
            mode=self.state.prompt.mode,
        )
        state.set_status(
            kind=self.state.view_status.kind,
            message=self.state.view_status.message,
        )
        state.set_runs_table(
            visible=self.state.runs_table.visible,
            command=self.state.runs_table.command,
            rows=self.state.runs_table.rows,
        )
        state.set_models_table(
            visible=self.state.models_table.visible,
            command=self.state.models_table.command,
            rows=self.state.models_table.rows,
        )
        state.set_auth_table(
            visible=self.state.auth_table.visible,
            command=self.state.auth_table.command,
            rows=self.state.auth_table.rows,
        )
        state.set_agent_metrics(self.state.agent_metrics)
        state.set_agent_context_stats(self.state.agent_context_stats)
        state.set_autocompletion(self.state.autocompletion)
        state.tool_approval = self.state.tool_approval
        state.set_notify_action(self.state.notify_action)
        return state

    def _clear_prompt_state(self) -> None:
        self.state.set_autocompletion()
        self.state.prompt.text = ""
        self.state.prompt.cursor_position = 0
        self.state.prompt.mode = self._resolve_prompt_mode()
