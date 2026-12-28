"""Validated Pydantic v2 domain models (WP1.6, WP1.8).

These define foundational contracts only. Their presence does not imply that
future-phase engines (literature, agents, execution, training) are implemented.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from researchforge.core.contracts import (
    SCHEMA_VERSION,
    ApprovalStatus,
    EpistemicStatus,
    ModelLineage,
    ProvenanceCategory,
    RiskTier,
    RunStatus,
    SensitivityLevel,
    TrainingEligibility,
    VerificationOutcome,
    WorkflowState,
)


def utc_now() -> datetime:
    """Return timezone-aware current UTC timestamp."""
    return datetime.now(UTC)


def new_id() -> str:
    """Generate a stable UUIDv4 string identifier."""
    return str(uuid4())


class DomainModel(BaseModel):
    """Base contract for immutable, strictly validated domain objects."""

    model_config = ConfigDict(extra="forbid", frozen=True, validate_default=True)

    schema_version: str = Field(default=SCHEMA_VERSION, min_length=1)

    @field_validator("schema_version")
    @classmethod
    def _validate_semver_like(cls, value: str) -> str:
        parts = value.split(".")
        if len(parts) != 3 or not all(p.isdigit() for p in parts):
            raise ValueError(f"schema_version must follow major.minor.patch format: {value!r}")
        return value


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Timestamps must be timezone-aware UTC datetimes.")
    return dt.astimezone(UTC)


class ResearchProject(DomainModel):
    """Top-level container grouping related objectives and workflows."""

    project_id: str = Field(default_factory=new_id, min_length=1)
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    domain: str = Field(default="general", min_length=1, max_length=80)
    created_at: datetime = Field(default_factory=utc_now)
    tags: tuple[str, ...] = Field(default=())

    @field_validator("created_at")
    @classmethod
    def _utc_created(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class ResearchObjective(DomainModel):
    """Structured natural-language research goal."""

    objective_id: str = Field(default_factory=new_id, min_length=1)
    project_id: str = Field(min_length=1)
    statement: str = Field(min_length=5, max_length=4000)
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("created_at")
    @classmethod
    def _utc_created(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class ResourceBudget(DomainModel):
    """Hard resource and cost limits attached to a workflow or job."""

    max_steps: int = Field(default=25, ge=1, le=10_000)
    max_wall_seconds: int = Field(default=300, ge=1, le=604_800)
    max_memory_mb: int = Field(default=2048, ge=64, le=1_048_576)
    min_free_disk_gb: float = Field(default=50.0, ge=1.0)
    max_tokens: int = Field(default=0, ge=0)
    max_cost_usd: float = Field(default=0.0, ge=0.0)


class ResearchWorkflow(DomainModel):
    """Operational metadata for a single research workflow instance."""

    workflow_id: str = Field(default_factory=new_id, min_length=1)
    project_id: str = Field(min_length=1)
    objective_statement: str = Field(min_length=1, max_length=4000)
    state: WorkflowState = Field(default=WorkflowState.CREATED)
    budget: ResourceBudget = Field(default_factory=ResourceBudget)
    correlation_id: str = Field(default_factory=new_id, min_length=1)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    failure_reason: str | None = Field(default=None)

    @field_validator("created_at", "updated_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class WorkflowTransition(DomainModel):
    """Immutable record of a validated workflow state change."""

    transition_id: str = Field(default_factory=new_id, min_length=1)
    workflow_id: str = Field(min_length=1)
    from_state: WorkflowState
    to_state: WorkflowState
    reason: str = Field(min_length=1, max_length=500)
    actor: str = Field(default="system", min_length=1, max_length=120)
    correlation_id: str = Field(default_factory=new_id, min_length=1)
    occurred_at: datetime = Field(default_factory=utc_now)
    failure_detail: str | None = Field(default=None)

    @field_validator("occurred_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class ArtifactReference(DomainModel):
    """Metadata pointer to an immutable SHA-256 content-addressed artifact."""

    artifact_id: str = Field(default_factory=new_id, min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(ge=0)
    media_type: str = Field(default="application/octet-stream", min_length=1, max_length=120)
    original_name: str = Field(min_length=1, max_length=255)
    kind: str = Field(default="generic", min_length=1, max_length=64)
    project_id: str | None = Field(default=None)
    workflow_id: str | None = Field(default=None)
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("created_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class ProvenanceRecord(DomainModel):
    """Metadata capturing origin, verification, and training eligibility (WP1.12)."""

    provenance_id: str = Field(default_factory=new_id, min_length=1)
    source_id: str = Field(min_length=1, max_length=255)
    source_type: str = Field(min_length=1, max_length=80)
    category: ProvenanceCategory
    collected_at: datetime = Field(default_factory=utc_now)
    is_verified: bool = Field(default=False)
    verification_method: str | None = Field(default=None, max_length=160)
    workflow_id: str | None = Field(default=None)
    experiment_id: str | None = Field(default=None)
    data_origin: str = Field(min_length=1, max_length=255)
    license_tag: str | None = Field(default=None, max_length=120)
    sensitivity: SensitivityLevel = Field(default=SensitivityLevel.INTERNAL)
    training_eligibility: TrainingEligibility = Field(default=TrainingEligibility.PENDING_REVIEW)
    eligibility_reason: str | None = Field(default=None, max_length=500)

    @field_validator("collected_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)

    @model_validator(mode="after")
    def _synthetic_never_gold_eligible(self) -> ProvenanceRecord:
        if (
            self.category == ProvenanceCategory.SYNTHETIC_DRAFT
            and self.training_eligibility == TrainingEligibility.ELIGIBLE
        ):
            raise ValueError(
                "SYNTHETIC_DRAFT records cannot be marked ELIGIBLE for supervised gold training."
            )
        return self


class EvidenceReference(DomainModel):
    """Reference to either a verified external source or an experiment artifact."""

    evidence_id: str = Field(default_factory=new_id, min_length=1)
    source_kind: str = Field(pattern=r"^(literature|artifact|metric)$")
    source_id: str = Field(min_length=1, max_length=255)
    locator: str | None = Field(default=None, max_length=255)
    excerpt_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    artifact_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class ScientificClaim(DomainModel):
    """Statement tagged with an explicit epistemic status (WP1.8)."""

    claim_id: str = Field(default_factory=new_id, min_length=1)
    statement: str = Field(min_length=1, max_length=4000)
    epistemic_status: EpistemicStatus
    evidence_refs: tuple[EvidenceReference, ...] = Field(default=())
    provenance_id: str | None = Field(default=None)
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("created_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)

    @model_validator(mode="after")
    def _enforce_evidence_for_verified_statuses(self) -> ScientificClaim:
        requires_evidence = {
            EpistemicStatus.OBSERVED,
            EpistemicStatus.LITERATURE_VERIFIED,
            EpistemicStatus.VERIFIED_CONCLUSION,
        }
        if self.epistemic_status in requires_evidence and not self.evidence_refs:
            raise ValueError(
                f"Claim with status {self.epistemic_status} requires at least one evidence_ref."
            )
        return self


class VerificationResult(DomainModel):
    """Outcome of verifying a ScientificClaim against evidence."""

    verification_id: str = Field(default_factory=new_id, min_length=1)
    claim_id: str = Field(min_length=1)
    outcome: VerificationOutcome
    resulting_status: EpistemicStatus
    method: str = Field(min_length=1, max_length=120)
    rationale: str = Field(min_length=1, max_length=2000)
    evidence_ids: tuple[str, ...] = Field(default=())
    verified_at: datetime = Field(default_factory=utc_now)

    @field_validator("verified_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)

    @model_validator(mode="after")
    def _check_outcome_consistency(self) -> VerificationResult:
        if (
            self.outcome == VerificationOutcome.INSUFFICIENT_EVIDENCE
            and self.resulting_status == EpistemicStatus.VERIFIED_CONCLUSION
        ):
            raise ValueError("INSUFFICIENT_EVIDENCE cannot yield VERIFIED_CONCLUSION.")
        if (
            self.outcome == VerificationOutcome.CONTRADICTED
            and self.resulting_status != EpistemicStatus.CONTRADICTED
        ):
            raise ValueError("CONTRADICTED outcome must set resulting_status to CONTRADICTED.")
        return self


class ApprovalRequest(DomainModel):
    """Human-in-the-loop approval request contract."""

    approval_id: str = Field(default_factory=new_id, min_length=1)
    workflow_id: str | None = Field(default=None)
    action: str = Field(min_length=1, max_length=160)
    scope: str = Field(min_length=1, max_length=500)
    risk_tier: RiskTier = Field(default=RiskTier.MEDIUM)
    requested_by: str = Field(default="system", min_length=1, max_length=120)
    requested_at: datetime = Field(default_factory=utc_now)
    rationale: str = Field(default="", max_length=1000)

    @field_validator("requested_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class ApprovalDecision(DomainModel):
    """Resolved human-in-the-loop approval record."""

    approval_id: str = Field(min_length=1)
    status: ApprovalStatus
    decided_by: str = Field(min_length=1, max_length=120)
    decided_at: datetime = Field(default_factory=utc_now)
    rationale: str = Field(default="", max_length=1000)

    @field_validator("decided_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)

    @model_validator(mode="after")
    def _not_pending(self) -> ApprovalDecision:
        if self.status == ApprovalStatus.PENDING:
            raise ValueError("ApprovalDecision status cannot remain PENDING.")
        return self


class AuditEvent(DomainModel):
    """Immutable structured audit record for consequential operations."""

    audit_id: str = Field(default_factory=new_id, min_length=1)
    event_type: str = Field(min_length=1, max_length=120)
    actor: str = Field(min_length=1, max_length=120)
    action: str = Field(min_length=1, max_length=160)
    outcome: str = Field(min_length=1, max_length=64)
    correlation_id: str = Field(default_factory=new_id, min_length=1)
    workflow_id: str | None = Field(default=None)
    project_id: str | None = Field(default=None)
    details: dict[str, Any] = Field(default_factory=dict)
    occurred_at: datetime = Field(default_factory=utc_now)

    @field_validator("occurred_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class ExperimentPlan(DomainModel):
    """Contract-only representation of a future controlled experiment plan."""

    plan_id: str = Field(default_factory=new_id, min_length=1)
    workflow_id: str = Field(min_length=1)
    title: str = Field(min_length=1, max_length=255)
    hypothesis_statement: str = Field(min_length=1, max_length=2000)
    metrics: tuple[str, ...] = Field(min_length=1)
    seeds: tuple[int, ...] = Field(default=(42,))
    budget: ResourceBudget = Field(default_factory=ResourceBudget)


class ExperimentRun(DomainModel):
    """Contract-only representation of a single experiment run."""

    run_id: str = Field(default_factory=new_id, min_length=1)
    plan_id: str = Field(min_length=1)
    seed: int
    status: RunStatus = Field(default=RunStatus.PENDING)
    config_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    started_at: datetime | None = Field(default=None)
    finished_at: datetime | None = Field(default=None)


class ModelReference(DomainModel):
    """Contract distinguishing pretrained, custom-trained, and fine-tuned models."""

    model_id: str = Field(min_length=1, max_length=160)
    role: str = Field(min_length=1, max_length=80)
    lineage: ModelLineage
    version: str = Field(min_length=1, max_length=64)
    artifact_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    license_tag: str | None = Field(default=None, max_length=120)


def is_valid_uuid(value: str) -> bool:
    """Return True if value parses cleanly as a UUID."""
    try:
        UUID(value)
    except ValueError:
        return False
    return True
