from __future__ import annotations

from dataclasses import dataclass

from stui.usecase.agent_status_use_case import AgentStatusUseCase
from stui.usecase.auth_command_use_case import AuthCommandUseCase
from stui.usecase.autocomplete_use_case import AutocompleteUseCase
from stui.usecase.done_notify_action_use_case import DoneNotifyActionUseCase
from stui.usecase.event_state_use_case import EventStateUseCase
from stui.usecase.get_intro_post_command_use_case import GetIntroPostCommandUseCase
from stui.usecase.get_run_action_use_case import GetRunActionUseCase
from stui.usecase.interrupt_agent_turn_use_case import (
    InterruptAgentTurnUseCase,
)
from stui.usecase.list_auth_providers_use_case import ListAuthProvidersUseCase
from stui.usecase.list_models_use_case import ListModelsUseCase
from stui.usecase.list_runs_use_case import ListRunsUseCase
from stui.usecase.load_active_model_use_case import LoadActiveModelUseCase
from stui.usecase.load_session_from_post_use_case import LoadSessionFromPostUseCase
from stui.usecase.move_completion_use_case import (
    MoveCompletionUseCase,
)
from stui.usecase.normalize_command_use_case import NormalizeCommandUseCase
from stui.usecase.open_notify_action_use_case import OpenNotifyActionUseCase
from stui.usecase.project_agent_metrics_use_case import ProjectAgentMetricsUseCase
from stui.usecase.project_notify_action_use_case import (
    ProjectNotifyActionUseCase,
)
from stui.usecase.project_transcript_use_case import (
    ProjectTranscriptUseCase,
)
from stui.usecase.prompt_enter_use_case import PromptEnterUseCase
from stui.usecase.refresh_agent_context_stats_use_case import (
    RefreshAgentContextStatsUseCase,
)
from stui.usecase.refresh_agent_metrics_use_case import RefreshAgentMetricsUseCase
from stui.usecase.resume_console_use_case import ResumeConsoleUseCase
from stui.usecase.run_command_use_case import RunCommandUseCase
from stui.usecase.select_model_use_case import SelectModelUseCase
from stui.usecase.select_runs_table_row_use_case import (
    SelectRunsTableRowUseCase,
)
from stui.usecase.start_console_use_case import StartConsoleUseCase
from stui.usecase.submit_waiting_input_use_case import (
    SubmitWaitingInputUseCase,
)
from stui.usecase.toggle_agent_stats_use_case import (
    ToggleAgentStatsUseCase,
)
from stui.usecase.tool_approval_use_case import DecideToolApprovalUseCase
from stui.usecase.unsupported_input_use_case import UnsupportedInputUseCase


@dataclass(frozen=True)
class ConsoleScreenUseCases:
    agent_status: AgentStatusUseCase
    auth_command: AuthCommandUseCase
    autocomplete: AutocompleteUseCase
    decide_tool_approval: DecideToolApprovalUseCase
    interrupt_agent_turn: InterruptAgentTurnUseCase
    move_completion: MoveCompletionUseCase
    list_models: ListModelsUseCase
    list_auth_providers: ListAuthProvidersUseCase
    list_runs: ListRunsUseCase
    normalize_command: NormalizeCommandUseCase
    event_state: EventStateUseCase
    done_notify_action: DoneNotifyActionUseCase
    open_notify_action: OpenNotifyActionUseCase
    prompt_enter: PromptEnterUseCase
    project_agent_metrics: ProjectAgentMetricsUseCase
    load_active_model: LoadActiveModelUseCase
    refresh_agent_metrics: RefreshAgentMetricsUseCase
    refresh_agent_context_stats: RefreshAgentContextStatsUseCase
    notify_action: ProjectNotifyActionUseCase
    transcript: ProjectTranscriptUseCase
    run_command: RunCommandUseCase
    select_model: SelectModelUseCase
    load_session_from_post: LoadSessionFromPostUseCase
    get_intro_post_command: GetIntroPostCommandUseCase
    get_run_action: GetRunActionUseCase
    start_console: StartConsoleUseCase
    resume_console: ResumeConsoleUseCase
    submit_waiting_input: SubmitWaitingInputUseCase
    toggle_agent_stats: ToggleAgentStatsUseCase
    unsupported_input: UnsupportedInputUseCase
    select_runs_table_row: SelectRunsTableRowUseCase
