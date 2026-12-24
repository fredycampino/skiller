import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from skiller.domain.run.runtime_query_error import RuntimeQueryError
from skiller.interfaces.runtime_controller import RuntimeController

RUN_WAIT_POLL_INTERVAL_SECONDS = 0.5


@dataclass(frozen=True)
class RunWaitResult:
    run: dict[str, Any]
    events: tuple[dict[str, Any], ...]


class RunWaitError(RuntimeError):
    def __init__(self, code: str, message: str, sequence_until: int | None) -> None:
        super().__init__(message)
        self.code = code
        self.sequence_until = sequence_until


class RunWaitObserver:
    def wait(
        self,
        controller: RuntimeController,
        run_id: str,
        *,
        initial_status: str = "",
        after: int | None,
        timeout: float | None,
        on_event: Callable[[dict[str, Any]], None] | None,
        on_status: Callable[[str], None] | None,
    ) -> RunWaitResult:
        started = time.monotonic()
        sequence_until: int | None = None
        cursor = after
        checked_sequence: int | None = None
        seen_event_ids: set[str] = set()
        collected: list[dict[str, Any]] = []
        resumed_sequence: int | None = None
        pause_sequence: int | None = None
        last_status = initial_status
        if initial_status and on_status is not None:
            on_status(initial_status)
        while True:
            try:
                run = controller.status(run_id)
            except RuntimeQueryError as exc:
                raise RunWaitError("RUNTIME_QUERY_ERROR", str(exc), sequence_until) from exc
            if run is None:
                raise RunWaitError("RUN_NOT_FOUND", f"Run '{run_id}' not found", sequence_until)
            sequence_until = run.get("last_event_sequence")
            if after is not None and sequence_until is not None and after > sequence_until:
                raise RunWaitError(
                    "INVALID_CURSOR", "--after exceeds the last persisted sequence", sequence_until,
                )
            status = str(run["status"]).upper()
            terminal = status in {"SUCCEEDED", "FAILED", "CANCELLED"}
            if terminal and on_event is None:
                return RunWaitResult(run=run, events=())
            completed = status == "WAITING" or terminal
            sequence_changed = sequence_until is not None and sequence_until != checked_sequence
            sequence_changed = sequence_changed and (after is None or sequence_until > after)
            # Progress consumers need incremental events; silent waits only confirm pauses.
            read_events = (
                sequence_changed and (on_event is not None or completed)
            ) or (terminal and on_event is not None)
            if after is None and sequence_until is None and on_event is not None:
                read_events = True
            if read_events:
                try:
                    events = controller.logs(run_id, after_sequence=cursor)
                except RuntimeQueryError as exc:
                    raise RunWaitError("RUNTIME_QUERY_ERROR", str(exc), sequence_until) from exc
                for event in events:
                    sequence = event.get("sequence")
                    if sequence_until is not None and sequence is not None:
                        if sequence > sequence_until and not terminal:
                            # Re-read status before accepting events newer than its snapshot.
                            continue
                        if cursor is not None and sequence <= cursor:
                            continue
                    if event["type"] == "RUN_RESUME":
                        resumed_sequence = sequence
                    if event["type"] == "RUN_WAITING":
                        pause_sequence = sequence
                    event_id = str(event.get("id", ""))
                    if event_id and event_id in seen_event_ids:
                        continue
                    if event_id:
                        seen_event_ids.add(event_id)
                    if on_event is not None:
                        collected.append(dict(event))
                        on_event(event)
                checked_sequence = sequence_until
                if sequence_until is not None:
                    cursor = sequence_until

            current = terminal or status != "WAITING"
            if status == "WAITING":
                current = pause_sequence is not None
                if after is not None:
                    current = (
                        current and resumed_sequence is not None
                        and pause_sequence > resumed_sequence
                    )
            if current and status != last_status:
                if on_status is not None:
                    on_status(status)
                last_status = status
            if current and status in {"WAITING", "SUCCEEDED", "FAILED", "CANCELLED"}:
                return RunWaitResult(run=run, events=tuple(collected))

            if timeout is not None:
                remaining = timeout - (time.monotonic() - started)
                if remaining <= 0:
                    raise RunWaitError(
                        "WAIT_TIMEOUT",
                        f"Timed out waiting for run '{run_id}' after {timeout:g} seconds",
                        sequence_until,
                    )
                time.sleep(min(RUN_WAIT_POLL_INTERVAL_SECONDS, remaining))
                continue
            time.sleep(RUN_WAIT_POLL_INTERVAL_SECONDS)
