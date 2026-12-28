"""Non-destructive SQLite v6.0.0 persistence for failure diagnosis and repairs (WP6.59)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError

from researchforge.core.errors import RecordNotFoundError, StorageError
from researchforge.core.models import utc_now
from researchforge.debugging.contracts import (
    DebuggerTrainingRecord,
    DiagnosisResult,
    FailureRecord,
    RepairAttempt,
    RepairProposal,
    RepairStatus,
)
from researchforge.debugging.repair import validate_repair_transition

DEBUGGING_SCHEMA_VERSION = "6.0.0"

_DEBUG_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS failure_records (
        failure_id TEXT PRIMARY KEY,
        run_id TEXT,
        category TEXT NOT NULL,
        signature_sha256 TEXT,
        is_synthetic INTEGER NOT NULL DEFAULT 0,
        record_json TEXT NOT NULL,
        observed_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS diagnosis_records (
        diagnosis_id TEXT PRIMARY KEY,
        failure_id TEXT NOT NULL,
        primary_category TEXT NOT NULL,
        abstained INTEGER NOT NULL DEFAULT 0,
        record_json TEXT NOT NULL,
        diagnosed_at TEXT NOT NULL,
        FOREIGN KEY (failure_id) REFERENCES failure_records(failure_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS repair_proposals (
        proposal_id TEXT PRIMARY KEY,
        failure_id TEXT NOT NULL,
        diagnosis_id TEXT NOT NULL,
        policy_class TEXT NOT NULL,
        record_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (failure_id) REFERENCES failure_records(failure_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS repair_attempts (
        attempt_id TEXT PRIMARY KEY,
        failure_id TEXT NOT NULL,
        proposal_id TEXT NOT NULL,
        attempt_number INTEGER NOT NULL,
        status TEXT NOT NULL,
        outcome TEXT,
        record_json TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (failure_id) REFERENCES failure_records(failure_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS repair_transitions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        attempt_id TEXT NOT NULL,
        from_state TEXT NOT NULL,
        to_state TEXT NOT NULL,
        reason TEXT,
        occurred_at TEXT NOT NULL,
        FOREIGN KEY (attempt_id) REFERENCES repair_attempts(attempt_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS debugger_training_records (
        record_id TEXT PRIMARY KEY,
        failure_id TEXT NOT NULL,
        is_synthetic INTEGER NOT NULL DEFAULT 0,
        training_eligible INTEGER NOT NULL DEFAULT 0,
        record_json TEXT NOT NULL,
        recorded_at TEXT NOT NULL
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


class DebuggingStore:
    """Additive v6.0.0 debugging store preserving all Phase 1-5 records."""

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
                for ddl in _DEBUG_DDL:
                    conn.execute(text(ddl))
                conn.execute(
                    text(
                        "INSERT INTO schema_meta(key, value, updated_at) "
                        "VALUES ('schema_version', :ver, :ts) "
                        "ON CONFLICT(key) DO UPDATE SET value = :ver, updated_at = :ts"
                    ),
                    {"ver": DEBUGGING_SCHEMA_VERSION, "ts": utc_now().isoformat()},
                )
        except (OSError, SQLAlchemyError) as exc:
            raise StorageError(f"Debugging schema migration failed: {exc}") from exc

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def _require(self) -> Engine:
        if self._engine is None:
            raise StorageError("DebuggingStore is not initialized.")
        return self._engine

    def save_failure(self, rec: FailureRecord) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO failure_records("
                    "failure_id, run_id, category, signature_sha256, is_synthetic, "
                    "record_json, observed_at) "
                    "VALUES (:fid, :rid, :cat, :sig, :syn, :rjson, :ts)"
                ),
                {
                    "fid": rec.failure_id,
                    "rid": rec.run_id,
                    "cat": str(rec.category),
                    "sig": rec.signature.signature_sha256 if rec.signature else None,
                    "syn": int(rec.is_synthetic),
                    "rjson": rec.model_dump_json(),
                    "ts": rec.observed_at.isoformat(),
                },
            )

    def get_failure(self, failure_id: str) -> FailureRecord:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT record_json FROM failure_records WHERE failure_id = :fid"),
                {"fid": failure_id},
            ).fetchone()
            if row is None:
                raise RecordNotFoundError(f"Failure record not found: {failure_id}")
            return FailureRecord.model_validate_json(str(row[0]))

    def list_failures(self) -> list[FailureRecord]:
        with self._require().connect() as conn:
            rows = conn.execute(
                text("SELECT record_json FROM failure_records ORDER BY observed_at DESC")
            ).fetchall()
            return [FailureRecord.model_validate_json(str(r[0])) for r in rows]

    def save_diagnosis(self, diag: DiagnosisResult) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO diagnosis_records("
                    "diagnosis_id, failure_id, primary_category, abstained, "
                    "record_json, diagnosed_at) VALUES (:did, :fid, :cat, :abs, :rjson, :ts)"
                ),
                {
                    "did": diag.diagnosis_id,
                    "fid": diag.failure_id,
                    "cat": str(diag.primary_category),
                    "abs": int(diag.abstained),
                    "rjson": diag.model_dump_json(),
                    "ts": diag.diagnosed_at.isoformat(),
                },
            )

    def save_proposal(self, prop: RepairProposal) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO repair_proposals("
                    "proposal_id, failure_id, diagnosis_id, policy_class, record_json, created_at) "
                    "VALUES (:pid, :fid, :did, :pc, :rjson, :ts)"
                ),
                {
                    "pid": prop.proposal_id,
                    "fid": prop.failure_id,
                    "did": prop.diagnosis_id,
                    "pc": str(prop.policy_class),
                    "rjson": prop.model_dump_json(),
                    "ts": prop.created_at.isoformat(),
                },
            )

    def save_attempt(self, att: RepairAttempt) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO repair_attempts("
                    "attempt_id, failure_id, proposal_id, attempt_number, status, "
                    "outcome, record_json, updated_at) "
                    "VALUES (:aid, :fid, :pid, :num, :st, :out, :rjson, :ts)"
                ),
                {
                    "aid": att.attempt_id,
                    "fid": att.failure_id,
                    "pid": att.proposal_id,
                    "num": att.attempt_number,
                    "st": str(att.status),
                    "out": str(att.outcome) if att.outcome else None,
                    "rjson": att.model_dump_json(),
                    "ts": att.updated_at.isoformat(),
                },
            )

    def record_transition(
        self,
        attempt_id: str,
        from_state: RepairStatus,
        to_state: RepairStatus,
        reason: str = "",
    ) -> None:
        validate_repair_transition(from_state, to_state)
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO repair_transitions("
                    "attempt_id, from_state, to_state, reason, occurred_at) "
                    "VALUES (:aid, :f, :t, :r, :ts)"
                ),
                {
                    "aid": attempt_id,
                    "f": str(from_state),
                    "t": str(to_state),
                    "r": reason,
                    "ts": utc_now().isoformat(),
                },
            )

    def save_training_record(self, rec: DebuggerTrainingRecord) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO debugger_training_records("
                    "record_id, failure_id, is_synthetic, training_eligible, "
                    "record_json, recorded_at) VALUES (:rid, :fid, :syn, :el, :rjson, :ts)"
                ),
                {
                    "rid": rec.record_id,
                    "fid": rec.failure_id,
                    "syn": int(rec.is_synthetic),
                    "el": int(rec.training_eligible),
                    "rjson": rec.model_dump_json(),
                    "ts": rec.recorded_at.isoformat(),
                },
            )

    def list_training_records(self) -> list[DebuggerTrainingRecord]:
        with self._require().connect() as conn:
            rows = conn.execute(
                text("SELECT record_json FROM debugger_training_records ORDER BY recorded_at DESC")
            ).fetchall()
            return [DebuggerTrainingRecord.model_validate_json(str(r[0])) for r in rows]
