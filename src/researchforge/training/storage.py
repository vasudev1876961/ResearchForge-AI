"""Non-destructive SQLite v10.0.0 model registry store (Phase 10.0)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError

from researchforge.core.errors import StorageError
from researchforge.core.models import utc_now
from researchforge.training.contracts import ModelRegistryEntry, TrainingLifecycleState

TRAINING_SCHEMA_VERSION = "10.0.0"

_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS model_registry_entries (
        model_id TEXT PRIMARY KEY,
        component TEXT NOT NULL,
        model_family TEXT NOT NULL,
        version TEXT NOT NULL,
        artifact_sha256 TEXT NOT NULL,
        status TEXT NOT NULL,
        is_promoted INTEGER NOT NULL DEFAULT 0,
        record_json TEXT NOT NULL,
        registered_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_mr_comp ON model_registry_entries(component)",
)


def _configure_pragmas(dbapi_connection: object, _conn_record: object) -> None:
    if isinstance(dbapi_connection, sqlite3.Connection):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA busy_timeout=5000;")
        cur.close()


class ModelRegistryStore:
    """Additive v10.0.0 model registry preserving all Phase 1-9.2 records."""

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
                for ddl in _DDL:
                    conn.execute(text(ddl))
                conn.execute(
                    text(
                        "INSERT INTO schema_meta(key, value, updated_at) "
                        "VALUES ('schema_version', :ver, :ts) "
                        "ON CONFLICT(key) DO UPDATE SET value = :ver, updated_at = :ts"
                    ),
                    {"ver": TRAINING_SCHEMA_VERSION, "ts": utc_now().isoformat()},
                )
        except (OSError, SQLAlchemyError) as exc:
            raise StorageError(f"Model registry migration failed: {exc}") from exc

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def _require(self) -> Engine:
        if self._engine is None:
            raise StorageError("ModelRegistryStore is not initialized.")
        return self._engine

    def get_schema_version(self) -> str:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT value FROM schema_meta WHERE key = 'schema_version'")
            ).fetchone()
            return str(row[0]) if row else "unknown"

    def register(self, entry: ModelRegistryEntry) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO model_registry_entries("
                    "model_id, component, model_family, version, artifact_sha256, "
                    "status, is_promoted, record_json, registered_at) "
                    "VALUES (:mid, :comp, :fam, :ver, :sha, :st, :prom, :rjson, :ts)"
                ),
                {
                    "mid": entry.model_id,
                    "comp": entry.component,
                    "fam": entry.model_family,
                    "ver": entry.version,
                    "sha": entry.artifact_sha256,
                    "st": str(entry.status),
                    "prom": int(entry.is_promoted),
                    "rjson": entry.model_dump_json(),
                    "ts": entry.registered_at.isoformat(),
                },
            )

    def list_models(self, *, component: str | None = None) -> list[ModelRegistryEntry]:
        with self._require().connect() as conn:
            if component is not None:
                rows = conn.execute(
                    text(
                        "SELECT record_json FROM model_registry_entries WHERE component = :c "
                        "ORDER BY registered_at DESC"
                    ),
                    {"c": component},
                ).fetchall()
            else:
                rows = conn.execute(
                    text(
                        "SELECT record_json FROM model_registry_entries ORDER BY registered_at DESC"
                    )
                ).fetchall()
            return [ModelRegistryEntry.model_validate_json(str(r[0])) for r in rows]

    def rollback_to_fallback(self, component: str) -> None:
        """Demote all promoted entries for a component to restore deterministic fallback."""
        for entry in self.list_models(component=component):
            if entry.is_promoted:
                demoted = entry.model_copy(
                    update={"is_promoted": False, "status": TrainingLifecycleState.ARCHIVED}
                )
                self.register(demoted)
