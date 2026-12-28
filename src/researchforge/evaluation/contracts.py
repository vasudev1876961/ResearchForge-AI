"""Typed domain contracts for Phase 7 evaluation, statistics & evidence verification."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field

from researchforge.core.models import DomainModel, new_id, utc_now


class EvidenceKind(StrEnum):
    PROPOSED_METRIC = "PROPOSED_METRIC"
    PREDICTED_METRIC = "PREDICTED_METRIC"
    OBSERVED_METRIC = "OBSERVED_METRIC"
    RECOMPUTED_METRIC = "RECOMPUTED_METRIC"
    STATISTICAL_ESTIMATE = "STATISTICAL_ESTIMATE"
    LITERATURE_REPORTED = "LITERATURE_REPORTED"
    HUMAN_VERIFIED = "HUMAN_VERIFIED"
    SYNTHETIC_FIXTURE = "SYNTHETIC_FIXTURE"
    MOCK_REASONING = "MOCK_REASONING"
    UNSUPPORTED_CONCLUSION = "UNSUPPORTED_CONCLUSION"


class ClaimCategory(StrEnum):
    QUANTITATIVE = "QUANTITATIVE"
    COMPARATIVE = "COMPARATIVE"
    STATISTICAL_SIGNIFICANCE = "STATISTICAL_SIGNIFICANCE"
    PRACTICAL_SIGNIFICANCE = "PRACTICAL_SIGNIFICANCE"
    REPRODUCIBILITY = "REPRODUCIBILITY"
    METHODOLOGICAL = "METHODOLOGICAL"
    LITERATURE_BACKED = "LITERATURE_BACKED"
    CAUSAL = "CAUSAL"
    NOVELTY = "NOVELTY"
    GENERALIZATION = "GENERALIZATION"
    RESOURCE_EFFICIENCY = "RESOURCE_EFFICIENCY"
    LIMITATION = "LIMITATION"


class ClaimStatus(StrEnum):
    SUPPORTED = "SUPPORTED"
    PARTIALLY_SUPPORTED = "PARTIALLY_SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    INCOMPATIBLE_EVIDENCE = "INCOMPATIBLE_EVIDENCE"
    UNVERIFIED = "UNVERIFIED"
    NOT_TESTABLE_WITH_AVAILABLE_EVIDENCE = "NOT_TESTABLE_WITH_AVAILABLE_EVIDENCE"


class StatisticalDecision(StrEnum):
    REJECT_NULL = "REJECT_NULL"
    FAIL_TO_REJECT_NULL = "FAIL_TO_REJECT_NULL"
    INSUFFICIENT_OBSERVATIONS = "INSUFFICIENT_OBSERVATIONS"
    INVALID_ASSUMPTIONS = "INVALID_ASSUMPTIONS"
    INCOMPATIBLE_DESIGN = "INCOMPATIBLE_DESIGN"
    TEST_UNAVAILABLE = "TEST_UNAVAILABLE"


class CorrectionMethod(StrEnum):
    BONFERRONI = "BONFERRONI"
    HOLM = "HOLM"
    BENJAMINI_HOCHBERG = "BENJAMINI_HOCHBERG"


class IntegritySeverity(StrEnum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class DescriptiveStats(DomainModel):
    n_total: int = Field(ge=0)
    n_valid: int = Field(ge=0)
    n_missing: int = Field(ge=0)
    mean: float | None = None
    median: float | None = None
    sample_std: float | None = None
    sample_var: float | None = None
    min_value: float | None = None
    max_value: float | None = None
    q25: float | None = None
    q75: float | None = None
    iqr: float | None = None
    std_error: float | None = None


class ConfidenceInterval(DomainModel):
    method: str
    estimate: float | None = None
    lower: float | None = None
    upper: float | None = None
    confidence_level: float = Field(default=0.95, gt=0.0, lt=1.0)
    n_samples: int = Field(ge=0)
    n_resamples: int | None = None
    seed: int | None = None
    assumptions: str = ""
    limitations: str = ""


class EffectSize(DomainModel):
    absolute_diff: float | None = None
    relative_diff: float | None = None
    cohens_d: float | None = None
    hedges_g: float | None = None
    definition: str = "mean(a - b) / std(a - b) [paired]"
    undefined_reason: str | None = None


class StatisticalTestResult(DomainModel):
    test_name: str
    statistic: float | None = None
    p_value: float | None = None
    alpha: float = Field(default=0.05, gt=0.0, lt=1.0)
    n_observations: int = Field(ge=0)
    decision: StatisticalDecision
    paired: bool = True
    assumptions_note: str = ""
    interpretation_note: str = ""


class MultipleComparisonResult(DomainModel):
    method: CorrectionMethod
    alpha: float
    original_p_values: tuple[float, ...]
    adjusted_p_values: tuple[float, ...]
    rejected: tuple[bool, ...]
    n_comparisons: int = Field(ge=0)


class ReliabilityBin(DomainModel):
    bin_index: int
    lower: float
    upper: float
    count: int
    mean_confidence: float | None = None
    accuracy: float | None = None
    gap: float | None = None


class CalibrationResult(DomainModel):
    n_samples: int = Field(ge=0)
    n_bins: int = Field(ge=1)
    brier_score: float | None = None
    ece: float | None = None
    mce: float | None = None
    bins: tuple[ReliabilityBin, ...] = Field(default=())


class SelectiveRiskPoint(DomainModel):
    threshold: float
    coverage: float
    selective_risk: float | None = None


class SelectivePredictionResult(DomainModel):
    n_samples: int = Field(ge=0)
    aurc: float | None = None
    curve: tuple[SelectiveRiskPoint, ...] = Field(default=())


class ComparisonCompatibilityResult(DomainModel):
    compatible: bool
    mismatches: tuple[str, ...] = Field(default=())


class EvidenceRef(DomainModel):
    source_id: str
    evidence_kind: EvidenceKind
    artifact_sha256: str | None = None
    locator: str = ""
    excerpt: str = ""


class ScientificClaim(DomainModel):
    claim_id: str = Field(default_factory=new_id, min_length=1)
    text: str = Field(min_length=1)
    category: ClaimCategory
    context: dict[str, Any] = Field(default_factory=dict)
    evidence_refs: tuple[EvidenceRef, ...] = Field(default=())
    created_at: datetime = Field(default_factory=utc_now)


class ClaimVerificationResult(DomainModel):
    verification_id: str = Field(default_factory=new_id, min_length=1)
    claim_id: str
    status: ClaimStatus
    method: str = "deterministic_verifier_v1"
    rationale: str = ""
    observed_value: float | None = None
    expected_value: float | None = None
    tolerance: float | None = None
    evidence_refs: tuple[EvidenceRef, ...] = Field(default=())
    verified_at: datetime = Field(default_factory=utc_now)


class ContradictionRecord(DomainModel):
    contradiction_id: str = Field(default_factory=new_id, min_length=1)
    claim_a_id: str
    claim_b_id: str
    category: str
    same_context: bool
    severity: IntegritySeverity = IntegritySeverity.WARNING
    description: str
    resolved: bool = False
    recorded_at: datetime = Field(default_factory=utc_now)


class ScientificIntegrityFinding(DomainModel):
    finding_id: str = Field(default_factory=new_id, min_length=1)
    code: str
    severity: IntegritySeverity
    affected_ref: str
    description: str
    recommended_action: str = ""
    resolved: bool = False
    recorded_at: datetime = Field(default_factory=utc_now)


class ClaimEvidenceTrainingRecord(DomainModel):
    """Structured future ResearchForge Verifier training record (WP7.50)."""

    record_id: str = Field(default_factory=new_id, min_length=1)
    claim_text: str
    evidence_text: str
    claim_category: ClaimCategory
    relation_label: ClaimStatus
    is_synthetic: bool = False
    deterministically_verified: bool = False
    human_reviewed: bool = False
    dataset_license: str = "internal-generated"
    training_eligible: bool = False
    ineligibility_reason: str = ""
    recorded_at: datetime = Field(default_factory=utc_now)
