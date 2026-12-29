"""Typed domain contracts for Phase 9 training data infrastructure & readiness."""

from __future__ import annotations

from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

from pydantic import Field

from researchforge.core.models import DomainModel, new_id, utc_now


class IntelligenceComponent(StrEnum):
    ROUTER = "ROUTER"
    VERIFIER = "VERIFIER"
    EXPERIMENT_PREDICTOR = "EXPERIMENT_PREDICTOR"
    DEBUGGER = "DEBUGGER"
    EMBEDDING = "EMBEDDING"
    SCIENTIFIC_LLM = "SCIENTIFIC_LLM"


class DatasetLifecycleState(StrEnum):
    PROPOSED = "PROPOSED"
    LICENSE_REVIEW_PENDING = "LICENSE_REVIEW_PENDING"
    APPROVED_FOR_ACQUISITION = "APPROVED_FOR_ACQUISITION"
    ACQUIRING = "ACQUIRING"
    ACQUIRED = "ACQUIRED"
    NORMALIZING = "NORMALIZING"
    VALIDATING = "VALIDATING"
    QUARANTINED = "QUARANTINED"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    APPROVED_FOR_TRAINING = "APPROVED_FOR_TRAINING"
    FROZEN = "FROZEN"
    SUPERSEDED = "SUPERSEDED"
    REJECTED = "REJECTED"


class LabelOrigin(StrEnum):
    HUMAN_VERIFIED = "HUMAN_VERIFIED"
    AUTHORITATIVE_SOURCE = "AUTHORITATIVE_SOURCE"
    EXECUTION_VERIFIED = "EXECUTION_VERIFIED"
    DETERMINISTICALLY_VERIFIED = "DETERMINISTICALLY_VERIFIED"
    SOURCE_ANNOTATED = "SOURCE_ANNOTATED"
    HEURISTIC_LABEL = "HEURISTIC_LABEL"
    SYNTHETIC_LABEL = "SYNTHETIC_LABEL"
    MODEL_GENERATED_LABEL = "MODEL_GENERATED_LABEL"
    UNVERIFIED = "UNVERIFIED"


class AnnotationStatus(StrEnum):
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CORRECTED = "CORRECTED"
    AMBIGUOUS = "AMBIGUOUS"
    DISPUTED = "DISPUTED"


class TrainingReadinessStatus(StrEnum):
    TRAINING_DATA_READY = "TRAINING_DATA_READY"
    PILOT_TRAINING_DATA_READY = "PILOT_TRAINING_DATA_READY"
    INSUFFICIENT_TRAINING_DATA = "INSUFFICIENT_TRAINING_DATA"
    ACQUISITION_PENDING = "ACQUISITION_PENDING"
    VALIDATION_PENDING = "VALIDATION_PENDING"


class DatasetLicense(DomainModel):
    spdx_id: str
    training_permitted: bool = False
    research_use_only: bool = True
    redistribution_permitted: bool = False
    attribution_required: bool = True
    notes: str = ""


class DatasetSource(DomainModel):
    source_id: str = Field(min_length=1)
    name: str
    target_component: IntelligenceComponent
    official_url: str = ""
    version: str = "unreleased"
    license: DatasetLicense
    approx_records: int | None = None
    approx_download_mb: float | None = None
    status: DatasetLifecycleState = DatasetLifecycleState.PROPOSED
    notes: str = ""


class DatasetAcquisitionApproval(DomainModel):
    approval_id: str = Field(default_factory=new_id, min_length=1)
    source_id: str
    source_url: str
    version: str
    license_spdx: str
    max_download_bytes: int = Field(ge=1)
    max_extracted_bytes: int = Field(ge=1)
    approved_by: str = Field(min_length=1)
    approved_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime = Field(default_factory=lambda: utc_now() + timedelta(hours=24))
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class TrainingRecord(DomainModel):
    record_id: str = Field(default_factory=new_id, min_length=1)
    component: IntelligenceComponent
    source_id: str
    group_id: str = Field(min_length=1)
    text: str = ""
    features: dict[str, Any] = Field(default_factory=dict)
    label: str | None = None
    label_origin: LabelOrigin = LabelOrigin.UNVERIFIED
    license_spdx: str = "unknown"
    is_synthetic: bool = False
    is_mock: bool = False
    human_reviewed: bool = False
    quarantined: bool = False
    quarantine_reasons: tuple[str, ...] = Field(default=())
    training_eligible: bool = False
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: datetime = Field(default_factory=utc_now)


class DataQualityFinding(DomainModel):
    record_id: str
    code: str
    severity: str
    message: str


class ContaminationFinding(DomainModel):
    code: str
    detail: str
    overlapping_ids: tuple[str, ...] = Field(default=())


class AnnotationReview(DomainModel):
    review_id: str = Field(default_factory=new_id, min_length=1)
    record_id: str
    reviewer: str = Field(min_length=1)
    status: AnnotationStatus
    corrected_label: str | None = None
    rationale: str = ""
    reviewed_at: datetime = Field(default_factory=utc_now)


class DatasetSplitManifest(DomainModel):
    dataset_version: str
    component: IntelligenceComponent
    seed: int = 42
    train_ids: tuple[str, ...] = Field(default=())
    val_ids: tuple[str, ...] = Field(default=())
    test_ids: tuple[str, ...] = Field(default=())
    train_groups: tuple[str, ...] = Field(default=())
    val_groups: tuple[str, ...] = Field(default=())
    test_groups: tuple[str, ...] = Field(default=())
    overlap_count: int = 0
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: datetime = Field(default_factory=utc_now)


class DatasetManifest(DomainModel):
    manifest_id: str = Field(default_factory=new_id, min_length=1)
    component: IntelligenceComponent
    version: str
    total_records: int = Field(ge=0)
    eligible_records: int = Field(ge=0)
    quarantined_records: int = Field(ge=0)
    synthetic_records: int = Field(ge=0)
    observed_records: int = Field(ge=0)
    human_reviewed_records: int = Field(ge=0)
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: datetime = Field(default_factory=utc_now)


class ComponentReadinessReport(DomainModel):
    component: IntelligenceComponent
    status: TrainingReadinessStatus
    total_records: int = Field(ge=0)
    eligible_records: int = Field(ge=0)
    target_minimum: int = Field(ge=1)
    synthetic_records: int = Field(ge=0)
    observed_records: int = Field(ge=0)
    human_reviewed_records: int = Field(ge=0)
    recommended_baseline: str = ""
    blockers: tuple[str, ...] = Field(default=())


class TrainingConfigContract(DomainModel):
    """Future Phase 10 training configuration contract (no execution in Phase 9)."""

    component: IntelligenceComponent
    dataset_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    proposed_model_family: str
    objective: str
    primary_metric: str
    seed: int = 42
    hardware_profile: str = "cpu_only"
    approved: bool = False
