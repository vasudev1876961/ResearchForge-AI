"""Typed domain contracts for failure diagnosis, bounded repair & provenance (WP6.5-WP6.22)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field

from researchforge.core.models import DomainModel, new_id, utc_now


class FailureCategory(StrEnum):
    CONFIGURATION = "CONFIGURATION"
    SOURCE_CODE = "SOURCE_CODE"
    SCIENTIFIC_DATA = "SCIENTIFIC_DATA"
    NUMERICAL = "NUMERICAL"
    EXECUTION_TIMEOUT = "EXECUTION_TIMEOUT"
    EXECUTION_MEMORY = "EXECUTION_MEMORY"
    EXECUTION_RESOURCE = "EXECUTION_RESOURCE"
    EXECUTION_BACKEND = "EXECUTION_BACKEND"
    SECURITY_POLICY = "SECURITY_POLICY"
    AUTHORIZATION = "AUTHORIZATION"
    EVALUATION = "EVALUATION"
    UNKNOWN = "UNKNOWN"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class FailureSeverity(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class DiagnosisConfidence(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    INSUFFICIENT = "INSUFFICIENT"


class RepairPolicyClass(StrEnum):
    MECHANICAL_PATCH = "MECHANICAL_PATCH"
    CONFIGURATION_CORRECTION = "CONFIGURATION_CORRECTION"
    SCIENTIFIC_METHODOLOGY_CHANGE = "SCIENTIFIC_METHODOLOGY_CHANGE"
    RESOURCE_CONFIGURATION_CHANGE = "RESOURCE_CONFIGURATION_CHANGE"
    SECURITY_SENSITIVE = "SECURITY_SENSITIVE"


class RepairStatus(StrEnum):
    FAILURE_OBSERVED = "FAILURE_OBSERVED"
    EVIDENCE_COLLECTED = "EVIDENCE_COLLECTED"
    DIAGNOSIS_COMPLETED = "DIAGNOSIS_COMPLETED"
    REPAIR_PROPOSED = "REPAIR_PROPOSED"
    REPAIR_REJECTED = "REPAIR_REJECTED"
    REPAIR_VALIDATED = "REPAIR_VALIDATED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    RETRY_QUEUED = "RETRY_QUEUED"
    RETRY_RUNNING = "RETRY_RUNNING"
    REPAIR_VERIFIED = "REPAIR_VERIFIED"
    REPAIR_FAILED = "REPAIR_FAILED"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    TERMINATED = "TERMINATED"


class RepairOutcomeClass(StrEnum):
    VERIFIED_REPAIR = "VERIFIED_REPAIR"
    EXECUTION_RECOVERED_BUT_SCIENTIFIC_VALIDATION_FAILED = (
        "EXECUTION_RECOVERED_BUT_SCIENTIFIC_VALIDATION_FAILED"
    )
    FAILURE_CHANGED = "FAILURE_CHANGED"
    ORIGINAL_FAILURE_PERSISTED = "ORIGINAL_FAILURE_PERSISTED"
    REPAIR_INTRODUCED_REGRESSION = "REPAIR_INTRODUCED_REGRESSION"
    REPAIR_REJECTED = "REPAIR_REJECTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class FailureEvidence(DomainModel):
    """Redacted, bounded observed evidence attached to a failure (untrusted text)."""

    exit_code: int | None = None
    execution_stage: str = "execution"
    stdout_excerpt: str = ""
    stderr_excerpt: str = ""
    traceback_excerpt: str = ""
    static_findings: tuple[str, ...] = Field(default=())
    metric_discrepancies: dict[str, float] = Field(default_factory=dict)
    artifact_hashes: dict[str, str] = Field(default_factory=dict)
    telemetry: dict[str, Any] = Field(default_factory=dict)
    is_untrusted_text: bool = True
    truncated: bool = False


class FailureSignature(DomainModel):
    """Deterministic normalized signature for loop and repeat detection (WP6.8)."""

    signature_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    category: FailureCategory
    exception_type: str = "unknown"
    execution_stage: str = "execution"
    normalized_message: str = ""
    normalized_frames: tuple[str, ...] = Field(default=())


class FailureRecord(DomainModel):
    """Observed failure event distinct from inferred root causes."""

    failure_id: str = Field(default_factory=new_id, min_length=1)
    run_id: str | None = None
    execution_id: str | None = None
    config_sha256: str | None = None
    source_sha256: str | None = None
    category: FailureCategory = FailureCategory.UNKNOWN
    severity: FailureSeverity = FailureSeverity.MEDIUM
    summary: str = Field(min_length=1, max_length=500)
    evidence: FailureEvidence = Field(default_factory=FailureEvidence)
    signature: FailureSignature | None = None
    is_synthetic: bool = False
    observed_at: datetime = Field(default_factory=utc_now)


class RootCauseCandidate(DomainModel):
    """Hypothesis about a failure's root cause with explicit uncertainty."""

    cause: str = Field(min_length=1)
    category: FailureCategory
    confidence: DiagnosisConfidence
    supporting_evidence: tuple[str, ...] = Field(default=())
    contradictory_evidence: tuple[str, ...] = Field(default=())
    missing_evidence: tuple[str, ...] = Field(default=())
    recommended_action: str = ""


