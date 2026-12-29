"""Non-destructive SQLite v8.0.0 persistent research memory store with FTS5 (WP8.69-WP8.71)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError

from researchforge.core.errors import RecordNotFoundError, StorageError
from researchforge.core.models import utc_now
from researchforge.memory.contracts import (
    MemoryConflict,
    MemoryFeedback,
    MemoryRecord,
    MemoryRetrievalTrace,
    MemoryStatus,
    ProjectSnapshot,
    ReproducibilityManifest,
)
from researchforge.memory.lifecycle import validate_memory_transition

MEMORY_SCHEMA_VERSION = "8.0.0"

_MEMORY_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS memory_records (
        memory_id TEXT PRIMARY KEY,
        memory_type TEXT NOT NULL,
        scope TEXT NOT NULL,
        project_id TEXT NOT NULL,
        status TEXT NOT NULL,
        content_sha256 TEXT NOT NULL UNIQUE,
        source_id TEXT NOT NULL,
        dataset_id TEXT,
        model_id TEXT,
        failure_signature TEXT,
        is_synthetic INTEGER NOT NULL DEFAULT 0,
        record_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_mem_proj ON memory_records(project_id)",
    "CREATE INDEX IF NOT EXISTS idx_mem_type ON memory_records(memory_type)",
    "CREATE INDEX IF NOT EXISTS idx_mem_sig ON memory_records(failure_signature)",
    """
    CREATE TABLE IF NOT EXISTS memory_conflicts (
        conflict_id TEXT PRIMARY KEY,
        memory_a_id TEXT NOT NULL,
        memory_b_id TEXT NOT NULL,
        same_context INTEGER NOT NULL,
        record_json TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS memory_retrieval_traces (
        query_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        record_json TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS memory_feedback (
        feedback_id TEXT PRIMARY KEY,
        memory_id TEXT NOT NULL,
        used INTEGER NOT NULL,
        record_json TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS memory_snapshots (
        snapshot_id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        manifest_sha256 TEXT NOT NULL,
        record_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS reproducibility_manifests (
        manifest_id TEXT PRIMARY KEY,
        source_run_id TEXT NOT NULL,
        dataset_id TEXT NOT NULL,
        model_id TEXT NOT NULL,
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


class MemoryStore:
    """Additive v8.0.0 store with idempotent ingestion & FTS5 fallback."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._engine: Engine | None = None
        self._fts_available = False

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
                for ddl in _MEMORY_DDL:
                    conn.execute(text(ddl))
                try:
                    conn.execute(
                        text(
                            "CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts "
                            "USING fts5(memory_id UNINDEXED, title, content)"
                        )
                    )
                    self._fts_available = True
                except SQLAlchemyError:
                    self._fts_available = False
                conn.execute(
                    text(
                        "INSERT INTO schema_meta(key, value, updated_at) "
                        "VALUES ('schema_version', :ver, :ts) "
                        "ON CONFLICT(key) DO UPDATE SET value = :ver, updated_at = :ts"
                    ),
                    {"ver": MEMORY_SCHEMA_VERSION, "ts": utc_now().isoformat()},
                )
        except (OSError, SQLAlchemyError) as exc:
            raise StorageError(f"Memory schema migration failed: {exc}") from exc

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def _require(self) -> Engine:
        if self._engine is None:
            raise StorageError("MemoryStore is not initialized.")
        return self._engine

    def get_schema_version(self) -> str:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT value FROM schema_meta WHERE key = 'schema_version'")
            ).fetchone()
            return str(row[0]) if row else "unknown"

    def ingest(self, record: MemoryRecord) -> tuple[MemoryRecord, bool]:
        """Idempotent admission: returns `(record, created)` (False if exact hash existed)."""
        with self._require().begin() as conn:
            existing = conn.execute(
                text("SELECT record_json FROM memory_records WHERE content_sha256 = :h"),
                {"h": record.content_sha256},
            ).fetchone()
            if existing is not None:
                return MemoryRecord.model_validate_json(str(existing[0])), False
            conn.execute(
                text(
                    "INSERT INTO memory_records("
                    "memory_id, memory_type, scope, project_id, status, content_sha256, "
                    "source_id, dataset_id, model_id, failure_signature, is_synthetic, "
                    "record_json, created_at, updated_at) "
                    "VALUES (:mid, :mt, :sc, :pid, :st, :h, :sid, :ds, :mod, :fs, :syn, "
                    ":rjson, :cat, :uat)"
                ),
                {
                    "mid": record.memory_id,
                    "mt": str(record.memory_type),
                    "sc": str(record.scope),
                    "pid": record.project_id,
                    "st": str(record.status),
                    "h": record.content_sha256,
                    "sid": record.provenance.source_id,
                    "ds": record.dataset_id,
                    "mod": record.model_id,
                    "fs": record.failure_signature,
                    "syn": int(record.provenance.is_synthetic),
                    "rjson": record.model_dump_json(),
                    "cat": record.created_at.isoformat(),
                    "uat": record.updated_at.isoformat(),
                },
            )
            if self._fts_available:
                conn.execute(
                    text("INSERT INTO memory_fts(memory_id, title, content) VALUES (:mid, :t, :c)"),
                    {"mid": record.memory_id, "t": record.title, "c": record.content},
                )
            return record, True

    def get(self, memory_id: str) -> MemoryRecord:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT record_json FROM memory_records WHERE memory_id = :mid"),
                {"mid": memory_id},
            ).fetchone()
            if row is None:
                raise RecordNotFoundError(f"Memory record not found: {memory_id}")
            return MemoryRecord.model_validate_json(str(row[0]))

    def list_all(self, *, project_id: str | None = None) -> list[MemoryRecord]:
        with self._require().connect() as conn:
            if project_id is not None:
                rows = conn.execute(
                    text(
                        "SELECT record_json FROM memory_records WHERE project_id = :pid "
                        "ORDER BY created_at DESC"
                    ),
                    {"pid": project_id},
                ).fetchall()
            else:
                rows = conn.execute(
                    text("SELECT record_json FROM memory_records ORDER BY created_at DESC")
                ).fetchall()
            return [MemoryRecord.model_validate_json(str(r[0])) for r in rows]

    def transition_status(self, memory_id: str, new_status: MemoryStatus) -> MemoryRecord:
        rec = self.get(memory_id)
        validate_memory_transition(rec.status, new_status)
        updated = rec.model_copy(update={"status": new_status, "updated_at": utc_now()})
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "UPDATE memory_records "
                    "SET status = :st, record_json = :rjson, updated_at = :uat "
                    "WHERE memory_id = :mid"
                ),
                {
                    "mid": memory_id,
                    "st": str(new_status),
                    "rjson": updated.model_dump_json(),
                    "uat": updated.updated_at.isoformat(),
                },
            )
        return updated

    def save_conflict(self, conflict: MemoryConflict) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO memory_conflicts("
                    "conflict_id, memory_a_id, memory_b_id, same_context, "
                    "record_json, recorded_at) "
                    "VALUES (:id, :a, :b, :sc, :rjson, :ts)"
                ),
                {
                    "id": conflict.conflict_id,
                    "a": conflict.memory_a_id,
                    "b": conflict.memory_b_id,
                    "sc": int(conflict.same_context),
                    "rjson": conflict.model_dump_json(),
                    "ts": conflict.recorded_at.isoformat(),
                },
            )

    def save_trace(self, trace: MemoryRetrievalTrace) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO memory_retrieval_traces("
                    "query_id, project_id, record_json, recorded_at) "
                    "VALUES (:qid, :pid, :rjson, :ts)"
                ),
                {
                    "qid": trace.query_id,
                    "pid": trace.project_id,
                    "rjson": trace.model_dump_json(),
                    "ts": trace.recorded_at.isoformat(),
                },
            )

    def save_feedback(self, fb: MemoryFeedback) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO memory_feedback("
                    "feedback_id, memory_id, used, record_json, recorded_at) "
                    "VALUES (:fid, :mid, :u, :rjson, :ts)"
                ),
                {
                    "fid": fb.feedback_id,
                    "mid": fb.memory_id,
                    "u": int(fb.used),
                    "rjson": fb.model_dump_json(),
                    "ts": fb.recorded_at.isoformat(),
                },
            )

    def save_snapshot(self, snap: ProjectSnapshot) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO memory_snapshots("
                    "snapshot_id, project_id, manifest_sha256, record_json, created_at) "
                    "VALUES (:sid, :pid, :sha, :rjson, :ts)"
                ),
                {
                    "sid": snap.snapshot_id,
                    "pid": snap.project_id,
                    "sha": snap.manifest_sha256,
                    "rjson": snap.model_dump_json(),
                    "ts": snap.created_at.isoformat(),
                },
            )

    def list_snapshots(self) -> list[ProjectSnapshot]:
        with self._require().connect() as conn:
            rows = conn.execute(
                text("SELECT record_json FROM memory_snapshots ORDER BY created_at DESC")
            ).fetchall()
            return [ProjectSnapshot.model_validate_json(str(r[0])) for r in rows]

    def save_repro_manifest(self, m: ReproducibilityManifest) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO reproducibility_manifests("
                    "manifest_id, source_run_id, dataset_id, model_id, record_json, created_at) "
                    "VALUES (:mid, :rid, :ds, :mod, :rjson, :ts)"
                ),
                {
                    "mid": m.manifest_id,
                    "rid": m.source_run_id,
                    "ds": m.dataset_id,
                    "mod": m.model_id,
                    "rjson": m.model_dump_json(),
                    "ts": m.created_at.isoformat(),
                },
            )

    def list_repro_manifests(self) -> list[ReproducibilityManifest]:
        with self._require().connect() as conn:
            rows = conn.execute(
                text("SELECT record_json FROM reproducibility_manifests ORDER BY created_at DESC")
            ).fetchall()
            return [ReproducibilityManifest.model_validate_json(str(r[0])) for r in rows]
