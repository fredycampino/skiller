import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from skiller.domain.run.runtime_bootstrap_port import RuntimeBootstrapError
from skiller.infrastructure.db.sqlite_runtime_bootstrap import (
    SQLITE_RUNTIME_DB_VERSION,
    SqliteRuntimeBootstrap,
)

pytestmark = pytest.mark.unit


def test_sqlite_runtime_bootstrap_translates_backend_error(tmp_path) -> None:
    database_path = tmp_path / "database-directory"
    database_path.mkdir()

    with pytest.raises(
        RuntimeBootstrapError,
        match="Runtime storage initialization failed",
    ) as exc_info:
        SqliteRuntimeBootstrap(str(database_path)).init_db()

    assert isinstance(exc_info.value.__cause__, sqlite3.Error)


def test_sqlite_runtime_bootstrap_creates_schema_and_sets_db_version(tmp_path) -> None:
    db_path = tmp_path / "runtime.db"

    SqliteRuntimeBootstrap(str(db_path)).init_db()

    assert _db_version(db_path) == SQLITE_RUNTIME_DB_VERSION
    assert _table_exists(db_path, "runs") is True
    assert _table_exists(db_path, "agent_context_entries") is True
    assert _table_exists(db_path, "agent_context_state") is True
    assert _table_exists(db_path, "webhook_registrations") is True
    assert "delta_compact_tokens" in _table_columns(db_path, "agent_context_entries")
    assert _index_exists(
        db_path,
        "idx_agent_context_usage_markers_context_sequence",
    )
    assert _table_columns(db_path, "webhook_registrations") >= {
        "webhook",
        "secret",
        "method",
        "auth",
        "payload_source",
        "token_header",
        "enabled",
        "created_at",
    }


def test_sqlite_runtime_bootstrap_resets_version_mismatch(tmp_path) -> None:
    db_path = tmp_path / "runtime.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE runs (id TEXT PRIMARY KEY)")
        conn.execute("INSERT INTO runs (id) VALUES ('run-1')")
        conn.execute("PRAGMA user_version = 1")

    SqliteRuntimeBootstrap(str(db_path)).init_db()

    assert _db_version(db_path) == SQLITE_RUNTIME_DB_VERSION
    assert _count_rows(db_path, "runs") == 0


def test_sqlite_runtime_bootstrap_resets_previous_beta_database(tmp_path) -> None:
    db_path = tmp_path / "runtime.db"
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE runs (
              id TEXT PRIMARY KEY,
              source TEXT NOT NULL,
              ref TEXT NOT NULL
            );
            INSERT INTO runs (id, source, ref)
            VALUES ('run-1', 'internal', 'demo');
            PRAGMA user_version = 11;
            """
        )

    SqliteRuntimeBootstrap(str(db_path)).init_db()

    columns = _table_columns(db_path, "runs")
    assert _db_version(db_path) == SQLITE_RUNTIME_DB_VERSION
    assert "flow_path" in columns
    assert "source" not in columns
    assert "ref" not in columns
    assert _count_rows(db_path, "runs") == 0


def test_sqlite_runtime_bootstrap_resets_previous_agent_context_schema(tmp_path) -> None:
    db_path = tmp_path / "runtime.db"
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE agent_context_entries (
              id TEXT PRIMARY KEY,
              run_id TEXT NOT NULL,
              context_id TEXT NOT NULL,
              sequence INTEGER NOT NULL,
              entry_type TEXT NOT NULL,
              message_type TEXT NULL,
              legacy_marker INTEGER NULL,
              delta_tokens INTEGER NULL,
              payload_json TEXT NOT NULL,
              usage_json TEXT NULL,
              source_step_id TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO agent_context_entries (
              id,
              run_id,
              context_id,
              sequence,
              entry_type,
              payload_json,
              source_step_id
            ) VALUES (
              'entry-1',
              'run-1',
              'ctx-1',
              1,
              'user_message',
              '{"type":"user_message","text":"hello"}',
              'support_agent'
            );
            PRAGMA user_version = 8;
            """
        )

    SqliteRuntimeBootstrap(str(db_path)).init_db()

    assert _db_version(db_path) == SQLITE_RUNTIME_DB_VERSION
    assert "delta_compact_tokens" in _table_columns(db_path, "agent_context_entries")
    assert _index_exists(
        db_path,
        "idx_agent_context_usage_markers_context_sequence",
    )
    assert _table_exists(db_path, "agent_context_state") is True
    assert _count_rows(db_path, "agent_context_entries") == 0


