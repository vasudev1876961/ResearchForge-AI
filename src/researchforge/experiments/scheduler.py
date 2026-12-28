"""Persistent synchronous sequential experiment scheduler (Gate C2).

Enforces `max_concurrency=1`, restart recovery, duplicate prevention, approval
verification, and clean partial-completion group statuses without requiring a
background daemon or external queue service.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from researchforge.core.errors import SecurityError
from researchforge.experiments.approvals import ExperimentGroupApproval
from researchforge.experiments.contracts import (
    ExperimentGroup,
    ExperimentRunRecord,
    ExperimentStatus,
)
from researchforge.experiments.runner import ExperimentRunner
from researchforge.experiments.storage import ExperimentStore

ELIGIBLE_RUN_STATUSES: frozenset[ExperimentStatus] = frozenset(
    {
        ExperimentStatus.AWAITING_APPROVAL,
        ExperimentStatus.APPROVED,
        ExperimentStatus.QUEUED,
    }
)


@dataclass(frozen=True, slots=True)
class ScheduleResult:
    group_id: str
    group_status: ExperimentStatus
    executed_count: int
    completed_count: int
    failed_count: int
    skipped_count: int
    run_dirs: dict[str, Path]


class SequentialScheduler:
    """Synchronous max_concurrency=1 scheduler backed by SQLite ExperimentStore."""

    def __init__(self, *, store: ExperimentStore, runner: ExperimentRunner) -> None:
        self._store = store
        self._runner = runner

    def discover_pending_runs(self, group_id: str) -> list[ExperimentRunRecord]:
        """Return runs eligible for execution, excluding already-finished/consumed runs."""
        runs = self._store.list_group_runs(group_id)
        return [r for r in runs if r.status in ELIGIBLE_RUN_STATUSES]

    def run_group(
        self,
        *,
        group_id: str,
        approval: ExperimentGroupApproval,
        run_tag: str = "benchmark",
        limit: int | None = None,
    ) -> ScheduleResult:
        """Execute pending runs sequentially with fail-closed approval checks."""
        group: ExperimentGroup = self._store.get_group(group_id)
        if not group.approval_granted:
            raise SecurityError(f"Experiment group {group_id} is not marked approved.")

        pending = self.discover_pending_runs(group_id)
        if limit is not None:
            pending = pending[:limit]

        executed = 0
        run_dirs: dict[str, Path] = {}
        for run in pending:
            updated, rdir = self._runner.run_single(
                group=group,
                run=run,
                approval=approval,
                run_tag=run_tag,
            )
            executed += 1
            run_dirs[updated.run_id] = rdir

        # Recompute final group state across ALL runs in DB (handles restart/resume cleanly)
        all_runs = self._store.list_group_runs(group_id)
        completed = sum(1 for r in all_runs if r.status == ExperimentStatus.COMPLETED)
        failed = sum(
            1
            for r in all_runs
            if r.status
            in {
                ExperimentStatus.FAILED,
                ExperimentStatus.TIMED_OUT,
                ExperimentStatus.RESOURCE_EXCEEDED,
                ExperimentStatus.VERIFICATION_FAILED,
            }
        )
        skipped = sum(1 for r in all_runs if r.status in ELIGIBLE_RUN_STATUSES)

        if completed == len(all_runs) and all_runs:
            g_status = ExperimentStatus.COMPLETED
        elif completed > 0 and (failed > 0 or skipped > 0):
            g_status = ExperimentStatus.PARTIALLY_COMPLETED
        elif failed > 0 and completed == 0:
            g_status = ExperimentStatus.FAILED
        else:
            g_status = group.status

        self._store.update_group(group.model_copy(update={"status": g_status}))
        return ScheduleResult(
            group_id=group_id,
            group_status=g_status,
            executed_count=executed,
            completed_count=completed,
            failed_count=failed,
            skipped_count=skipped,
            run_dirs=run_dirs,
        )
