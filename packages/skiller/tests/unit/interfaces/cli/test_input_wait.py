from types import SimpleNamespace

import pytest

from skiller.interfaces.cli import run_wait_observer
from skiller.interfaces.cli.parser_builder import CliParserBuilder
from skiller.interfaces.cli.run_wait_observer import RunWaitError, RunWaitObserver


@pytest.mark.parametrize("status", ["WAITING", "SUCCEEDED", "FAILED", "CANCELLED"])
def test_wait_returns_new_pause_or_terminal_event(status: str) -> None:
    run = {"status": status, "last_event_sequence": 8}
    event_type = "RUN_WAITING" if status == "WAITING" else "RUN_FINISHED"
    controller = SimpleNamespace(
        status=lambda _: run,
        logs=lambda *args, **kwargs: [
            {"type": "RUN_RESUME", "sequence": 6},
            {"type": event_type, "sequence": 8},
        ],
    )
    result = RunWaitObserver().wait(
        controller, "run-1", after=5, timeout=None, on_event=None, on_status=None,
    )
    assert result.run == run



def test_wait_ignores_old_pause_until_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    ticks = iter([0.0, 30.0])
    monkeypatch.setattr(run_wait_observer.time, "monotonic", lambda: next(ticks))
    controller = SimpleNamespace(
        status=lambda _: {"status": "WAITING", "last_event_sequence": 5},
        logs=lambda *args, **kwargs: [],
    )
    with pytest.raises(RunWaitError) as exc:
        RunWaitObserver().wait(
            controller, "run-1", after=5, timeout=30, on_event=None, on_status=None,
        )
    assert exc.value.code == "WAIT_TIMEOUT"
    assert exc.value.sequence_until == 5


def test_wait_reports_unknown_run() -> None:
    controller = SimpleNamespace(status=lambda _: None)
    with pytest.raises(RunWaitError) as exc:
        RunWaitObserver().wait(
            controller, "missing", after=0, timeout=None, on_event=None, on_status=None,
        )
    assert exc.value.code == "RUN_NOT_FOUND"
    assert exc.value.sequence_until is None


