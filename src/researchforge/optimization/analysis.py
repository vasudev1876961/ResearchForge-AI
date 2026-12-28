"""Best-trial selection, deterministic tie-breaking, approvals & Pareto analysis."""

from __future__ import annotations

from datetime import timedelta

from researchforge.core.errors import SecurityError
from researchforge.core.models import utc_now
from researchforge.experiments.approvals import APPROVED_IMAGE_ID
from researchforge.experiments.contracts import canonical_sha256
from researchforge.optimization.contracts import (
    OptimizationApproval,
    OptimizationDirection,
    OptimizationObjective,
    OptimizationResult,
    OptimizationStudy,
    OptimizationTrial,
    ParetoPoint,
    TrialStatus,
)


def create_optimization_approval(
    study: OptimizationStudy,
    *,
    approved_by: str,
    image_id: str = APPROVED_IMAGE_ID,
    ttl_hours: int = 24,
) -> OptimizationApproval:
    """Create bounded authorization for dynamic trials within an approved search space."""
    now = utc_now()
    exp = now + timedelta(hours=ttl_hours)
    body = {
        "study_id": study.study_id,
        "study_sha256": study.study_sha256,
        "space_sha256": study.space_sha256,
        "dataset_id": study.dataset_id,
        "model_id": study.model_id,
        "strategy_name": study.strategy_name,
        "max_trials": study.budget.max_trials,
        "image_id": image_id,
        "network_disabled": True,
        "approved_by": approved_by,
        "approved_at": now.isoformat(),
        "expires_at": exp.isoformat(),
    }
    return OptimizationApproval(
        study_id=study.study_id,
        study_sha256=study.study_sha256,
        space_sha256=study.space_sha256,
        dataset_id=study.dataset_id,
        model_id=study.model_id,
        strategy_name=study.strategy_name,
        max_trials=study.budget.max_trials,
        image_id=image_id,
        approved_by=approved_by,
        approved_at=now,
        expires_at=exp,
        approval_sha256=canonical_sha256(body),
    )


def verify_optimization_approval(
    approval: OptimizationApproval,
    study: OptimizationStudy,
    *,
    executed_trials: int,
    current_image_id: str = APPROVED_IMAGE_ID,
) -> None:
    if utc_now() > approval.expires_at:
        raise SecurityError(f"Optimization approval {approval.approval_id} has expired.")
    if approval.study_id != study.study_id or approval.study_sha256 != study.study_sha256:
        raise SecurityError("Optimization approval does not match study hash.")
    if approval.space_sha256 != study.space_sha256:
        raise SecurityError("Search space changed since approval.")
    if approval.image_id != current_image_id:
        raise SecurityError("Sandbox image changed since approval.")
    if not approval.network_disabled:
        raise SecurityError("Network-enabled optimization approval rejected.")
    if executed_trials >= approval.max_trials:
        raise SecurityError(
            f"Optimization trial budget exhausted ({executed_trials}/{approval.max_trials})."
        )


def select_best_trial(
    study_id: str,
    trials: list[OptimizationTrial],
    objective: OptimizationObjective,
) -> OptimizationResult:
    """Select the best feasible completed trial using validation objective & deterministic ties.

    Tie-breaking order:
    1. Better validation objective value
    2. Lower training duration (when measured)
    3. Lower trial number
    """
    n_completed = sum(1 for t in trials if t.status == TrialStatus.COMPLETED)
    n_failed = sum(1 for t in trials if t.status == TrialStatus.FAILED)
    n_infeasible = sum(1 for t in trials if not t.feasible or t.status == TrialStatus.INFEASIBLE)

    eligible = [
        t
        for t in trials
        if t.status == TrialStatus.COMPLETED and t.feasible and t.objective_value is not None
    ]
    if not eligible:
        return OptimizationResult(
            study_id=study_id,
            n_completed=n_completed,
            n_failed=n_failed,
            n_infeasible=n_infeasible,
            selection_partition=objective.evaluation_partition,
        )

    def _sort_key(t: OptimizationTrial) -> tuple[float, float, int]:
        val = float(t.objective_value or 0.0)
        obj_key = -val if objective.direction == OptimizationDirection.MAXIMIZE else val
        dur = t.train_seconds if t.train_seconds is not None else float("inf")
        return (obj_key, dur, t.trial_number)

    best = min(eligible, key=_sort_key)
    return OptimizationResult(
        study_id=study_id,
        best_trial_id=best.trial_id,
        best_objective_value=best.objective_value,
        best_params=best.params,
        n_completed=n_completed,
        n_failed=n_failed,
        n_infeasible=n_infeasible,
        selection_partition=objective.evaluation_partition,
    )


def compute_pareto_front(
    trials: list[OptimizationTrial],
    *,
    direction: OptimizationDirection = OptimizationDirection.MAXIMIZE,
) -> list[ParetoPoint]:
    """Post-hoc Pareto analysis over (objective_value, train_seconds) pairs (WP6.48)."""
    pts: list[ParetoPoint] = []
    for t in trials:
        if (
            t.status == TrialStatus.COMPLETED
            and t.feasible
            and t.objective_value is not None
            and t.train_seconds is not None
        ):
            pts.append(
                ParetoPoint(
                    trial_id=t.trial_id,
                    objective_value=float(t.objective_value),
                    cost_value=float(t.train_seconds),
                )
            )
    out: list[ParetoPoint] = []
    for p in pts:
        dominated = False
        for q in pts:
            if q.trial_id == p.trial_id:
                continue
            better_obj = (
                q.objective_value >= p.objective_value
                if direction == OptimizationDirection.MAXIMIZE
                else q.objective_value <= p.objective_value
            )
            strict_obj = (
                q.objective_value > p.objective_value
                if direction == OptimizationDirection.MAXIMIZE
                else q.objective_value < p.objective_value
            )
            better_cost = q.cost_value <= p.cost_value
            strict_cost = q.cost_value < p.cost_value
            if better_obj and better_cost and (strict_obj or strict_cost):
                dominated = True
                break
        out.append(p.model_copy(update={"dominated": dominated}))
    return out
