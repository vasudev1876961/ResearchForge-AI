"""Non-destructive SQLite v6.0.0 storage for optimization studies & trials (WP6.59)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError

from researchforge.core.errors import RecordNotFoundError, StorageError
from researchforge.core.models import utc_now
from researchforge.experiments.contracts import canonical_sha256
from researchforge.experiments.registries import get_dataset
from researchforge.optimization.contracts import (
    OptimizationApproval,
    OptimizationConstraint,
    OptimizationObjective,
    OptimizationStudy,
    OptimizationTrial,
    RouterTrainingRecord,
    StudyStatus,
    TrialBudget,
    TrialStatus,
)
from researchforge.optimization.spaces import get_search_space, validate_params_in_space
from researchforge.optimization.strategies import get_strategy

OPTIMIZATION_SCHEMA_VERSION = "6.0.0"

_OPT_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS optimization_studies (
        study_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        dataset_id TEXT NOT NULL,
        model_id TEXT NOT NULL,
        strategy_name TEXT NOT NULL,
        status TEXT NOT NULL,
        approval_granted INTEGER NOT NULL DEFAULT 0,
        study_sha256 TEXT NOT NULL,
        study_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS optimization_trials (
        trial_id TEXT PRIMARY KEY,
        study_id TEXT NOT NULL,
        trial_number INTEGER NOT NULL,
        params_sha256 TEXT NOT NULL,
        status TEXT NOT NULL,
        objective_value REAL,
        trial_json TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (study_id) REFERENCES optimization_studies(study_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS optimization_approvals (
        approval_id TEXT PRIMARY KEY,
        study_id TEXT NOT NULL,
        approval_sha256 TEXT NOT NULL,
        approval_json TEXT NOT NULL,
        approved_at TEXT NOT NULL,
        FOREIGN KEY (study_id) REFERENCES optimization_studies(study_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS router_training_records (
        record_id TEXT PRIMARY KEY,
        selected_strategy TEXT NOT NULL,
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


def prepare_optimization_study(
    *,
    name: str,
    dataset_id: str,
    model_id: str,
    strategy_name: str = "random_search",
    max_trials: int = 5,
    study_seed: int = 42,
    split_seed: int = 42,
    objective: OptimizationObjective | None = None,
    constraints: OptimizationConstraint | None = None,
) -> tuple[OptimizationStudy, list[OptimizationTrial]]:
    """Deterministically prepare a study & PENDING trial queue (does NOT execute)."""
    get_dataset(dataset_id)
    space = get_search_space(model_id)
    strategy = get_strategy(strategy_name)
    obj = objective or OptimizationObjective()
    con = constraints or OptimizationConstraint()
    budget = TrialBudget(max_trials=max_trials)

    candidates = strategy.suggest(space, seed=study_seed, n_trials=max_trials)
    for cand in candidates:
        errs = validate_params_in_space(space, cand)
        if errs:
            raise StorageError(f"Generated trial failed space validation: {'; '.join(errs)}")

    space_hash = space.space_sha256
    study_hash = canonical_sha256(
        {
            "name": name,
            "dataset_id": dataset_id,
            "model_id": model_id,
            "strategy_name": strategy.name,
            "space_sha256": space_hash,
            "max_trials": max_trials,
            "study_seed": study_seed,
            "split_seed": split_seed,
            "objective": obj.model_dump(mode="json"),
        }
    )
    study = OptimizationStudy(
        name=name,
        dataset_id=dataset_id,
        model_id=model_id,
        strategy_name=strategy.name,
        search_space=space,
        space_sha256=space_hash,
        objective=obj,
        budget=budget,
        constraints=con,
        study_seed=study_seed,
        split_seed=split_seed,
        status=StudyStatus.AWAITING_APPROVAL,
        study_sha256=study_hash,
    )
    trials = [
        OptimizationTrial(
            study_id=study.study_id,
            trial_number=i,
            params=cand,
            params_sha256=canonical_sha256(cand),
            status=TrialStatus.PENDING,
        )
        for i, cand in enumerate(candidates)
    ]
    return study, trials


class OptimizationStore:
    """Additive v6.0.0 optimization store preserving all Phase 1-5 records."""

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
                for ddl in _OPT_DDL:
                    conn.execute(text(ddl))
                conn.execute(
                    text(
                        "INSERT INTO schema_meta(key, value, updated_at) "
                        "VALUES ('schema_version', :ver, :ts) "
                        "ON CONFLICT(key) DO UPDATE SET value = :ver, updated_at = :ts"
                    ),
                    {"ver": OPTIMIZATION_SCHEMA_VERSION, "ts": utc_now().isoformat()},
                )
        except (OSError, SQLAlchemyError) as exc:
            raise StorageError(f"Optimization schema migration failed: {exc}") from exc

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def _require(self) -> Engine:
        if self._engine is None:
            raise StorageError("OptimizationStore is not initialized.")
        return self._engine

    def save_study(self, study: OptimizationStudy, trials: list[OptimizationTrial]) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO optimization_studies("
                    "study_id, name, dataset_id, model_id, strategy_name, status, "
                    "approval_granted, study_sha256, study_json, created_at) "
                    "VALUES (:sid, :name, :ds, :mid, :st, :status, :appr, :sha, :sjson, :ts)"
                ),
                {
                    "sid": study.study_id,
                    "name": study.name,
                    "ds": study.dataset_id,
                    "mid": study.model_id,
                    "st": study.strategy_name,
                    "status": str(study.status),
                    "appr": int(study.approval_granted),
                    "sha": study.study_sha256,
                    "sjson": study.model_dump_json(),
                    "ts": study.created_at.isoformat(),
                },
            )
            for t in trials:
                conn.execute(
                    text(
                        "INSERT OR REPLACE INTO optimization_trials("
                        "trial_id, study_id, trial_number, params_sha256, status, "
                        "objective_value, trial_json, updated_at) "
                        "VALUES (:tid, :sid, :num, :sha, :st, :obj, :tjson, :ts)"
                    ),
                    {
                        "tid": t.trial_id,
                        "sid": t.study_id,
                        "num": t.trial_number,
                        "sha": t.params_sha256,
                        "st": str(t.status),
                        "obj": t.objective_value,
                        "tjson": t.model_dump_json(),
                        "ts": t.updated_at.isoformat(),
                    },
                )

    def update_study(self, study: OptimizationStudy) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "UPDATE optimization_studies "
                    "SET status = :st, approval_granted = :appr, study_json = :sjson "
                    "WHERE study_id = :sid"
                ),
                {
                    "sid": study.study_id,
                    "st": str(study.status),
                    "appr": int(study.approval_granted),
                    "sjson": study.model_dump_json(),
                },
            )

    def get_study(self, study_id: str) -> OptimizationStudy:
        with self._require().connect() as conn:
            row = conn.execute(
                text("SELECT study_json FROM optimization_studies WHERE study_id = :sid"),
                {"sid": study_id},
            ).fetchone()
            if row is None:
                raise RecordNotFoundError(f"Optimization study not found: {study_id}")
            return OptimizationStudy.model_validate_json(str(row[0]))

    def list_trials(self, study_id: str) -> list[OptimizationTrial]:
        with self._require().connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT trial_json FROM optimization_trials WHERE study_id = :sid "
                    "ORDER BY trial_number"
                ),
                {"sid": study_id},
            ).fetchall()
            return [OptimizationTrial.model_validate_json(str(r[0])) for r in rows]

    def save_approval(self, approval: OptimizationApproval) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO optimization_approvals("
                    "approval_id, study_id, approval_sha256, approval_json, approved_at) "
                    "VALUES (:aid, :sid, :sha, :ajson, :ts)"
                ),
                {
                    "aid": approval.approval_id,
                    "sid": approval.study_id,
                    "sha": approval.approval_sha256,
                    "ajson": approval.model_dump_json(),
                    "ts": approval.approved_at.isoformat(),
                },
            )

    def save_router_record(self, rec: RouterTrainingRecord) -> None:
        with self._require().begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO router_training_records("
                    "record_id, selected_strategy, training_eligible, record_json, recorded_at) "
                    "VALUES (:rid, :st, :el, :rjson, :ts)"
                ),
                {
                    "rid": rec.record_id,
                    "st": rec.selected_strategy,
                    "el": int(rec.training_eligible),
                    "rjson": rec.model_dump_json(),
                    "ts": rec.recorded_at.isoformat(),
                },
            )
