"""Non-destructive SQLite v7.0.0 persistence for evaluation & verification (WP7.67)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError

from researchforge.core.errors import StorageError
from researchforge.core.models import utc_now
from researchforge.evaluation.contracts import (
    ClaimEvidenceTrainingRecord,
    ClaimVerificationResult,
    ContradictionRecord,
    ScientificClaim,
    ScientificIntegrityFinding,
)

EVALUATION_SCHEMA_VERSION = "7.0.0"

_EVAL_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS scientific_claims (
        claim_id TEXT PRIMARY KEY,
        category TEXT NOT NULL,
        record_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS claim_verifications (
        verification_id TEXT PRIMARY KEY,
        claim_id TEXT NOT NULL,
        status TEXT NOT NULL,
        record_json TEXT NOT NULL,
        verified_at TEXT NOT NULL,
        FOREIGN KEY (claim_id) REFERENCES scientific_claims(claim_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS contradiction_records (
        contradiction_id TEXT PRIMARY KEY,
        claim_a_id TEXT NOT NULL,
        claim_b_id TEXT NOT NULL,
        same_context INTEGER NOT NULL,
        record_json TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS integrity_findings (
        finding_id TEXT PRIMARY KEY,
        code TEXT NOT NULL,
        severity TEXT NOT NULL,
        affected_ref TEXT NOT NULL,
        record_json TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS verifier_training_records (
        record_id TEXT PRIMARY KEY,
        relation_label TEXT NOT NULL,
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


class EvaluationStore:
    """Additive v7.0.0 evaluation & verification store preserving all Phase 1-6 records."""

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
                for ddl in _EVAL_DDL:
                    conn.execute(text(ddl))
                conn.execute(
                    text(
                        "INSERT INTO schema_meta(key, value, updated_at) "
                        "VALUES ('schema_version', :ver, :ts) "
                        "ON CONFLICT(key) DO UPDATE SET value = :ver, updated_at = :ts"
                    ),
                    {"ver": EVALUATION_SCHEMA_VERSION, "ts": utc_now().isoformat()},
                )
        except (OSError, SQLAlchemyError) as exc:
            raise StorageError(f"Evaluation schema migration failed: {exc}") from exc

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def _require(self) -> Engine:
        if self._engine is None:
            raise StorageError("EvaluationStore is not initialized.")
        return self._engine

    def get_schema_version(self) -> str:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT value FROM schema_meta WHERE key = 'schema_version'")
            ).fetchone()
            return str(row[0]) if row else "unknown"

    def save_claim(self, claim: ScientificClaim) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO scientific_claims("
                    "claim_id, category, record_json, created_at) "
                    "VALUES (:cid, :cat, :rjson, :ts)"
                ),
                {
                    "cid": claim.claim_id,
                    "cat": str(claim.category),
                    "rjson": claim.model_dump_json(),
                    "ts": claim.created_at.isoformat(),
                },
            )

    def save_verification(self, res: ClaimVerificationResult) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO claim_verifications("
                    "verification_id, claim_id, status, record_json, verified_at) "
                    "VALUES (:vid, :cid, :st, :rjson, :ts)"
                ),
                {
                    "vid": res.verification_id,
                    "cid": res.claim_id,
                    "st": str(res.status),
                    "rjson": res.model_dump_json(),
                    "ts": res.verified_at.isoformat(),
                },
            )

    def save_contradiction(self, rec: ContradictionRecord) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO contradiction_records("
                    "contradiction_id, claim_a_id, claim_b_id, same_context, "
                    "record_json, recorded_at) "
                    "VALUES (:id, :a, :b, :sc, :rjson, :ts)"
                ),
                {
                    "id": rec.contradiction_id,
                    "a": rec.claim_a_id,
                    "b": rec.claim_b_id,
                    "sc": int(rec.same_context),
                    "rjson": rec.model_dump_json(),
                    "ts": rec.recorded_at.isoformat(),
                },
            )

    def save_integrity_finding(self, f: ScientificIntegrityFinding) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO integrity_findings("
                    "finding_id, code, severity, affected_ref, record_json, recorded_at) "
                    "VALUES (:fid, :code, :sev, :ref, :rjson, :ts)"
                ),
                {
                    "fid": f.finding_id,
                    "code": f.code,
                    "sev": str(f.severity),
                    "ref": f.affected_ref,
                    "rjson": f.model_dump_json(),
                    "ts": f.recorded_at.isoformat(),
                },
            )

    def list_integrity_findings(self) -> list[ScientificIntegrityFinding]:
        with self._require().connect() as conn:
            rows = conn.execute(
                text("SELECT record_json FROM integrity_findings ORDER BY recorded_at DESC")
            ).fetchall()
            return [ScientificIntegrityFinding.model_validate_json(str(r[0])) for r in rows]

    def save_training_record(self, rec: ClaimEvidenceTrainingRecord) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO verifier_training_records("
                    "record_id, relation_label, is_synthetic, training_eligible, "
                    "record_json, recorded_at) VALUES (:rid, :lbl, :syn, :el, :rjson, :ts)"
                ),
                {
                    "rid": rec.record_id,
                    "lbl": str(rec.relation_label),
                    "syn": int(rec.is_synthetic),
                    "el": int(rec.training_eligible),
                    "rjson": rec.model_dump_json(),
                    "ts": rec.recorded_at.isoformat(),
                },
            )
