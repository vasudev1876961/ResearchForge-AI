"""Typed domain contracts for Phase 10.0-10.2 model training & registry."""

from __future__ import annotations

from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

from pydantic import Field

from researchforge.core.models import DomainModel, new_id, utc_now


class TrainingLifecycleState(StrEnum):
    DRAFT = "DRAFT"
    DATA_VALIDATING = "DATA_VALIDATING"
    DATA_READY = "DATA_READY"
    CONFIG_VALIDATED = "CONFIG_VALIDATED"
    APPROVAL_PENDING = "APPROVAL_PENDING"
    APPROVED = "APPROVED"
    TRAINING = "TRAINING"
    INTERRUPTED = "INTERRUPTED"
    TRAINING_FAILED = "TRAINING_FAILED"
    TRAINED = "TRAINED"
    EVALUATING = "EVALUATING"
    EVALUATION_FAILED = "EVALUATION_FAILED"
    EVALUATED = "EVALUATED"
    REGISTERED = "REGISTERED"
    REJECTED = "REJECTED"
    PROMOTED = "PROMOTED"
    ARCHIVED = "ARCHIVED"


class ModelTrainingConfig(DomainModel):
    config_id: str = Field(default_factory=new_id, min_length=1)
    component: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    dataset_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    feature_schema_version: str = "1.0.0"
    model_family: str = Field(min_length=1)
    hyperparameters: dict[str, Any] = Field(default_factory=dict)
    random_seed: int = Field(default=42, ge=0)
    image_id: str = Field(
        default="sha256:839eca84b3be8ddef21d799967a87541d2cb63da8666ca38a6a75eea2fa114a1"
    )
    target_name: str = ""
    evaluation_protocol: str = "grouped_cv"


class TrainingApproval(DomainModel):
    approval_id: str = Field(default_factory=new_id, min_length=1)
    config_id: str
    config_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    component: str
    approved_by: str = Field(min_length=1)
    approved_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime = Field(default_factory=lambda: utc_now() + timedelta(hours=24))
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class TrainingProgress(DomainModel):
    run_id: str
    component: str
    candidate_index: int = Field(ge=0)
    total_candidates: int = Field(ge=1)
    fold_index: int = Field(ge=0)
    total_folds: int = Field(ge=1)
    elapsed_seconds: float = Field(ge=0.0)
    eta_seconds: float | None = None
    validation_score: float | None = None
    status: str = "RUNNING"


class ModelRegistryEntry(DomainModel):
    model_id: str = Field(default_factory=new_id, min_length=1)
    component: str
    model_family: str
    version: str
    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    dataset_version: str
    feature_schema_version: str = "1.0.0"
    metrics: dict[str, float] = Field(default_factory=dict)
    status: TrainingLifecycleState = TrainingLifecycleState.REGISTERED
    is_promoted: bool = False
    registered_at: datetime = Field(default_factory=utc_now)


class PredictorInferenceRequest(DomainModel):
    dataset_id: str
    n_samples: int = Field(ge=1)
    n_features: int = Field(ge=1)
    n_classes: int = Field(ge=2)
    model_family: str
    hyperparameters: dict[str, Any] = Field(default_factory=dict)
    random_seed: int = 42


class PredictorInferenceResult(DomainModel):
    predicted_metrics: dict[str, float] = Field(default_factory=dict)
    model_version: str = "deterministic_fallback"
    abstained: bool = False
    reason: str = ""
    limitations: str = "No trained model promoted; returning honest fallback."


class VerifierInferenceRequest(DomainModel):
    claim_text: str = Field(min_length=1)
    evidence_text: str = Field(min_length=1)
    source_doc_id: str = ""


class VerifierInferenceResult(DomainModel):
    predicted_label: str = "INSUFFICIENT_EVIDENCE"
    confidence: float | None = None
    abstained: bool = True
    model_version: str = "deterministic_fallback"
    source_doc_id: str = ""
    rationale: str = "No trained verifier promoted; deterministic fallback."
