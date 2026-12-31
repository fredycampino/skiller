import json
from pathlib import Path

import pytest

from skiller.domain.run.run_context_model import RunContext
from skiller.domain.run.run_model import RunStatus
from skiller.domain.run.steering_model import SteeringToolApprovalDecision, ToolApprovalDecision
from skiller.infrastructure.db.sqlite_agent_steering_store import SqliteAgentSteeringStore
from skiller.infrastructure.db.sqlite_run_store_port import SqliteRunStorePort
from skiller.infrastructure.db.sqlite_runtime_bootstrap import SqliteRuntimeBootstrap
from skiller.interfaces.cli.main import main

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("decision", ["approve", "deny"])
def test_cli_enqueues_decision_only_for_running_run(
    tmp_path, monkeypatch, capsys, decision
) -> None:
    db_path = str(tmp_path / "runtime.db")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("SKILLER_DB_PATH", db_path)
    SqliteRuntimeBootstrap(db_path).init_db()
    store = SqliteRunStorePort(db_path)
    run_id = store.create_run(
        Path("demo"),
        {"start": "agent", "steps": []},
        RunContext(inputs={}, step_executions={}),
        run_id="550e8400-e29b-41d4-a716-446655440105",
    )
    argv = ["tool", decision, run_id, "approval-1"]
    assert main(argv) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "NOT_RUNNING"
    steering = SqliteAgentSteeringStore(db_path)
    assert steering.pop(run_id, SteeringToolApprovalDecision) == []
    store.update_run(run_id, status=RunStatus.RUNNING)
    assert main(argv) == 0
    item = SteeringToolApprovalDecision("approval-1", ToolApprovalDecision(decision))
    assert json.loads(capsys.readouterr().out) == {
        "run_id": run_id,
        "status": "ENQUEUED",
        "enqueued": True,
        "item": item.to_dict(),
    }
    assert steering.pop(run_id, SteeringToolApprovalDecision) == [item]
    assert steering.pop(run_id, SteeringToolApprovalDecision) == []
