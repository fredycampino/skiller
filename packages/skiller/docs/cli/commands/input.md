# `skiller input`

## Receive text

`skiller input receive <run_id> --text "..."`

Accepts input and dispatches a worker without waiting. `--wait` is not supported.

```json
{
  "accepted": true,
  "run_id": "run-uuid",
  "worker_pid": 12345,
  "worker_id": "worker-uuid",
  "sequence_after": 5152
}
```

The cursor is read before input delivery. `worker_id` identifies the dispatch;
this command does not register worker lifecycle management or implement stopping.

Failures return exit code 1 and a structured `error` with `code` and `message`.
Codes are `INPUT_REJECTED`, `WORKER_START_FAILED`, `RUNTIME_QUERY_ERROR`,
and `RUNTIME_INITIALIZATION_ERROR`.
`accepted` means input was saved: it remains true if worker dispatch fails.
Worker fields are omitted on failure. `sequence_after` is omitted when no run
snapshot was available. Success returns exit code 0; invalid arguments return 2.

```json
{
  "accepted": false,
  "run_id": "run-uuid",
  "sequence_after": 5152,
  "error": {
    "code": "INPUT_REJECTED",
    "message": "Run 'run-uuid' is not waiting"
  }
}
```

## Wait independently

`skiller input wait <run_id> --after <sequence> [--timeout <seconds>]`

Observes the run without sending input or launching a worker. `--after` is a
required non-negative exclusive cursor and must not exceed the current persisted
sequence. For `WAITING`, a `RUN_RESUME` event must follow that cursor and `RUN_WAITING`
must follow the resume. Terminal states return immediately without requiring
events, including when cleanup removed the resume event.

`--timeout` is optional, finite and positive, in seconds. Without it, observation
has no time limit. A timeout ends observation only; it does not stop the worker.

Successful observation returns exit code 0, including when the observed run
finished with `FAILED` or `CANCELLED`:

```json
{
  "run_id": "run-uuid",
  "status": "WAITING",
  "wait_type": "input",
  "prompt": "Write another task",
  "sequence_after": 5152,
  "sequence_until": 5180
}
```

Terminal results omit waiting metadata. Errors return exit code 1:

```json
{
  "run_id": "run-uuid",
  "sequence_after": 5152,
  "sequence_until": 5170,
  "error": {
    "code": "WAIT_TIMEOUT",
    "message": "Timed out waiting for run 'run-uuid' after 30 seconds"
  }
}
```

Other error codes are `RUN_NOT_FOUND`, `INVALID_CURSOR`, and
`RUNTIME_QUERY_ERROR`, and `RUNTIME_INITIALIZATION_ERROR`. `sequence_until` is omitted if no snapshot was read.
Invalid command arguments return exit code 2.
