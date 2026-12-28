"""Non-destructive SQLite schema migration (2.0.0 -> 3.0.0) & checkpoint store (WP3.41)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError

from researchforge.agents.contracts import AgentExecutionRecord
from researchforge.core.errors import RecordNotFoundError, StorageError
from researchforge.core.models import utc_now
from researchforge.orchestration.contracts import (
    ResearchApprovalRecord,
    ResearchStage,
    ResearchWorkflowState,
    WorkflowCheckpoint,
)

ORCHESTRATION_SCHEMA_VERSION = "3.0.0"

_PHASE3_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS research_workflows (
        workflow_id TEXT PRIMARY KEY,
        objective TEXT NOT NULL,
        stage TEXT NOT NULL,
        provider_name TEXT NOT NULL,
        model_id TEXT NOT NULL,
        is_mock_run INTEGER NOT NULL DEFAULT 0,
        state_json TEXT NOT NULL,
        error TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_stage_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        workflow_id TEXT NOT NULL,
        stage TEXT NOT NULL,
        detail TEXT,
        occurred_at TEXT NOT NULL,
        FOREIGN KEY (workflow_id) REFERENCES research_workflows(workflow_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS workflow_checkpoints (
        checkpoint_id TEXT PRIMARY KEY,
        workflow_id TEXT NOT NULL,
        stage TEXT NOT NULL,
        state_json TEXT NOT NULL,
        state_sha256 TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (workflow_id) REFERENCES research_workflows(workflow_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS agent_executions (
        record_id TEXT PRIMARY KEY,
        workflow_id TEXT NOT NULL,
        agent_id TEXT NOT NULL,
        prompt_id TEXT NOT NULL,
        prompt_version TEXT NOT NULL,
        prompt_sha256 TEXT NOT NULL,
        provider TEXT NOT NULL,
        model_id TEXT NOT NULL,
        is_mock INTEGER NOT NULL DEFAULT 0,
        succeeded INTEGER NOT NULL,
        input_tokens INTEGER NOT NULL,
        output_tokens INTEGER NOT NULL,
        latency_ms REAL NOT NULL,
        attempts INTEGER NOT NULL,
        error TEXT,
        occurred_at TEXT NOT NULL,
        FOREIGN KEY (workflow_id) REFERENCES research_workflows(workflow_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_approvals (
        approval_id TEXT PRIMARY KEY,
        workflow_id TEXT NOT NULL,
        operation TEXT NOT NULL,
        artifact_sha256 TEXT NOT NULL,
        decision TEXT NOT NULL,
        decided_by TEXT NOT NULL,
        rationale TEXT NOT NULL DEFAULT '',
        decided_at TEXT NOT NULL,
        FOREIGN KEY (workflow_id) REFERENCES research_workflows(workflow_id) ON DELETE CASCADE
    )
    """,
)


def sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _configure_pragmas(dbapi_connection: object, _conn_record: object) -> None:
    if isinstance(dbapi_connection, sqlite3.Connection):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA busy_timeout=5000;")
        cur.close()


