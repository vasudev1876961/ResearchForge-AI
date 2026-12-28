"""Execution lifecycle state machine & strict hash-bound approval verification."""

from __future__ import annotations

from researchforge.core.errors import SecurityError, WorkflowTransitionError
from researchforge.core.models import utc_now
from researchforge.execution.contracts import (
    ExecutionApprovalDecision,
    ExecutionRequest,
    ExecutionStatus,
)

ALLOWED_EXEC_TRANSITIONS: dict[ExecutionStatus, frozenset[ExecutionStatus]] = {
    ExecutionStatus.CREATED: frozenset({ExecutionStatus.VALIDATING, ExecutionStatus.CANCELLED}),
    ExecutionStatus.VALIDATING: frozenset(
        {
            ExecutionStatus.VALIDATION_FAILED,
            ExecutionStatus.AWAITING_APPROVAL,
            ExecutionStatus.CANCELLED,
        }
    ),
    ExecutionStatus.VALIDATION_FAILED: frozenset(),
    ExecutionStatus.AWAITING_APPROVAL: frozenset(
        {ExecutionStatus.APPROVED, ExecutionStatus.CANCELLED}
    ),
    ExecutionStatus.APPROVED: frozenset({ExecutionStatus.QUEUED, ExecutionStatus.CANCELLED}),
    ExecutionStatus.QUEUED: frozenset({ExecutionStatus.STARTING, ExecutionStatus.CANCELLED}),
    ExecutionStatus.STARTING: frozenset(
        {ExecutionStatus.RUNNING, ExecutionStatus.FAILED, ExecutionStatus.CANCELLED}
    ),
    ExecutionStatus.RUNNING: frozenset(
        {
            ExecutionStatus.COMPLETED,
            ExecutionStatus.FAILED,
            ExecutionStatus.TIMED_OUT,
            ExecutionStatus.RESOURCE_EXCEEDED,
            ExecutionStatus.CANCELLED,
            ExecutionStatus.CLEANUP_FAILED,
        }
    ),
    ExecutionStatus.COMPLETED: frozenset(),
    ExecutionStatus.FAILED: frozenset(),
    ExecutionStatus.TIMED_OUT: frozenset(),
    ExecutionStatus.RESOURCE_EXCEEDED: frozenset(),
    ExecutionStatus.CANCELLED: frozenset(),
    ExecutionStatus.CLEANUP_FAILED: frozenset(),
}


def validate_execution_transition(src: ExecutionStatus, dst: ExecutionStatus) -> None:
    if dst not in ALLOWED_EXEC_TRANSITIONS[src]:
        raise WorkflowTransitionError(f"Illegal execution transition: {src} -> {dst}.")


def verify_execution_approval(
    request: ExecutionRequest,
    approval: ExecutionApprovalDecision | None,
    *,
    require_real_approval: bool = True,
    consumed_approval_ids: set[str] | None = None,
) -> None:
    """Strictly verify all hash bindings, scope, expiration, and replay protection."""
    if approval is None:
        raise SecurityError("Execution blocked: missing ExecutionApprovalDecision.")
    if not approval.approved:
        raise SecurityError("Execution blocked: approval decision was DENIED.")
    if consumed_approval_ids is not None and approval.approval_id in consumed_approval_ids:
        raise SecurityError(
            f"Execution blocked: approval replay detected ({approval.approval_id})."
        )
    if require_real_approval and approval.is_mock_approval:
        raise SecurityError("Execution blocked: mock approval cannot authorize real execution.")
    if approval.expires_at is not None and approval.expires_at <= utc_now():
        raise SecurityError("Execution blocked: approval has expired.")

    checks = [
        (approval.execution_id == request.execution_id, "execution_id mismatch"),
        (approval.workflow_id == request.workflow_id, "workflow_id mismatch"),
        (approval.plan_sha256 == request.plan_sha256, "plan_sha256 mismatch"),
        (approval.project_sha256 == request.project_sha256, "project_sha256 mismatch"),
        (
            approval.file_manifest_sha256 == request.file_manifest_sha256,
            "file_manifest_sha256 mismatch",
        ),
        (
            approval.dependency_manifest_sha256 == request.dependency_manifest_sha256,
            "dependency_manifest_sha256 mismatch",
        ),
        (approval.image_digest == request.image_digest, "image_digest mismatch"),
        (approval.entrypoint == request.entrypoint, "entrypoint mismatch"),
        (approval.arguments == request.arguments, "arguments mismatch"),
        (approval.limits == request.limits, "resource limits mismatch"),
        (approval.network_disabled == request.limits.network_disabled, "network policy mismatch"),
        (approval.mount_policy == request.mount_policy, "mount policy mismatch"),
    ]
    for ok, msg in checks:
        if not ok:
            raise SecurityError(f"Execution blocked: stale/mismatched approval ({msg}).")
