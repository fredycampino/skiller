#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../../../.."
export PYTHONPATH="$PWD/packages/skiller/src"
exec "${SKILLER_RUNTIME_PYTHON:-./.venv/bin/python}" packages/skiller/tests/e2e-agent/oneshot/run.py
