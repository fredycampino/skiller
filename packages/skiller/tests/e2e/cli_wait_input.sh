#!/usr/bin/env bash
set -euo pipefail

input_text="${1:-hola-input}"
tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT

cd "$(dirname "$0")/../../../.."

export SKILLER_DB_PATH="${tmpdir}/runtime.db"
runtime_python="${SKILLER_RUNTIME_PYTHON:-./.venv/bin/python}"

if [[ ! -x "${runtime_python}" ]]; then
  printf 'Missing runtime python: %s\n' "${runtime_python}" >&2
  exit 1
fi

run_output="$(
  PYTHONPATH=packages/skiller/src "${runtime_python}" -m skiller run \
    --file packages/skiller/tests/e2e/skills/wait_input_cli_e2e.yaml
)"

run_id="$(printf '%s\n' "${run_output}" | python3 -c 'import json,sys; print(json.load(sys.stdin)["run_id"])')"

start_status="$(
  PYTHONPATH=packages/skiller/src "${runtime_python}" -m skiller status "${run_id}"
)"

receive_output="$(
  PYTHONPATH=packages/skiller/src "${runtime_python}" -m skiller input receive \
    "${run_id}" \
    --text "${input_text}" \
    --wait
)"

end_status="$(
  PYTHONPATH=packages/skiller/src "${runtime_python}" -m skiller status "${run_id}"
)"

START_STATUS="${start_status}" END_STATUS="${end_status}" RECEIVE_OUTPUT="${receive_output}" python3 - <<'PY'
import json
import os

payload = json.loads(os.environ["RECEIVE_OUTPUT"])
assert payload["accepted"] is True, payload
assert payload["wait_results"] == [
    {
        "run_id": payload["run_id"],
        "status": "WAITING",
        "wait_type": "input",
        "prompt": "Write another summary",
        "sequence_after": json.loads(os.environ["START_STATUS"])["last_event_sequence"],
        "sequence_until": json.loads(os.environ["END_STATUS"])["last_event_sequence"],
    }
], payload
assert payload["wait_results"][0]["sequence_after"] < payload["wait_results"][0]["sequence_until"]
PY

PYTHONPATH=packages/skiller/src "${runtime_python}" -m skiller status "${run_id}" \
| python3 -c 'import json,sys; payload=json.load(sys.stdin); print(json.dumps({"run_id": payload["run_id"], "status": payload["status"]}, indent=2))'
