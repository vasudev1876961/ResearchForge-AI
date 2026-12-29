"""Non-destructive SQLite v9.0.0 persistence & JSONL/CSV export for training data."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError

from researchforge.core.errors import StorageError
from researchforge.core.models import utc_now
from researchforge.training_data.contracts import (
    AnnotationReview,
    DatasetManifest,
    DatasetSplitManifest,
    TrainingRecord,
)

TRAINING_DATA_SCHEMA_VERSION = "9.0.0"

_TD_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS training_records_v9 (
        record_id TEXT PRIMARY KEY,
        component TEXT NOT NULL,
        source_id TEXT NOT NULL,
        group_id TEXT NOT NULL,
        content_sha256 TEXT NOT NULL UNIQUE,
        quarantined INTEGER NOT NULL DEFAULT 0,
        training_eligible INTEGER NOT NULL DEFAULT 0,
        is_synthetic INTEGER NOT NULL DEFAULT 0,
        record_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_td_comp ON training_records_v9(component)",
    "CREATE INDEX IF NOT EXISTS idx_td_elig ON training_records_v9(training_eligible)",
    """
    CREATE TABLE IF NOT EXISTS annotation_reviews (
        review_id TEXT PRIMARY KEY,
        record_id TEXT NOT NULL,
        status TEXT NOT NULL,
        reviewer TEXT NOT NULL,
        record_json TEXT NOT NULL,
        reviewed_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dataset_split_manifests (
        manifest_sha256 TEXT PRIMARY KEY,
        component TEXT NOT NULL,
        dataset_version TEXT NOT NULL,
        record_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dataset_manifests_v9 (
        manifest_id TEXT PRIMARY KEY,
        component TEXT NOT NULL,
        version TEXT NOT NULL,
        record_json TEXT NOT NULL,
        created_at TEXT NOT NULL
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


class TrainingDataStore:
    """Additive v9.0.0 store preserving all Phase 1-8 records."""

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
                for ddl in _TD_DDL:
                    conn.execute(text(ddl))
                conn.execute(
                    text(
                        "INSERT INTO schema_meta(key, value, updated_at) "
                        "VALUES ('schema_version', :ver, :ts) "
                        "ON CONFLICT(key) DO UPDATE SET value = :ver, updated_at = :ts"
                    ),
                    {"ver": TRAINING_DATA_SCHEMA_VERSION, "ts": utc_now().isoformat()},
                )
        except (OSError, SQLAlchemyError) as exc:
            raise StorageError(f"Training data schema migration failed: {exc}") from exc

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def _require(self) -> Engine:
        if self._engine is None:
            raise StorageError("TrainingDataStore is not initialized.")
        return self._engine

    def get_schema_version(self) -> str:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT value FROM schema_meta WHERE key = 'schema_version'")
            ).fetchone()
            return str(row[0]) if row else "unknown"

    def save_record(self, rec: TrainingRecord) -> bool:
        """Idempotently save a record; returns True if inserted, False if duplicate hash."""
        with self._require().begin() as conn:
            existing = conn.execute(
                text("SELECT 1 FROM training_records_v9 WHERE content_sha256 = :h"),
                {"h": rec.content_sha256},
            ).fetchone()
            if existing is not None:
                return False
            conn.execute(
                text(
                    "INSERT INTO training_records_v9("
                    "record_id, component, source_id, group_id, content_sha256, "
                    "quarantined, training_eligible, is_synthetic, record_json, created_at) "
                    "VALUES (:rid, :comp, :sid, :gid, :h, :q, :el, :syn, :rjson, :ts)"
                ),
                {
                    "rid": rec.record_id,
                    "comp": str(rec.component),
                    "sid": rec.source_id,
                    "gid": rec.group_id,
                    "h": rec.content_sha256,
                    "q": int(rec.quarantined),
                    "el": int(rec.training_eligible),
                    "syn": int(rec.is_synthetic),
                    "rjson": rec.model_dump_json(),
                    "ts": rec.created_at.isoformat(),
                },
            )
            return True

    def list_records(self, *, component: str | None = None) -> list[TrainingRecord]:
        with self._require().connect() as conn:
            if component is not None:
                rows = conn.execute(
                    text(
                        "SELECT record_json FROM training_records_v9 WHERE component = :c "
                        "ORDER BY created_at"
                    ),
                    {"c": component},
                ).fetchall()
            else:
                rows = conn.execute(
                    text("SELECT record_json FROM training_records_v9 ORDER BY created_at")
                ).fetchall()
            return [TrainingRecord.model_validate_json(str(r[0])) for r in rows]

    def save_review(self, review: AnnotationReview) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO annotation_reviews("
                    "review_id, record_id, status, reviewer, record_json, reviewed_at) "
                    "VALUES (:id, :rid, :st, :rev, :rjson, :ts)"
                ),
                {
                    "id": review.review_id,
                    "rid": review.record_id,
                    "st": str(review.status),
                    "rev": review.reviewer,
                    "rjson": review.model_dump_json(),
                    "ts": review.reviewed_at.isoformat(),
                },
            )

    def save_split_manifest(self, m: DatasetSplitManifest) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO dataset_split_manifests("
                    "manifest_sha256, component, dataset_version, record_json, created_at) "
                    "VALUES (:h, :c, :v, :rjson, :ts)"
                ),
                {
                    "h": m.manifest_sha256,
                    "c": str(m.component),
                    "v": m.dataset_version,
                    "rjson": m.model_dump_json(),
                    "ts": m.created_at.isoformat(),
                },
            )

    def save_manifest(self, m: DatasetManifest) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO dataset_manifests_v9("
                    "manifest_id, component, version, record_json, created_at) "
                    "VALUES (:id, :c, :v, :rjson, :ts)"
                ),
                {
                    "id": m.manifest_id,
                    "c": str(m.component),
                    "v": m.version,
                    "rjson": m.model_dump_json(),
                    "ts": m.created_at.isoformat(),
                },
            )


def export_records_jsonl(records: list[TrainingRecord], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r.model_dump(mode="json"), sort_keys=True) + "\n")
    return len(records)