def test_sqlite_runtime_bootstrap_resets_v6_agent_context_schema(tmp_path) -> None:
    db_path = tmp_path / "runtime.db"
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE runs (
              id TEXT PRIMARY KEY,
              source TEXT NOT NULL,
              ref TEXT NOT NULL,
              snapshot_json TEXT NOT NULL,
              status TEXT NOT NULL,
              current TEXT,
              inputs_json TEXT NOT NULL DEFAULT '{}',
              step_executions_json TEXT NOT NULL DEFAULT '{}',
              agents_json TEXT NOT NULL DEFAULT '{}',
              steering_queue_json TEXT NOT NULL DEFAULT '[]',
              cancel_reason TEXT,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              finished_at TEXT
            );
            CREATE TABLE agent_context_entries (
              id TEXT PRIMARY KEY,
              run_id TEXT NOT NULL,
              context_id TEXT NOT NULL,
              sequence INTEGER NOT NULL,
              entry_type TEXT NOT NULL,
              message_type TEXT NULL,
              legacy_position_tokens INTEGER NULL,
              legacy_window_tokens INTEGER NULL,
              payload_json TEXT NOT NULL,
              usage_json TEXT NULL,
              source_step_id TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO runs (
              id,
              source,
              ref,
              snapshot_json,
              status,
              inputs_json,
              step_executions_json
            )
            VALUES (
              'run-1',
              'internal',
              'demo',
              '{}',
              'RUNNING',
              '{}',
              '{}'
            );
            INSERT INTO agent_context_entries (
              id,
              run_id,
              context_id,
              sequence,
              entry_type,
              message_type,
              legacy_position_tokens,
              legacy_window_tokens,
              payload_json,
              usage_json,
              source_step_id
            )
            VALUES (
              'entry-1',
              'run-1',
              'ctx-1',
              1,
              'assistant_message',
              'final',
              120,
              80,
              '{"type":"assistant_message","turn_id":"turn-1","message_type":"final","text":"ok"}',
              '{"prompt_tokens":120,"output_tokens":10,"total_tokens":130}',
              'support_agent'
            );
            PRAGMA user_version = 6;
            """
        )

    SqliteRuntimeBootstrap(str(db_path)).init_db()

    columns = _table_columns(db_path, "agent_context_entries")
    assert _db_version(db_path) == SQLITE_RUNTIME_DB_VERSION
    assert "delta_tokens" in columns
    assert "compaction_id" in columns
    assert "legacy_position_tokens" not in columns
    assert "legacy_window_tokens" not in columns
    assert _count_rows(db_path, "agent_context_entries") == 0


def _db_version(db_path) -> int:  # noqa: ANN001
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("PRAGMA user_version").fetchone()
    assert row is not None
    return int(row[0])


def _table_exists(db_path, table: str) -> bool:  # noqa: ANN001
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT 1
            FROM sqlite_master
            WHERE type = 'table' AND name = ?
            """,
            (table,),
        ).fetchone()
    return row is not None


def _count_rows(db_path, table: str) -> int:  # noqa: ANN001
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
    assert row is not None
    return int(row[0])


def _index_exists(db_path, index: str) -> bool:  # noqa: ANN001
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT 1
            FROM sqlite_master
            WHERE type = 'index' AND name = ?
            """,
            (index,),
        ).fetchone()
    return row is not None


def _table_columns(db_path, table: str) -> set[str]:  # noqa: ANN001
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {str(row[1]) for row in rows}


def test_sqlite_runtime_bootstrap_resets_v10_database(tmp_path) -> None:
    db_path = tmp_path / "runtime.db"
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE webhook_registrations (
              webhook TEXT PRIMARY KEY,
              secret TEXT NOT NULL,
              method TEXT NOT NULL DEFAULT 'POST',
              auth TEXT NOT NULL DEFAULT 'signed',
              payload_source TEXT NOT NULL DEFAULT 'body_json',
              enabled INTEGER NOT NULL DEFAULT 1,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO webhook_registrations (webhook, secret)
            VALUES ('github', 'secret-1');
            PRAGMA user_version = 10;
            """
        )

    SqliteRuntimeBootstrap(str(db_path)).init_db()

    assert _db_version(db_path) == SQLITE_RUNTIME_DB_VERSION
    assert "token_header" in _table_columns(db_path, "webhook_registrations")
    assert _count_rows(db_path, "webhook_registrations") == 0


def test_bootstrap_enables_persistent_wal_without_changing_existing_data(tmp_path: Path) -> None:
    db_path = tmp_path / "runtime.db"
    bootstrap = SqliteRuntimeBootstrap(str(db_path))
    bootstrap.init_db()
    with closing(sqlite3.connect(db_path)) as conn:
        assert conn.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"
        conn.execute("CREATE TABLE retained_items (value TEXT)")
        conn.execute("INSERT INTO retained_items VALUES ('saved')")
        conn.commit()

    bootstrap.init_db()
    bootstrap.init_db()

    with closing(sqlite3.connect(db_path)) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert conn.execute("SELECT value FROM retained_items").fetchone()[0] == "saved"
        assert conn.execute("PRAGMA user_version").fetchone()[0] == SQLITE_RUNTIME_DB_VERSION


def test_wal_reader_can_query_while_another_connection_has_uncommitted_writes(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "runtime.db"
    SqliteRuntimeBootstrap(str(db_path)).init_db()
    with closing(sqlite3.connect(db_path)) as writer:
        writer.execute("CREATE TABLE concurrent_items (value TEXT)")
        writer.execute("INSERT INTO concurrent_items VALUES ('committed')")
        writer.commit()
        writer.execute("BEGIN EXCLUSIVE")
        writer.execute("INSERT INTO concurrent_items VALUES ('pending')")
        try:
            with closing(sqlite3.connect(db_path, timeout=0)) as reader:
                rows = reader.execute("SELECT value FROM concurrent_items").fetchall()
                assert rows == [("committed",)]
        finally:
            writer.rollback()
