"""Non-destructive SQLite schema migration (3.0.0 -> 4.0.0) for execution & codegen."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError

from researchforge.codegen.contracts import GeneratedProject
from researchforge.core.errors import RecordNotFoundError, StorageError
from researchforge.core.models import utc_now
from researchforge.execution.contracts import (
    ExecutionApprovalDecision,
    ExecutionResult,
    ExecutionStatus,
)
from researchforge.execution.lifecycle import validate_execution_transition

EXECUTION_SCHEMA_VERSION = "4.0.0"

_PHASE4_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS generated_projects (
        project_id TEXT PRIMARY KEY,
        plan_id TEXT NOT NULL,
        workflow_id TEXT,
        project_sha256 TEXT NOT NULL,
        revision INTEGER NOT NULL,
        is_mock_generated INTEGER NOT NULL DEFAULT 0,
        project_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS execution_approvals (
        approval_id TEXT PRIMARY KEY,
        execution_id TEXT NOT NULL,
        workflow_id TEXT NOT NULL,
        project_sha256 TEXT NOT NULL,
        approved INTEGER NOT NULL,
        is_mock_approval INTEGER NOT NULL DEFAULT 0,
        approved_by TEXT NOT NULL,
        approval_json TEXT NOT NULL,
        consumed INTEGER NOT NULL DEFAULT 0,
        decided_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS execution_runs (
        execution_id TEXT PRIMARY KEY,
        workflow_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        backend_name TEXT NOT NULL,
        status TEXT NOT NULL,
        classification TEXT NOT NULL,
        is_mock INTEGER NOT NULL DEFAULT 0,
        result_json TEXT,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS execution_transitions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        execution_id TEXT NOT NULL,
        from_state TEXT NOT NULL,
        to_state TEXT NOT NULL,
        reason TEXT,
        occurred_at TEXT NOT NULL,
        FOREIGN KEY (execution_id) REFERENCES execution_runs(execution_id) ON DELETE CASCADE
    )
    """,
)


def _configure_pragmas(dbapi_connection: object, _conn_record: object) -> None:
    if isinstance(dbapi_connection, sqlite3.Connection):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA busy_timeout=5000;")
        cur.close()


class ExecutionStore:
    """Additive v4.0.0 store preserving all Phase 1-3 tables and data."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._engine: Engine | None = None

    def initialize(self) -> None:
        try:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            url = f"sqlite:///{self._db_path.resolve().as_posix()}"
            self._engine = create_engine(url, future=True, pool_pre_ping=True)
            event.listen(self._engine, "connect", _configure_pragmas)
            with self._engine.begin() as conn:
                conn.execute(
                    text(
                        "CREATE TABLE IF NOT EXISTS schema_meta ("
                        "key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)"
                    )
                )
                for ddl in _PHASE4_DDL:
                    conn.execute(text(ddl))
                conn.execute(
                    text(
                        "INSERT INTO schema_meta(key, value, updated_at) "
                        "VALUES ('schema_version', :ver, :ts) "
                        "ON CONFLICT(key) DO UPDATE SET value = :ver, updated_at = :ts"
                    ),
                    {"ver": EXECUTION_SCHEMA_VERSION, "ts": utc_now().isoformat()},
                )
        except (OSError, SQLAlchemyError) as exc:
            raise StorageError(f"Execution schema migration failed: {exc}") from exc

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def _require(self) -> Engine:
        if self._engine is None:
            raise StorageError("ExecutionStore is not initialized.")
        return self._engine

    def get_schema_version(self) -> str:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT value FROM schema_meta WHERE key = 'schema_version'")
            ).fetchone()
            return str(row[0]) if row else "unknown"

    def save_project(self, project: GeneratedProject) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO generated_projects("
                    "project_id, plan_id, workflow_id, project_sha256, revision, "
                    "is_mock_generated, project_json, created_at) "
                    "VALUES (:pid, :plan_id, :wid, :sha, :rev, :mock, :pjson, :cat)"
                ),
                {
                    "pid": project.project_id,
                    "plan_id": project.plan_id,
                    "wid": project.workflow_id,
                    "sha": project.project_sha256,
                    "rev": project.revision,
                    "mock": int(project.is_mock_generated),
                    "pjson": project.model_dump_json(),
                    "cat": project.created_at.isoformat(),
                },
            )

    def get_project(self, project_id: str) -> GeneratedProject:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT project_json FROM generated_projects WHERE project_id = :pid"),
                {"pid": project_id},
            ).fetchone()
            if row is None:
                raise RecordNotFoundError(f"Generated project not found: {project_id}")
            return GeneratedProject.model_validate_json(str(row[0]))

    def save_approval(self, approval: ExecutionApprovalDecision) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO execution_approvals("
                    "approval_id, execution_id, workflow_id, project_sha256, approved, "
                    "is_mock_approval, approved_by, approval_json, consumed, decided_at) "
                    "VALUES (:aid, :eid, :wid, :sha, :ok, :mock, :by, :ajson, 0, :ts)"
                ),
                {
                    "aid": approval.approval_id,
                    "eid": approval.execution_id,
                    "wid": approval.workflow_id,
                    "sha": approval.project_sha256,
                    "ok": int(approval.approved),
                    "mock": int(approval.is_mock_approval),
                    "by": approval.approved_by,
                    "ajson": approval.model_dump_json(),
                    "ts": approval.decided_at.isoformat(),
                },
            )

    def save_execution_result(
        self,
        *,
        workflow_id: str,
        project_id: str,
        result: ExecutionResult,
    ) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO execution_runs("
                    "execution_id, workflow_id, project_id, backend_name, status, "
                    "classification, is_mock, result_json, updated_at) "
                    "VALUES (:eid, :wid, :pid, :bn, :st, :cls, :mock, :rjson, :ts)"
                ),
                {
                    "eid": result.execution_id,
                    "wid": workflow_id,
                    "pid": project_id,
                    "bn": result.backend_name,
                    "st": str(result.status),
                    "cls": str(result.classification),
                    "mock": int(result.is_mock),
                    "rjson": result.model_dump_json(),
                    "ts": utc_now().isoformat(),
                },
            )

    def record_transition(
        self,
        execution_id: str,
        from_state: ExecutionStatus,
        to_state: ExecutionStatus,
        reason: str = "",
    ) -> None:
        validate_execution_transition(from_state, to_state)
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO execution_transitions("
                    "execution_id, from_state, to_state, reason, occurred_at) "
                    "VALUES (:eid, :f, :t, :r, :ts)"
                ),
                {
                    "eid": execution_id,
                    "f": str(from_state),
                    "t": str(to_state),
                    "r": reason,
                    "ts": utc_now().isoformat(),
                },
            )

    def get_execution_result(self, execution_id: str) -> ExecutionResult:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT result_json FROM execution_runs WHERE execution_id = :eid"),
                {"eid": execution_id},
            ).fetchone()
            if row is None or row[0] is None:
                raise RecordNotFoundError(f"Execution run not found: {execution_id}")
            return ExecutionResult.model_validate_json(str(row[0]))
