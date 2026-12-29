"""Training lifecycle state machine, hash-bound approvals & dry-run planning (Phase 10.0)."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from researchforge.core.errors import SecurityError, WorkflowTransitionError
from researchforge.training.contracts import (
    ModelTrainingConfig,
    TrainingApproval,
    TrainingLifecycleState,
)

ALLOWED_TRAINING_TRANSITIONS: dict[TrainingLifecycleState, frozenset[TrainingLifecycleState]] = {
    TrainingLifecycleState.DRAFT: frozenset({TrainingLifecycleState.DATA_VALIDATING}),
    TrainingLifecycleState.DATA_VALIDATING: frozenset(
        {TrainingLifecycleState.DATA_READY, TrainingLifecycleState.REJECTED}
    ),
    TrainingLifecycleState.DATA_READY: frozenset({TrainingLifecycleState.CONFIG_VALIDATED}),
    TrainingLifecycleState.CONFIG_VALIDATED: frozenset({TrainingLifecycleState.APPROVAL_PENDING}),
    TrainingLifecycleState.APPROVAL_PENDING: frozenset(
        {TrainingLifecycleState.APPROVED, TrainingLifecycleState.REJECTED}
    ),
    TrainingLifecycleState.APPROVED: frozenset({TrainingLifecycleState.TRAINING}),
    TrainingLifecycleState.TRAINING: frozenset(
        {
            TrainingLifecycleState.TRAINED,
            TrainingLifecycleState.INTERRUPTED,
            TrainingLifecycleState.TRAINING_FAILED,
        }
    ),
    TrainingLifecycleState.INTERRUPTED: frozenset(
        {TrainingLifecycleState.TRAINING, TrainingLifecycleState.ARCHIVED}
    ),
    TrainingLifecycleState.TRAINING_FAILED: frozenset({TrainingLifecycleState.ARCHIVED}),
    TrainingLifecycleState.TRAINED: frozenset({TrainingLifecycleState.EVALUATING}),
    TrainingLifecycleState.EVALUATING: frozenset(
        {TrainingLifecycleState.EVALUATED, TrainingLifecycleState.EVALUATION_FAILED}
    ),
    TrainingLifecycleState.EVALUATION_FAILED: frozenset({TrainingLifecycleState.ARCHIVED}),
    TrainingLifecycleState.EVALUATED: frozenset(
        {TrainingLifecycleState.REGISTERED, TrainingLifecycleState.REJECTED}
    ),
    TrainingLifecycleState.REGISTERED: frozenset(
        {TrainingLifecycleState.PROMOTED, TrainingLifecycleState.ARCHIVED}
    ),
    TrainingLifecycleState.PROMOTED: frozenset({TrainingLifecycleState.ARCHIVED}),
    TrainingLifecycleState.REJECTED: frozenset(),
    TrainingLifecycleState.ARCHIVED: frozenset(),
}


def validate_training_transition(src: TrainingLifecycleState, dst: TrainingLifecycleState) -> None:
    if dst not in ALLOWED_TRAINING_TRANSITIONS[src]:
        raise WorkflowTransitionError(f"Illegal training transition: {src} -> {dst}.")


def config_sha256(cfg: ModelTrainingConfig) -> str:
    raw = json.dumps(cfg.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_training_approval(cfg: ModelTrainingConfig, *, approved_by: str) -> TrainingApproval:
    chash = config_sha256(cfg)
    payload = json.dumps(
        {
            "config_id": cfg.config_id,
            "config_sha256": chash,
            "component": cfg.component,
            "approved_by": approved_by,
        },
        sort_keys=True,
    )
    return TrainingApproval(
        config_id=cfg.config_id,
        config_sha256=chash,
        component=cfg.component,
        approved_by=approved_by,
        approval_sha256=hashlib.sha256(payload.encode("utf-8")).hexdigest(),
    )


def verify_training_approval(
    approval: TrainingApproval,
    cfg: ModelTrainingConfig,
    *,
    consumed_approvals: set[str] | None = None,
) -> None:
    if datetime.now(UTC) > approval.expires_at:
        raise SecurityError(f"Training approval {approval.approval_id} has expired.")
    if consumed_approvals is not None and approval.approval_id in consumed_approvals:
        raise SecurityError(f"Training approval replay rejected: {approval.approval_id}")
    if approval.config_id != cfg.config_id or approval.config_sha256 != config_sha256(cfg):
        raise SecurityError("Training configuration changed since approval.")