class OrchestrationStore:
    """Additive v3.0.0 store preserving all Phase 1 & Phase 2 tables/data."""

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
                for ddl in _PHASE3_DDL:
                    conn.execute(text(ddl))
                conn.execute(
                    text(
                        "INSERT INTO schema_meta(key, value, updated_at) "
                        "VALUES ('schema_version', :ver, :ts) "
                        "ON CONFLICT(key) DO UPDATE SET value = :ver, updated_at = :ts"
                    ),
                    {"ver": ORCHESTRATION_SCHEMA_VERSION, "ts": utc_now().isoformat()},
                )
        except (OSError, SQLAlchemyError) as exc:
            raise StorageError(f"Orchestration schema migration failed: {exc}") from exc

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def _require(self) -> Engine:
        if self._engine is None:
            raise StorageError("OrchestrationStore is not initialized.")
        return self._engine

    def get_schema_version(self) -> str:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT value FROM schema_meta WHERE key = 'schema_version'")
            ).fetchone()
            return str(row[0]) if row else "unknown"

    def save_workflow(self, state: ResearchWorkflowState, *, detail: str | None = None) -> None:
        state_json = state.model_dump_json()
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO research_workflows("
                    "workflow_id, objective, stage, provider_name, model_id, is_mock_run, "
                    "state_json, error, created_at, updated_at"
                    ") VALUES ("
                    ":wid, :obj, :stage, :prov, :model, :mock, :sjson, :err, :cat, :uat"
                    ") ON CONFLICT(workflow_id) DO UPDATE SET "
                    "stage=excluded.stage, state_json=excluded.state_json, "
                    "error=excluded.error, updated_at=excluded.updated_at"
                ),
                {
                    "wid": state.workflow_id,
                    "obj": state.objective,
                    "stage": str(state.stage),
                    "prov": state.provider_name,
                    "model": state.model_id,
                    "mock": int(state.is_mock_run),
                    "sjson": state_json,
                    "err": state.error,
                    "cat": state.created_at.isoformat(),
                    "uat": state.updated_at.isoformat(),
                },
            )
            conn.execute(
                text(
                    "INSERT INTO research_stage_history(workflow_id, stage, detail, occurred_at) "
                    "VALUES (:wid, :stage, :detail, :ts)"
                ),
                {
                    "wid": state.workflow_id,
                    "stage": str(state.stage),
                    "detail": detail,
                    "ts": utc_now().isoformat(),
                },
            )

    def get_workflow(self, workflow_id: str) -> ResearchWorkflowState:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT state_json FROM research_workflows WHERE workflow_id = :wid"),
                {"wid": workflow_id},
            ).fetchone()
            if row is None:
                raise RecordNotFoundError(f"Research workflow not found: {workflow_id}")
            return ResearchWorkflowState.model_validate_json(str(row[0]))

    def list_workflows(self) -> list[ResearchWorkflowState]:
        with self._require().connect() as conn:
            rows = conn.execute(
                text("SELECT state_json FROM research_workflows ORDER BY created_at DESC")
            ).fetchall()
            return [ResearchWorkflowState.model_validate_json(str(r[0])) for r in rows]

    def save_checkpoint(self, state: ResearchWorkflowState) -> WorkflowCheckpoint:
        sjson = state.model_dump_json()
        cp = WorkflowCheckpoint(
            workflow_id=state.workflow_id,
            stage=state.stage,
            state_json=sjson,
            state_sha256=sha256_text(sjson),
        )
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO workflow_checkpoints("
                    "checkpoint_id, workflow_id, stage, state_json, state_sha256, created_at"
                    ") VALUES (:cid, :wid, :stage, :sjson, :sha, :ts)"
                ),
                {
                    "cid": cp.checkpoint_id,
                    "wid": cp.workflow_id,
                    "stage": str(cp.stage),
                    "sjson": cp.state_json,
                    "sha": cp.state_sha256,
                    "ts": cp.created_at.isoformat(),
                },
            )
        return cp

    def load_latest_checkpoint(self, workflow_id: str) -> ResearchWorkflowState:
        with self._require().connect() as conn:
            row = conn.execute(
                text(
                    "SELECT state_json, state_sha256 FROM workflow_checkpoints "
                    "WHERE workflow_id = :wid ORDER BY created_at DESC LIMIT 1"
                ),
                {"wid": workflow_id},
            ).fetchone()
            if row is None:
                raise RecordNotFoundError(f"No checkpoint found for workflow: {workflow_id}")
            sjson, expected_sha = str(row[0]), str(row[1])
            actual_sha = sha256_text(sjson)
            if actual_sha != expected_sha:
                raise StorageError(
                    f"Checkpoint integrity failure for '{workflow_id}': "
                    f"expected {expected_sha}, got {actual_sha}."
                )
            return ResearchWorkflowState.model_validate_json(sjson)

    def save_agent_record(self, rec: AgentExecutionRecord) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO agent_executions("
                    "record_id, workflow_id, agent_id, prompt_id, prompt_version, prompt_sha256, "
                    "provider, model_id, is_mock, succeeded, input_tokens, output_tokens, "
                    "latency_ms, attempts, error, occurred_at"
                    ") VALUES ("
                    ":rid, :wid, :aid, :pid, :pver, :psha, :prov, :model, :mock, :ok, "
                    ":in_t, :out_t, :lat, :att, :err, :ts)"
                ),
                {
                    "rid": rec.record_id,
                    "wid": rec.workflow_id,
                    "aid": rec.agent_id,
                    "pid": rec.prompt_id,
                    "pver": rec.prompt_version,
                    "psha": rec.prompt_sha256,
                    "prov": rec.provider,
                    "model": rec.model_id,
                    "mock": int(rec.is_mock),
                    "ok": int(rec.succeeded),
                    "in_t": rec.input_tokens,
                    "out_t": rec.output_tokens,
                    "lat": rec.latency_ms,
                    "att": rec.attempts,
                    "err": rec.error,
                    "ts": rec.occurred_at.isoformat(),
                },
            )

    def save_approval(self, rec: ResearchApprovalRecord) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO research_approvals("
                    "approval_id, workflow_id, operation, artifact_sha256, decision, "
                    "decided_by, rationale, decided_at"
                    ") VALUES (:aid, :wid, :op, :sha, :dec, :by, :rat, :ts)"
                ),
                {
                    "aid": rec.approval_id,
                    "wid": rec.workflow_id,
                    "op": rec.operation,
                    "sha": rec.artifact_sha256,
                    "dec": str(rec.decision),
                    "by": rec.decided_by,
                    "rat": rec.rationale,
                    "ts": rec.decided_at.isoformat(),
                },
            )

    def get_stage_history(self, workflow_id: str) -> list[dict[str, str | None]]:
        with self._require().connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT stage, detail, occurred_at FROM research_stage_history "
                    "WHERE workflow_id = :wid ORDER BY id ASC"
                ),
                {"wid": workflow_id},
            ).fetchall()
            return [
                {"stage": str(r[0]), "detail": str(r[1]) if r[1] else None, "at": str(r[2])}
                for r in rows
            ]

    def export_workflow_json(self, workflow_id: str, output_path: Path) -> None:
        state = self.get_workflow(workflow_id)
        payload = {
            "workflow": state.model_dump(mode="json"),
            "stage_history": self.get_stage_history(workflow_id),
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


__all__ = ["ORCHESTRATION_SCHEMA_VERSION", "OrchestrationStore", "ResearchStage", "sha256_text"]
