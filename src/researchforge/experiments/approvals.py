"""Immutable group-bound execution approval with replay protection (Gate C3)."""

from __future__ import annotations

from datetime import datetime, timedelta

from pydantic import Field

from researchforge.core.errors import SecurityError
from researchforge.core.models import DomainModel, new_id, utc_now
from researchforge.experiments.contracts import (
    ExperimentGroup,
    ExperimentRunRecord,
    canonical_sha256,
)
from researchforge.experiments.template import template_sha256

APPROVED_IMAGE_ID = "sha256:839eca84b3be8ddef21d799967a87541d2cb63da8666ca38a6a75eea2fa114a1"
DEFAULT_ENTRYPOINT = "run_experiment.py"


class ExperimentGroupApproval(DomainModel):
    """Hash-bound approval authorizing an immutable experiment group."""

    approval_id: str = Field(default_factory=new_id, min_length=1)
    group_id: str = Field(min_length=1)
    group_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    config_hashes: tuple[str, ...] = Field(min_length=1)
    template_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    image_id: str = Field(min_length=1)
    entrypoint: str = Field(default=DEFAULT_ENTRYPOINT)
    network_disabled: bool = True
    cpus: float = Field(default=1.0, gt=0.0, le=2.0)
    memory_mb: int = Field(default=512, ge=64, le=1024)
    pids_limit: int = Field(default=64, ge=8, le=256)
    wall_timeout_seconds: int = Field(default=60, ge=5, le=120)
    tmpfs_mb: int = Field(default=64, ge=16, le=256)
    max_artifact_bytes: int = Field(default=50 * 1024 * 1024, ge=1024)
    max_log_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    max_executions: int = Field(ge=1)
    approved_by: str = Field(min_length=1)
    note: str = Field(default="")
    approved_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime = Field(default_factory=lambda: utc_now() + timedelta(hours=24))
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


def create_group_approval(
    group: ExperimentGroup,
    runs: list[ExperimentRunRecord],
    *,
    approved_by: str,
    note: str = "",
    image_id: str = APPROVED_IMAGE_ID,
    ttl_hours: int = 24,
) -> ExperimentGroupApproval:
    """Create a hash-bound approval strictly scoped to the provided group and runs."""
    if not runs:
        raise SecurityError("Cannot approve an empty experiment group.")
    config_hashes = tuple(sorted(r.config_sha256 for r in runs))
    tmpl_hash = template_sha256()
    approved_at = utc_now()
    expires_at = approved_at + timedelta(hours=ttl_hours)
    body = {
        "group_id": group.group_id,
        "group_sha256": group.group_sha256,
        "config_hashes": list(config_hashes),
        "template_sha256": tmpl_hash,
        "image_id": image_id,
        "entrypoint": DEFAULT_ENTRYPOINT,
        "network_disabled": True,
        "cpus": 1.0,
        "memory_mb": 512,
        "pids_limit": 64,
        "wall_timeout_seconds": 60,
        "tmpfs_mb": 64,
        "max_executions": len(runs),
        "approved_by": approved_by,
        "approved_at": approved_at.isoformat(),
        "expires_at": expires_at.isoformat(),
    }
    return ExperimentGroupApproval(
        group_id=group.group_id,
        group_sha256=group.group_sha256,
        config_hashes=config_hashes,
        template_sha256=tmpl_hash,
        image_id=image_id,
        max_executions=len(runs),
        approved_by=approved_by,
        note=note,
        approved_at=approved_at,
        expires_at=expires_at,
        approval_sha256=canonical_sha256(body),
    )


def verify_group_approval_for_run(
    approval: ExperimentGroupApproval,
    group: ExperimentGroup,
    run: ExperimentRunRecord,
    *,
    consumed_run_ids: set[str],
    current_template_sha256: str,
    current_image_id: str,
) -> None:
    """Fail-closed verification of group approval scope, hash, expiry & replay."""
    if utc_now() > approval.expires_at:
        raise SecurityError(f"Execution approval {approval.approval_id} has expired.")
    if approval.group_id != group.group_id or approval.group_sha256 != group.group_sha256:
        raise SecurityError("Execution approval does not match target experiment group.")
    if run.config_sha256 not in approval.config_hashes:
        raise SecurityError(
            f"Run config hash {run.config_sha256[:12]} is not authorized by approval."
        )
    if approval.template_sha256 != current_template_sha256:
        raise SecurityError("Trusted experiment template hash changed since approval.")
    if approval.image_id != current_image_id:
        raise SecurityError("Sandbox image ID changed since approval.")
    if not approval.network_disabled:
        raise SecurityError("Network-enabled approval is rejected by policy.")
    if run.run_id in consumed_run_ids:
        raise SecurityError(f"Approval replay rejected: run {run.run_id} already consumed.")
    if len(consumed_run_ids) >= approval.max_executions:
        raise SecurityError(
            "Approval execution budget exhausted "
            f"({len(consumed_run_ids)}/{approval.max_executions})."
        )
