"""Validated experiment lifecycle state machine (WP5.6)."""

from __future__ import annotations

from researchforge.core.errors import WorkflowTransitionError
from researchforge.experiments.contracts import ExperimentStatus

ALLOWED_EXPERIMENT_TRANSITIONS: dict[ExperimentStatus, frozenset[ExperimentStatus]] = {
    ExperimentStatus.DRAFT: frozenset({ExperimentStatus.VALIDATED, ExperimentStatus.CANCELLED}),
    ExperimentStatus.VALIDATED: frozenset(
        {ExperimentStatus.AWAITING_APPROVAL, ExperimentStatus.CANCELLED}
    ),
    ExperimentStatus.AWAITING_APPROVAL: frozenset(
        {ExperimentStatus.APPROVED, ExperimentStatus.CANCELLED}
    ),
    ExperimentStatus.APPROVED: frozenset({ExperimentStatus.QUEUED, ExperimentStatus.CANCELLED}),
    ExperimentStatus.QUEUED: frozenset({ExperimentStatus.PREPARING, ExperimentStatus.CANCELLED}),
    ExperimentStatus.PREPARING: frozenset(
        {ExperimentStatus.RUNNING, ExperimentStatus.FAILED, ExperimentStatus.CANCELLED}
    ),
    ExperimentStatus.RUNNING: frozenset(
        {
            ExperimentStatus.COMPLETED,
            ExperimentStatus.PARTIALLY_COMPLETED,
            ExperimentStatus.FAILED,
            ExperimentStatus.TIMED_OUT,
            ExperimentStatus.RESOURCE_EXCEEDED,
            ExperimentStatus.CANCELLED,
            ExperimentStatus.VERIFICATION_FAILED,
        }
    ),
    ExperimentStatus.COMPLETED: frozenset({ExperimentStatus.VERIFICATION_FAILED}),
    ExperimentStatus.PARTIALLY_COMPLETED: frozenset(),
    ExperimentStatus.FAILED: frozenset(),
    ExperimentStatus.TIMED_OUT: frozenset(),
    ExperimentStatus.RESOURCE_EXCEEDED: frozenset(),
    ExperimentStatus.CANCELLED: frozenset(),
    ExperimentStatus.VERIFICATION_FAILED: frozenset(),
}


def validate_experiment_transition(src: ExperimentStatus, dst: ExperimentStatus) -> None:
    if dst not in ALLOWED_EXPERIMENT_TRANSITIONS[src]:
        raise WorkflowTransitionError(f"Illegal experiment transition: {src} -> {dst}.")
