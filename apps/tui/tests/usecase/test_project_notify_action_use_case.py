from __future__ import annotations

import pytest

from stui.usecase.project_notify_action_use_case import ProjectNotifyActionUseCase
from stui.viewmodel.console_screen_state import (
    ActionItem,
    ActionOpenUrlItem,
    ConsoleScreenState,
    NotifyActionDoneItem,
    NotifyActionState,
    StepNotifyActionItem,
    StepNotifyOutputItem,
)

pytestmark = pytest.mark.unit


def test_project_notify_action_sets_pending_action() -> None:
    state = ConsoleScreenState()
    state.transcript.items.append(_action_item())

    result = ProjectNotifyActionUseCase().execute(state=state)

    assert result.state.notify_action == NotifyActionState(
        run_id="run-1",
        message="Open the authorization link.",
        action=ActionOpenUrlItem(
            uid="action-open-1",
            type="open_url",
            label="Open authorization",
            message="Open the authorization link.",
            url="https://example.com/oauth/start",
        ),
    )


def test_project_notify_action_clears_when_action_done_event_arrives() -> None:
    state = ConsoleScreenState()
    state.transcript.items.extend(
        [
            _action_item(),
            NotifyActionDoneItem(
                run_id="run-1",
                action_uid="action-open-1",
                type="open_url",
                status="done",
            ),
        ]
    )

    result = ProjectNotifyActionUseCase().execute(state=state)

    assert result.state.notify_action is None


def test_project_notify_action_ignores_done_before_latest_action() -> None:
    state = ConsoleScreenState()
    state.transcript.items.extend(
        [
            _action_item(sequence=1),
            NotifyActionDoneItem(
                sequence=2,
                run_id="run-1",
                action_uid="action-open-1",
                type="open_url",
                status="done",
            ),
            _action_item(sequence=3),
        ]
    )

    result = ProjectNotifyActionUseCase().execute(state=state)

    assert result.state.notify_action == NotifyActionState(
        run_id="run-1",
        message="Open the authorization link.",
        action=ActionOpenUrlItem(
            uid="action-open-1",
            type="open_url",
            label="Open authorization",
            message="Open the authorization link.",
            url="https://example.com/oauth/start",
        ),
    )


def test_project_notify_action_ignores_done_for_other_action_uid() -> None:
    state = ConsoleScreenState()
    state.transcript.items.extend(
        [
            _action_item(),
            NotifyActionDoneItem(
                run_id="run-1",
                action_uid="other-action",
                type="open_url",
                status="done",
            ),
        ]
    )

    result = ProjectNotifyActionUseCase().execute(state=state)

    assert result.state.notify_action == NotifyActionState(
        run_id="run-1",
        message="Open the authorization link.",
        action=ActionOpenUrlItem(
            uid="action-open-1",
            type="open_url",
            label="Open authorization",
            message="Open the authorization link.",
            url="https://example.com/oauth/start",
        ),
    )


def test_project_notify_action_keeps_pending_action_after_later_regular_notify() -> None:
    state = ConsoleScreenState()
    state.transcript.items.extend(
        [
            _action_item(),
            StepNotifyOutputItem(
                run_id="run-1",
                step_type="notify",
                message="Regular notify",
            ),
        ]
    )

    result = ProjectNotifyActionUseCase().execute(state=state)

    assert result.state.notify_action == NotifyActionState(
        run_id="run-1",
        message="Open the authorization link.",
        action=ActionOpenUrlItem(
            uid="action-open-1",
            type="open_url",
            label="Open authorization",
            message="Open the authorization link.",
            url="https://example.com/oauth/start",
        ),
    )


def test_project_notify_action_uses_empty_message_when_action_has_no_message() -> None:
    state = ConsoleScreenState()
    state.transcript.items.append(_action_item_without_action_message())

    result = ProjectNotifyActionUseCase().execute(state=state)

    assert result.state.notify_action == NotifyActionState(
        run_id="run-1",
        message="",
        action=ActionOpenUrlItem(
            uid="action-open-1",
            type="open_url",
            label="Open authorization",
            url="https://example.com/oauth/start",
        ),
    )


def test_project_notify_action_ignores_non_open_url_action() -> None:
    state = ConsoleScreenState()
    state.transcript.items.append(
        StepNotifyActionItem(
            run_id="run-1",
            step_id="run_flow",
            step_type="notify",
            message="Run follow-up",
            action=ActionItem(uid="action-run-1", type="run", label="Run flow"),
        )
    )

    result = ProjectNotifyActionUseCase().execute(state=state)

    assert result.state.notify_action is None


def _action_item(*, sequence: int | None = None) -> StepNotifyActionItem:
    return StepNotifyActionItem(
        sequence=sequence,
        run_id="run-1",
        step_id="auth_link",
        step_type="notify",
        message="Authorize the app",
        action=ActionOpenUrlItem(
            uid="action-open-1",
            type="open_url",
            label="Open authorization",
            message="Open the authorization link.",
            url="https://example.com/oauth/start",
        ),
    )


def _action_item_without_action_message() -> StepNotifyActionItem:
    return StepNotifyActionItem(
        run_id="run-1",
        step_id="auth_link",
        step_type="notify",
        message="Authorize the app",
        action=ActionOpenUrlItem(
            uid="action-open-1",
            type="open_url",
            label="Open authorization",
            url="https://example.com/oauth/start",
        ),
    )


def test_show_url_highlights_code_until_run_finishes() -> None:
    from dataclasses import replace

    from stui.viewmodel.console_screen_state import RunFinishedItem

    state = ConsoleScreenState()
    item = _action_item()
    action = replace(item.action, type="show_url", message="Use the code:\n\n`ABCD-1234`\n")
    state.transcript.items.append(replace(item, action=action))
    project = ProjectNotifyActionUseCase()
    project.execute(state=state)
    assert state.notify_action is not None
    assert state.notify_action.message == "Use the code:"
    assert state.notify_action.highlight == "ABCD-1234"
    state.transcript.items.append(RunFinishedItem(run_id=item.run_id, status="SUCCESS"))
    project.execute(state=state)
    assert state.notify_action is None