class DiagnosisResult(DomainModel):
    """Structured diagnosis output preserving ambiguity and abstention."""

    diagnosis_id: str = Field(default_factory=new_id, min_length=1)
    failure_id: str
    primary_category: FailureCategory
    overall_confidence: DiagnosisConfidence
    candidates: tuple[RootCauseCandidate, ...] = Field(default=())
    permitted_actions: tuple[str, ...] = Field(default=())
    abstained: bool = False
    is_mock: bool = False
    engine: str = "deterministic_rules_v1"
    diagnosed_at: datetime = Field(default_factory=utc_now)


class RepairBudget(DomainModel):
    """Conservative default bounded repair budget (WP6.19)."""

    max_repair_attempts: int = Field(default=2, ge=0, le=5)
    max_diagnostic_iterations: int = Field(default=3, ge=1, le=10)
    max_repeated_signatures: int = Field(default=1, ge=1, le=3)
    max_patch_bytes: int = Field(default=32_768, ge=1024, le=131_072)
    max_changed_files: int = Field(default=2, ge=1, le=5)
    max_external_llm_calls: int = Field(default=0, ge=0, le=5)


class RepairProposal(DomainModel):
    """Structured, auditable repair proposal (never arbitrary shell commands)."""

    proposal_id: str = Field(default_factory=new_id, min_length=1)
    failure_id: str
    diagnosis_id: str
    target_file: str = Field(min_length=1)
    original_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    proposed_content: str
    proposed_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    policy_class: RepairPolicyClass
    justification: str = Field(min_length=1)
    expected_behavioral_change: str = ""
    scientific_implications: str = ""
    required_validations: tuple[str, ...] = Field(default=())
    requires_renewed_plan_approval: bool = False
    requires_execution_approval: bool = True
    is_mock: bool = False
    proposed_by: str = "deterministic_repair_agent"
    created_at: datetime = Field(default_factory=utc_now)


class RepairValidationResult(DomainModel):
    """Outcome of static, path, policy, and hash checks on a repair proposal."""

    proposal_id: str
    valid: bool
    checks_passed: tuple[str, ...] = Field(default=())
    blocking_issues: tuple[str, ...] = Field(default=())
    diff_text: str = ""
    validated_at: datetime = Field(default_factory=utc_now)


class RepairAttempt(DomainModel):
    attempt_id: str = Field(default_factory=new_id, min_length=1)
    failure_id: str
    proposal_id: str
    attempt_number: int = Field(ge=1)
    status: RepairStatus = RepairStatus.FAILURE_OBSERVED
    outcome: RepairOutcomeClass | None = None
    retry_run_id: str | None = None
    error: str | None = None
    updated_at: datetime = Field(default_factory=utc_now)


class FailureResolutionRecord(DomainModel):
    failure_id: str
    final_status: RepairStatus
    outcome: RepairOutcomeClass
    attempts_used: int = Field(ge=0)
    resolved_at: datetime = Field(default_factory=utc_now)


class DebuggerTrainingRecord(DomainModel):
    """Provenance-tagged failure-diagnosis-repair-outcome record (WP6.60)."""

    record_id: str = Field(default_factory=new_id, min_length=1)
    failure_id: str
    category: FailureCategory
    signature_sha256: str | None = None
    outcome: RepairOutcomeClass | None = None
    is_synthetic: bool = False
    is_mock_reasoning: bool = False
    is_verified: bool = False
    human_reviewed: bool = False
    training_eligible: bool = False
    ineligibility_reason: str = ""
    recorded_at: datetime = Field(default_factory=utc_now)