@pytest.mark.parametrize(
    "options", [[], ["--after", "-1"], ["--after", "0", "--timeout", "0"],
                ["--after", "0", "--timeout", "nan"]],
)
def test_wait_parser_rejects_invalid_arguments(options: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        CliParserBuilder().build().parse_args(["input", "wait", "run-1", *options])
    assert exc.value.code == 2


def test_wait_parser_accepts_optional_timeout() -> None:
    parsed = CliParserBuilder().build().parse_args(["input", "wait", "run-1", "--after", "5"])
    assert parsed.after == 5
    assert parsed.timeout is None


def test_silent_wait_only_confirms_new_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    snapshots = iter([
        {"status": "RUNNING", "last_event_sequence": None},
        {"status": "RUNNING", "last_event_sequence": 6},
        {"status": "WAITING", "last_event_sequence": 7},
        {"status": "WAITING", "last_event_sequence": 7},
        {"status": "WAITING", "last_event_sequence": 8},
    ])
    calls: list[int] = []

    def logs(run_id: str, *, after_sequence: int) -> list[dict]:
        calls.append(after_sequence)
        if len(calls) == 1:
            return [{"sequence": 6, "type": "RUN_RESUME"},
                    {"sequence": 7, "type": "INPUT_RECEIVED"}]
        return [{"sequence": 8, "type": "RUN_WAITING"}]

    monkeypatch.setattr(run_wait_observer.time, "sleep", lambda _: None)
    controller = SimpleNamespace(status=lambda _: next(snapshots), logs=logs)
    result = RunWaitObserver().wait(
        controller, "run-1", after=5, timeout=None, on_event=None, on_status=None,
    )
    assert calls == [5, 7]
    assert result.events == ()
    assert result.run["last_event_sequence"] == 8


def test_progress_reads_incrementally_and_prints_initial_status_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshots = iter([
        {"status": "CREATED", "last_event_sequence": 1},
        {"status": "RUNNING", "last_event_sequence": 1},
        {"status": "SUCCEEDED", "last_event_sequence": 2},
    ])
    cursors: list[int | None] = []
    statuses: list[str] = []
    events: list[dict] = []

    def logs(run_id: str, *, after_sequence: int | None) -> list[dict]:
        cursors.append(after_sequence)
        sequence = 1 if after_sequence is None else 2
        return [{"sequence": sequence, "type": "RUN_FINISHED", "id": str(sequence)}]

    monkeypatch.setattr(run_wait_observer.time, "sleep", lambda _: None)
    controller = SimpleNamespace(status=lambda _: next(snapshots), logs=logs)
    result = RunWaitObserver().wait(
        controller, "run-1", after=None, timeout=None, initial_status="CREATED",
        on_event=events.append, on_status=statuses.append,
    )
    assert cursors == [None, 1]
    assert statuses == ["CREATED", "RUNNING", "SUCCEEDED"]
    assert len(result.events) == 2


def test_wait_requires_pause_after_resume(monkeypatch: pytest.MonkeyPatch) -> None:
    snapshots = iter([
        {"status": "WAITING", "last_event_sequence": 4},
        {"status": "WAITING", "last_event_sequence": 6},
    ])
    cursors: list[int] = []

    def logs(run_id: str, *, after_sequence: int) -> list[dict]:
        cursors.append(after_sequence)
        if after_sequence == 2:
            return [{"type": "RUN_WAITING", "sequence": 3},
                    {"type": "INPUT_RECEIVED", "sequence": 4}]
        return [{"type": "RUN_RESUME", "sequence": 5},
                {"type": "RUN_WAITING", "sequence": 6}]

    monkeypatch.setattr(run_wait_observer.time, "sleep", lambda _: None)
    result = RunWaitObserver().wait(
        SimpleNamespace(status=lambda _: next(snapshots), logs=logs),
        "run-1", after=2, timeout=None, on_event=None, on_status=None,
    )
    assert cursors == [2, 4]
    assert result.run["last_event_sequence"] == 6


def test_run_collects_available_terminal_error_without_waiting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshots = iter([
        {"status": "FAILED", "last_event_sequence": 2},
        {"status": "FAILED", "last_event_sequence": 3},
    ])
    terminal = {"type": "RUN_FINISHED", "sequence": 3, "payload": {"error": "real error"}}
    monkeypatch.setattr(run_wait_observer.time, "sleep", lambda _: None)
    result = RunWaitObserver().wait(
        SimpleNamespace(status=lambda _: next(snapshots), logs=lambda *a, **k: [terminal]),
        "run-1", after=None, timeout=None, on_event=lambda event: None, on_status=None,
    )
    assert result.events == (terminal,)
    assert result.run["last_event_sequence"] == 2


@pytest.mark.parametrize("status", ["SUCCEEDED", "FAILED", "CANCELLED"])
def test_terminal_wait_returns_without_logs_or_resume(status: str) -> None:
    def unexpected_logs(*args: object, **kwargs: object) -> None:
        pytest.fail("Terminal input wait must not query logs")

    run = {"status": status, "last_event_sequence": 8}
    result = RunWaitObserver().wait(
        SimpleNamespace(status=lambda _: run, logs=unexpected_logs),
        "run-1", after=5, timeout=None, on_event=None, on_status=None,
    )
    assert result.run == run
    assert result.events == ()


def test_run_reads_terminal_events_even_when_snapshot_sequence_is_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshots = iter([
        {"status": "CREATED", "last_event_sequence": 2},
        {"status": "FAILED", "last_event_sequence": 2},
    ])
    cursors: list[int | None] = []
    terminal = {
        "id": "finished", "type": "RUN_FINISHED", "sequence": 3,
        "payload": {"error": "preparation failed: detail"},
    }

    def logs(run_id: str, *, after_sequence: int | None) -> list[dict]:
        cursors.append(after_sequence)
        return [] if after_sequence is None else [terminal]

    monkeypatch.setattr(run_wait_observer.time, "sleep", lambda _: None)
    result = RunWaitObserver().wait(
        SimpleNamespace(status=lambda _: next(snapshots), logs=logs),
        "run-1", after=None, timeout=None, on_event=lambda event: None, on_status=None,
    )
    assert cursors == [None, 2]
    assert result.events == (terminal,)
    assert result.events[0]["payload"]["error"] == "preparation failed: detail"
