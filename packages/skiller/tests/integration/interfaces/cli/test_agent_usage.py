import json
from pathlib import Path

import pytest

from skiller.domain.event.event_model import (
    RuntimeEventDraft,
    RuntimeEventType,
    runtime_event_payload_from_dict,
)
from skiller.domain.run.run_context_model import RunContext
from skiller.infrastructure.db.datasource.sqlite_run_agent_datasource import (
    SqliteRunAgentDatasource,
)
from skiller.infrastructure.db.sqlite_run_agent_store import SqliteRunAgentStore
from skiller.infrastructure.db.sqlite_run_store_port import SqliteRunStorePort
from skiller.infrastructure.db.sqlite_runtime_bootstrap import SqliteRuntimeBootstrap
from skiller.infrastructure.db.sqlite_runtime_event_store import SqliteRuntimeEventStore
from skiller.interfaces.cli.main import main


def test_agent_usage_cli_reads_first_agent_usage_from_sqlite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database = str(tmp_path / "runtime.db")
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SKILLER_DB_PATH", database)
    monkeypatch.setenv("SKILLER_RUNTIME_CONFIG_FILE", str(config))
    SqliteRuntimeBootstrap(database).init_db()
    SqliteRunStorePort(database).create_run(
        tmp_path / "flow.yaml", {}, RunContext(), run_id="run-usage"
    )
    agents = SqliteRunAgentStore(SqliteRunAgentDatasource(database))
    agents.attach_agent(run_id="run-usage", agent_id="first", context_id="context-first")
    agents.attach_agent(run_id="run-usage", agent_id="second", context_id="context-second")
    events = SqliteRuntimeEventStore(database)
    for agent, kind in [
        ("first", RuntimeEventType.AGENT_ASSISTANT_MESSAGE),
        ("second", RuntimeEventType.AGENT_ASSISTANT_MESSAGE),
        ("first", RuntimeEventType.AGENT_FINAL_ASSISTANT_MESSAGE),
        ("first", RuntimeEventType.AGENT_FINAL_ASSISTANT_MESSAGE),
    ]:
        body = runtime_event_payload_from_dict(
            event_type=kind,
            value={"text": "reply", "usage": {"prompt_tokens": 10, "output_tokens": 2}},
        )
        events.append_event(
            RuntimeEventDraft(
                run_id="run-usage", type=kind, payload=body, step_id=agent, step_type="agent"
            )
        )

    assert main(["agent", "usage", "run-usage", "--after", "1", "--until", "3"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["agent_id"] == "first"
    assert result["ok"] is True
    assert [item["sequence"] for item in result["usages"]] == [3]
    assert result["usages"][0]["usage"]["prompt_tokens"] == 10

    assert main(["agent", "usage", "run-usage", "--after", "4", "--until", "3"]) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "INVALID_INPUT"

    assert main(["agent", "usage", "missing"]) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "RUN_NOT_FOUND"
