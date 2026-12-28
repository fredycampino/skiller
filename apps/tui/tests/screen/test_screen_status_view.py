from __future__ import annotations

from unittest.mock import Mock

import pytest
from rich.text import Text

from stui.screen.screen_status_view import ScreenStatusView
from stui.viewmodel.console_screen_state import (
    ViewStatusKind,
    ViewStatusState,
)

pytestmark = pytest.mark.unit


def test_screen_status_view_does_not_update_unchanged_state() -> None:
    view = ScreenStatusView()
    view.update = Mock()
    state = ViewStatusState(kind=ViewStatusKind.WAITING, message="Write a message")

    view.set_state(state)
    view.set_state(state)

    view.update.assert_called_once()


def test_screen_status_view_renders_waiting_with_prompt_in_brackets() -> None:
    view = ScreenStatusView()
    view._state = ViewStatusState(kind=ViewStatusKind.WAITING)
    view._state.message = "Write a message. Type exit, quit, or bye to stop."
    renderable = view.render()

    assert isinstance(renderable, Text)
    assert renderable.plain == "... [Write a message. Type exit, quit, or bye to stop.]"


def test_screen_status_view_renders_waiting_without_prompt() -> None:
    view = ScreenStatusView()
    view._state = ViewStatusState(kind=ViewStatusKind.WAITING)
    view._state.message = ""
    renderable = view.render()

    assert isinstance(renderable, Text)
    assert renderable.plain == "..."


def test_screen_status_view_renders_interrupting() -> None:
    view = ScreenStatusView(state=ViewStatusState(kind=ViewStatusKind.INTERRUPTING))
    rendered = view.render()
    assert isinstance(rendered, Text)
    assert "Interrupting…" in rendered.plain
    assert rendered.style == view._theme.color_text_warning


def test_interrupting_animation_cycles_through_all_dot_frames() -> None:
    view = ScreenStatusView(state=ViewStatusState(kind=ViewStatusKind.INTERRUPTING))
    view.update = Mock()
    frames = []
    for _ in range(11):
        rendered = view.render()
        frames.append(rendered.plain.split()[0])
        view._tick()
    assert frames == ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏", "⠋"]
