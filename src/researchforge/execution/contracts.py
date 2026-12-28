"""Execution backend, approval, lifecycle, and manifest contracts (WP4.16-WP4.34)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import Field

from researchforge.core.models import DomainModel, new_id, utc_now


class ExecutionStatus(StrEnum):
    CREATED = "CREATED"
    VALIDATING = "VALIDATING"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    QUEUED = "QUEUED"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    TIMED_OUT = "TIMED_OUT"
    RESOURCE_EXCEEDED = "RESOURCE_EXCEEDED"
    CANCELLED = "CANCELLED"
    CLEANUP_FAILED = "CLEANUP_FAILED"


class ResultClassification(StrEnum):
    PROPOSED_EXPERIMENT = "PROPOSED_EXPERIMENT"
    PREDICTED_RESULT = "PREDICTED_RESULT"
    MOCK_EXECUTION = "MOCK_EXECUTION"
    OBSERVED_RESULT = "OBSERVED_RESULT"
    FAILED_EXECUTION = "FAILED_EXECUTION"


class ExecutionResourceLimits(DomainModel):
    cpus: float = Field(default=1.0, gt=0.0, le=8.0)
    memory_mb: int = Field(default=512, ge=64, le=16384)
    pids_limit: int = Field(default=64, ge=8, le=512)
    wall_timeout_seconds: int = Field(default=60, ge=1, le=3600)
    tmpfs_mb: int = Field(default=64, ge=8, le=2048)
    max_output_bytes: int = Field(default=50 * 1024 * 1024, ge=1024)
    max_log_bytes: int = Field(default=1 * 1024 * 1024, ge=1024)
    network_disabled: bool = Field(default=True)


class BackendCapabilities(DomainModel):
    backend_name: str
    is_mock: bool = False
    supports_network_isolation: bool = False
    supports_readonly_rootfs: bool = False
    supports_non_root: bool = False
    supports_resource_limits: bool = False
    supports_gpu: bool = False


class BackendHealth(DomainModel):
    backend_name: str
    available: bool
    execution_enabled: bool = False
    is_mock: bool = False
    detail: str = ""
    unsupported_controls: tuple[str, ...] = Field(default=())


class ExecutionRequest(DomainModel):
    execution_id: str = Field(default_factory=new_id, min_length=1)
    workflow_id: str = Field(min_length=1)
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    project_id: str = Field(min_length=1)
    project_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    file_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    dependency_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    image_digest: str = Field(min_length=1)
    entrypoint: str = Field(min_length=1)
    arguments: tuple[str, ...] = Field(default=())
    input_artifact_hashes: tuple[str, ...] = Field(default=())
    limits: ExecutionResourceLimits = Field(default_factory=ExecutionResourceLimits)
    mount_policy: str = Field(default="ro_inputs_rw_output_only")
    created_at: datetime = Field(default_factory=utc_now)


class ExecutionApprovalDecision(DomainModel):
    """Hash-bound approval covering every consequential execution parameter."""

    approval_id: str = Field(default_factory=new_id, min_length=1)
    execution_id: str
    workflow_id: str
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    project_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    file_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    dependency_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    image_digest: str
    entrypoint: str
    arguments: tuple[str, ...] = Field(default=())
    limits: ExecutionResourceLimits
    network_disabled: bool = True
    mount_policy: str = "ro_inputs_rw_output_only"
    approved: bool
    is_mock_approval: bool = False
    approved_by: str = Field(min_length=1)
    rationale: str = Field(default="")
    expires_at: datetime | None = None
    decided_at: datetime = Field(default_factory=utc_now)


class ExecutionTelemetry(DomainModel):
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_seconds: float | None = Field(default=None, ge=0.0)
    exit_code: int | None = None
    peak_memory_mb: float | None = Field(default=None, ge=0.0)
    container_id: str | None = None
    image_digest: str | None = None
    stdout_bytes: int = Field(default=0, ge=0)
    stderr_bytes: int = Field(default=0, ge=0)
    is_measured: bool = False


class ExecutionResult(DomainModel):
    execution_id: str
    backend_name: str
    status: ExecutionStatus
    classification: ResultClassification
    is_mock: bool = False
    stdout: str = ""
    stderr: str = ""
    artifact_hashes: tuple[str, ...] = Field(default=())
    telemetry: ExecutionTelemetry = Field(default_factory=ExecutionTelemetry)
    error: str | None = None


class ExecutionManifest(DomainModel):
    """Versioned reproducible execution manifest (WP4.34)."""

    execution_id: str
    workflow_id: str
    project_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    file_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    dependency_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    image_digest: str
    entrypoint: str
    arguments: tuple[str, ...] = Field(default=())
    input_artifact_hashes: tuple[str, ...] = Field(default=())
    output_artifact_hashes: tuple[str, ...] = Field(default=())
    seeds: tuple[int, ...] = Field(default=())
    limits: ExecutionResourceLimits
    reproducibility_note: str = Field(
        default="Bitwise reproducibility may vary across CPU instruction sets and BLAS versions."
    )
    created_at: datetime = Field(default_factory=utc_now)
