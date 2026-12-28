"""Non-destructive SQLite migration (4.0.0 -> 5.0.0) for experiment management."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError

from researchforge.core.errors import RecordNotFoundError, StorageError
from researchforge.core.models import utc_now
from researchforge.experiments.approvals import ExperimentGroupApproval
from researchforge.experiments.contracts import (
    ExperimentGroup,
    ExperimentRunRecord,
    ExperimentStatus,
)
from researchforge.experiments.lifecycle import validate_experiment_transition

EXPERIMENTS_SCHEMA_VERSION = "5.0.0"

_PHASE5_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS experiment_groups (
        group_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        objective TEXT NOT NULL DEFAULT '',
        total_runs INTEGER NOT NULL,
        status TEXT NOT NULL,
        approval_granted INTEGER NOT NULL DEFAULT 0,
        group_sha256 TEXT NOT NULL,
        group_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS experiment_runs_v5 (
        run_id TEXT PRIMARY KEY,
        group_id TEXT,
        dataset_id TEXT NOT NULL,
        model_id TEXT NOT NULL,
        seed INTEGER NOT NULL,
        config_sha256 TEXT NOT NULL,
        status TEXT NOT NULL,
        is_mock INTEGER NOT NULL DEFAULT 0,
        run_json TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (group_id) REFERENCES experiment_groups(group_id) ON DELETE SET NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS experiment_transitions_v5 (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT NOT NULL,
        from_state TEXT NOT NULL,
        to_state TEXT NOT NULL,
        reason TEXT,
        occurred_at TEXT NOT NULL,
        FOREIGN KEY (run_id) REFERENCES experiment_runs_v5(run_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS experiment_group_approvals (
        approval_id TEXT PRIMARY KEY,
        group_id TEXT NOT NULL,
        approval_sha256 TEXT NOT NULL,
        approval_json TEXT NOT NULL,
        approved_at TEXT NOT NULL,
        FOREIGN KEY (group_id) REFERENCES experiment_groups(group_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS experiment_approval_consumptions (
        approval_id TEXT NOT NULL,
        run_id TEXT NOT NULL,
        consumed_at TEXT NOT NULL,
        PRIMARY KEY (approval_id, run_id)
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


class ExperimentStore:
    """Additive v5.0.0 experiment store preserving all Phase 1-4 records."""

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
                for ddl in _PHASE5_DDL:
                    conn.execute(text(ddl))
                conn.execute(
                    text(
                        "INSERT INTO schema_meta(key, value, updated_at) "
                        "VALUES ('schema_version', :ver, :ts) "
                        "ON CONFLICT(key) DO UPDATE SET value = :ver, updated_at = :ts"
                    ),
                    {"ver": EXPERIMENTS_SCHEMA_VERSION, "ts": utc_now().isoformat()},
                )
        except (OSError, SQLAlchemyError) as exc:
            raise StorageError(f"Experiment schema migration failed: {exc}") from exc

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def _require(self) -> Engine:
        if self._engine is None:
            raise StorageError("ExperimentStore is not initialized.")
        return self._engine

    def get_schema_version(self) -> str:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT value FROM schema_meta WHERE key = 'schema_version'")
            ).fetchone()
            return str(row[0]) if row else "unknown"

    def save_group(self, group: ExperimentGroup, runs: list[ExperimentRunRecord]) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO experiment_groups("
                    "group_id, name, objective, total_runs, status, approval_granted, "
                    "group_sha256, group_json, created_at) "
                    "VALUES (:gid, :name, :obj, :total, :st, :appr, :sha, :gjson, :cat)"
                ),
                {
                    "gid": group.group_id,
                    "name": group.name,
                    "obj": group.objective,
                    "total": group.total_runs,
                    "st": str(group.status),
                    "appr": int(group.approval_granted),
                    "sha": group.group_sha256,
                    "gjson": group.model_dump_json(),
                    "cat": group.created_at.isoformat(),
                },
            )
            for run in runs:
                conn.execute(
                    text(
                        "INSERT OR REPLACE INTO experiment_runs_v5("
                        "run_id, group_id, dataset_id, model_id, seed, config_sha256, "
                        "status, is_mock, run_json, updated_at) "
                        "VALUES (:rid, :gid, :ds, :mid, :seed, :sha, :st, :mock, :rjson, :uat)"
                    ),
                    {
                        "rid": run.run_id,
                        "gid": run.group_id,
                        "ds": run.config.dataset_id,
                        "mid": run.config.model_id,
                        "seed": run.config.seed,
                        "sha": run.config_sha256,
                        "st": str(run.status),
                        "mock": int(run.is_mock),
                        "rjson": run.model_dump_json(),
                        "uat": run.updated_at.isoformat(),
                    },
                )

    def get_group(self, group_id: str) -> ExperimentGroup:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT group_json FROM experiment_groups WHERE group_id = :gid"),
                {"gid": group_id},
            ).fetchone()
            if row is None:
                raise RecordNotFoundError(f"Experiment group not found: {group_id}")
            return ExperimentGroup.model_validate_json(str(row[0]))

    def list_groups(self) -> list[ExperimentGroup]:
        with self._require().connect() as conn:
            rows = conn.execute(
                text("SELECT group_json FROM experiment_groups ORDER BY created_at DESC")
            ).fetchall()
            return [ExperimentGroup.model_validate_json(str(r[0])) for r in rows]

    def list_group_runs(self, group_id: str) -> list[ExperimentRunRecord]:
        with self._require().connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT run_json FROM experiment_runs_v5 WHERE group_id = :gid "
                    "ORDER BY dataset_id, model_id, seed"
                ),
                {"gid": group_id},
            ).fetchall()
            return [ExperimentRunRecord.model_validate_json(str(r[0])) for r in rows]

    def record_transition(
        self,
        run_id: str,
        from_state: ExperimentStatus,
        to_state: ExperimentStatus,
        reason: str = "",
    ) -> None:
        validate_experiment_transition(from_state, to_state)
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO experiment_transitions_v5("
                    "run_id, from_state, to_state, reason, occurred_at) "
                    "VALUES (:rid, :f, :t, :r, :ts)"
                ),
                {
                    "rid": run_id,
                    "f": str(from_state),
                    "t": str(to_state),
                    "r": reason,
                    "ts": utc_now().isoformat(),
                },
            )

    def update_group(self, group: ExperimentGroup) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "UPDATE experiment_groups "
                    "SET status = :st, approval_granted = :appr, group_json = :gjson "
                    "WHERE group_id = :gid"
                ),
                {
                    "gid": group.group_id,
                    "st": str(group.status),
                    "appr": int(group.approval_granted),
                    "gjson": group.model_dump_json(),
                },
            )

    def update_run(self, run: ExperimentRunRecord) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "UPDATE experiment_runs_v5 "
                    "SET status = :st, is_mock = :mock, run_json = :rjson, updated_at = :uat "
                    "WHERE run_id = :rid"
                ),
                {
                    "rid": run.run_id,
                    "st": str(run.status),
                    "mock": int(run.is_mock),
                    "rjson": run.model_dump_json(),
                    "uat": run.updated_at.isoformat(),
                },
            )

    def get_run(self, run_id: str) -> ExperimentRunRecord:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT run_json FROM experiment_runs_v5 WHERE run_id = :rid"),
                {"rid": run_id},
            ).fetchone()
            if row is None:
                raise RecordNotFoundError(f"Experiment run not found: {run_id}")
            return ExperimentRunRecord.model_validate_json(str(row[0]))

    def list_transitions(self, run_id: str) -> list[dict[str, str]]:
        with self._require().connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT from_state, to_state, reason, occurred_at "
                    "FROM experiment_transitions_v5 WHERE run_id = :rid ORDER BY id"
                ),
                {"rid": run_id},
            ).fetchall()
            return [
                {
                    "from_state": str(r[0]),
                    "to_state": str(r[1]),
                    "reason": str(r[2] or ""),
                    "occurred_at": str(r[3]),
                }
                for r in rows
            ]

    def save_group_approval(self, approval: ExperimentGroupApproval) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO experiment_group_approvals("
                    "approval_id, group_id, approval_sha256, approval_json, approved_at) "
                    "VALUES (:aid, :gid, :sha, :ajson, :ts)"
                ),
                {
                    "aid": approval.approval_id,
                    "gid": approval.group_id,
                    "sha": approval.approval_sha256,
                    "ajson": approval.model_dump_json(),
                    "ts": approval.approved_at.isoformat(),
                },
            )

    def get_group_approval(self, group_id: str) -> ExperimentGroupApproval:
        with self._require().connect() as conn:
            row = conn.execute(
                text(
                    "SELECT approval_json FROM experiment_group_approvals "
                    "WHERE group_id = :gid ORDER BY approved_at DESC LIMIT 1"
                ),
                {"gid": group_id},
            ).fetchone()
            if row is None:
                raise RecordNotFoundError(f"No approval found for group: {group_id}")
            return ExperimentGroupApproval.model_validate_json(str(row[0]))

    def record_approval_consumption(self, approval_id: str, run_id: str) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO experiment_approval_consumptions("
                    "approval_id, run_id, consumed_at) VALUES (:aid, :rid, :ts)"
                ),
                {"aid": approval_id, "rid": run_id, "ts": utc_now().isoformat()},
            )

    def list_consumed_run_ids(self, approval_id: str) -> set[str]:
        with self._require().connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT run_id FROM experiment_approval_consumptions WHERE approval_id = :aid"
                ),
                {"aid": approval_id},
            ).fetchall()
            return {str(r[0]) for r in rows}
