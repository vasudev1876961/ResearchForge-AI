"""Immutable append-only SQLite annotation storage & QC metrics (Phase 10.2.5)."""

from __future__ import annotations

import collections
import re
import sqlite3
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event, text

from researchforge.annotation.contracts import AnnotationLabel, AnnotationRecord, ReviewStatus
from researchforge.core.errors import StorageError, ValidationError
from researchforge.core.models import utc_now

ANNOTATION_SCHEMA_VERSION = "11.0.0"

_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS annotation_revisions (
        annotation_id TEXT PRIMARY KEY,
        dataset_version TEXT NOT NULL,
        record_id TEXT NOT NULL,
        claim_id TEXT NOT NULL,
        document_id TEXT NOT NULL,
        reviewer_id TEXT NOT NULL,
        assigned_label TEXT NOT NULL,
        review_status TEXT NOT NULL,
        revision_number INTEGER NOT NULL,
        record_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_ann_rec ON annotation_revisions(record_id, revision_number)",
    "CREATE INDEX IF NOT EXISTS idx_ann_rev ON annotation_revisions(reviewer_id)",
)


def split_abstract_sentences(abstract_text: str) -> list[str]:
    """Deterministically split an abstract into numbered sentences."""
    clean = abstract_text.strip()
    if not clean:
        return []
    return [s.strip() for s in _SENT_SPLIT_RE.split(clean) if s.strip()]


def validate_annotation(record: AnnotationRecord, *, n_sentences: int) -> None:
    """Enforce rationale & evidence sentence rules for SUPPORTED/CONTRADICTED."""
    for idx in record.selected_sentence_ids:
        if idx < 0 or idx >= n_sentences:
            raise ValidationError(
                f"Invalid evidence sentence index {idx} (document has {n_sentences} sentences)."
            )
    if record.assigned_label in (AnnotationLabel.SUPPORTED, AnnotationLabel.CONTRADICTED):
        if not record.selected_sentence_ids:
            raise ValidationError(
                f"{record.assigned_label} requires at least one selected evidence sentence."
            )
        if not record.rationale.strip():
            raise ValidationError(f"{record.assigned_label} requires a reviewer rationale.")


def compute_cohens_kappa(labels_a: list[str], labels_b: list[str]) -> float | None:
    """Compute Cohen's kappa strictly when ≥2 independent overlapping judgments exist."""
    if not labels_a or len(labels_a) != len(labels_b):
        return None
    n = len(labels_a)
    po = sum(1 for a, b in zip(labels_a, labels_b, strict=True) if a == b) / n
    ca = collections.Counter(labels_a)
    cb = collections.Counter(labels_b)
    pe = sum((ca[k] / n) * (cb[k] / n) for k in set(ca) | set(cb))
    if pe >= 1.0:
        return None
    return round((po - pe) / (1.0 - pe), 6)


def _configure_pragmas(dbapi_connection: object, _conn_record: object) -> None:
    if isinstance(dbapi_connection, sqlite3.Connection):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA busy_timeout=5000;")
        cur.close()


class AnnotationStore:
    """Append-only revisioned annotation store preserving all Phase 1-10 tables."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._engine: Engine | None = None

    def initialize(self) -> None:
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
                    "VALUES ('annotation_schema_version', :ver, :ts) "
                    "ON CONFLICT(key) DO UPDATE SET value = :ver, updated_at = :ts"
                ),
                {"ver": ANNOTATION_SCHEMA_VERSION, "ts": utc_now().isoformat()},
            )

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def _require(self) -> Engine:
        if self._engine is None:
            raise StorageError("AnnotationStore is not initialized.")
        return self._engine

    def save_revision(self, rec: AnnotationRecord, *, n_sentences: int) -> AnnotationRecord:
        validate_annotation(rec, n_sentences=n_sentences)
        with self._require().begin() as conn:
            row = conn.execute(
                text(
                    "SELECT COALESCE(MAX(revision_number), 0) "
                    "FROM annotation_revisions WHERE record_id = :rid"
                ),
                {"rid": rec.record_id},
            ).fetchone()
            next_rev = int(row[0]) + 1 if row else 1
            status = ReviewStatus.REVIEWED
            if rec.assigned_label == AnnotationLabel.SKIP:
                status = ReviewStatus.SKIPPED
            elif rec.assigned_label == AnnotationLabel.NEEDS_EXPERT_REVIEW:
                status = ReviewStatus.EXPERT_REVIEW
            elif rec.assigned_label == AnnotationLabel.AMBIGUOUS:
                status = ReviewStatus.FLAGGED
            saved = rec.model_copy(
                update={
                    "revision_number": next_rev,
                    "review_status": status,
                    "updated_at": utc_now(),
                }
            )
            conn.execute(
                text(
                    "INSERT INTO annotation_revisions("
                    "annotation_id, dataset_version, record_id, claim_id, document_id, "
                    "reviewer_id, assigned_label, review_status, revision_number, "
                    "record_json, created_at) "
                    "VALUES (:aid, :dv, :rid, :cid, :did, :rev, :lbl, :st, :rn, :rj, :ts)"
                ),
                {
                    "aid": saved.annotation_id,
                    "dv": saved.dataset_version,
                    "rid": saved.record_id,
                    "cid": saved.claim_id,
                    "did": saved.document_id,
                    "rev": saved.reviewer_id,
                    "lbl": str(saved.assigned_label),
                    "st": str(saved.review_status),
                    "rn": saved.revision_number,
                    "rj": saved.model_dump_json(),
                    "ts": saved.created_at.isoformat(),
                },
            )
            return saved

    def list_latest_by_record(self) -> dict[str, AnnotationRecord]:
        with self._require().connect() as conn:
            rows = conn.execute(
                text("SELECT record_json FROM annotation_revisions ORDER BY revision_number ASC")
            ).fetchall()
        latest: dict[str, AnnotationRecord] = {}
        for r in rows:
            rec = AnnotationRecord.model_validate_json(str(r[0]))
            latest[rec.record_id] = rec
        return latest

    def history_for_record(self, record_id: str) -> list[AnnotationRecord]:
        with self._require().connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT record_json FROM annotation_revisions "
                    "WHERE record_id = :rid ORDER BY revision_number DESC"
                ),
                {"rid": record_id},
            ).fetchall()
        return [AnnotationRecord.model_validate_json(str(r[0])) for r in rows]

    def summary_stats(self, *, total_queue: int) -> dict[str, Any]:
        latest = self.list_latest_by_record()
        lbl_counts = collections.Counter(str(r.assigned_label) for r in latest.values())
        durations = [
            r.review_duration_seconds for r in latest.values() if r.review_duration_seconds > 0
        ]
        avg_sec = (sum(durations) / len(durations)) if durations else None
        remaining = max(total_queue - len(latest), 0)
        return {
            "total_queue": total_queue,
            "reviewed_count": len(latest),
            "remaining_count": remaining,
            "completion_pct": round((len(latest) / total_queue) * 100.0, 2) if total_queue else 0.0,
            "label_counts": dict(sorted(lbl_counts.items())),
            "mean_review_seconds": round(avg_sec, 2) if avg_sec is not None else None,
            "estimated_remaining_minutes": (
                round((remaining * avg_sec) / 60.0, 1) if avg_sec is not None else None
            ),
            "reviewer_count": len({r.reviewer_id for r in latest.values()}),
            "inter_reviewer_kappa": None,
        }
