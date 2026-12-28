"""Typed contracts for scientific experiment management, datasets & models (WP5.5-WP5.8)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field

from researchforge.core.models import DomainModel, new_id, utc_now


def canonical_sha256(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class ExperimentStatus(StrEnum):
    DRAFT = "DRAFT"
    VALIDATED = "VALIDATED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    QUEUED = "QUEUED"
    PREPARING = "PREPARING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
    FAILED = "FAILED"
    TIMED_OUT = "TIMED_OUT"
    RESOURCE_EXCEEDED = "RESOURCE_EXCEEDED"
    CANCELLED = "CANCELLED"
    VERIFICATION_FAILED = "VERIFICATION_FAILED"


class DatasetMetadata(DomainModel):
    dataset_id: str = Field(min_length=1, max_length=80)
    name: str
    version: str = Field(default="1.6.1")
    source: str = Field(default="sklearn.datasets")
    task_type: str = Field(default="classification")
    n_samples: int = Field(ge=1)
    n_features: int = Field(ge=1)
    n_classes: int = Field(ge=2)
    target_type: str = Field(default="categorical")
    license_tag: str = Field(default="BSD-3-Clause")
    missing_values: int = Field(default=0, ge=0)
    fingerprint_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class AlgorithmSpec(DomainModel):
    model_id: str = Field(min_length=1, max_length=80)
    algorithm_name: str
    framework: str = Field(default="scikit-learn")
    framework_version: str = Field(default="1.6.1")
    task_type: str = Field(default="classification")
    supports_random_seed: bool = True
    supports_probabilities: bool = True
    requires_scaling: bool = False
    default_params: dict[str, Any] = Field(default_factory=dict)
    allowed_params: tuple[str, ...] = Field(default=())
    limitations: str = ""


class ExperimentConfiguration(DomainModel):
    """Versioned canonical experiment configuration (WP5.15, WP5.16)."""

    dataset_id: str
    dataset_version: str = "1.6.1"
    model_id: str
    hyperparameters: dict[str, Any] = Field(default_factory=dict)
    test_size: float = Field(default=0.2, gt=0.0, lt=1.0)
    stratify: bool = True
    seed: int = Field(default=42, ge=0)
    metrics: tuple[str, ...] = Field(
        default=("accuracy", "balanced_accuracy", "macro_f1", "weighted_f1", "roc_auc")
    )
    image_digest: str = Field(
        default="sha256:839eca84b3be8ddef21d799967a87541d2cb63da8666ca38a6a75eea2fa114a1"
    )
    protocol_version: str = "1.0.0"

    @property
    def config_sha256(self) -> str:
        return canonical_sha256(self.model_dump(mode="json"))


class ExperimentRunRecord(DomainModel):
    run_id: str = Field(default_factory=new_id, min_length=1)
    group_id: str | None = None
    config: ExperimentConfiguration
    config_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: ExperimentStatus = ExperimentStatus.DRAFT
    is_mock: bool = False
    metrics: dict[str, Any] = Field(default_factory=dict)
    recomputed_metrics: dict[str, Any] = Field(default_factory=dict)
    metrics_verified: bool | None = None
    train_seconds: float | None = Field(default=None, ge=0.0)
    inference_seconds: float | None = Field(default=None, ge=0.0)
    wall_seconds: float | None = Field(default=None, ge=0.0)
    error: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class ExperimentGroup(DomainModel):
    group_id: str = Field(default_factory=new_id, min_length=1)
    name: str = Field(min_length=1, max_length=160)
    objective: str = Field(default="")
    datasets: tuple[str, ...] = Field(min_length=1)
    models: tuple[str, ...] = Field(min_length=1)
    seeds: tuple[int, ...] = Field(min_length=1)
    total_runs: int = Field(ge=1)
    max_wall_seconds_total: int = Field(ge=1)
    status: ExperimentStatus = ExperimentStatus.AWAITING_APPROVAL
    approval_granted: bool = False
    approved_by: str | None = None
    group_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: datetime = Field(default_factory=utc_now)


class MetricVerificationResult(DomainModel):
    run_id: str
    verified: bool
    tolerance: float
    discrepancies: dict[str, float] = Field(default_factory=dict)
    checked_metrics: tuple[str, ...] = Field(default=())


class AggregatedMetricSummary(DomainModel):
    dataset_id: str
    model_id: str
    metric_name: str
    n_success: int = Field(ge=0)
    n_failed: int = Field(ge=0)
    mean: float | None = None
    sample_std: float | None = None
    min_value: float | None = None
    max_value: float | None = None
    median: float | None = None


class ExperimentPredictorRecord(DomainModel):
    """Future ResearchForge Experiment Predictor record (observed only, WP5.41)."""

    record_id: str = Field(default_factory=new_id, min_length=1)
    dataset_id: str
    n_samples: int = Field(ge=1)
    n_features: int = Field(ge=1)
    n_classes: int = Field(ge=2)
    model_id: str
    config_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    observed_train_seconds: float | None = Field(default=None, ge=0.0)
    observed_wall_seconds: float | None = Field(default=None, ge=0.0)
    observed_accuracy: float | None = None
    observed_macro_f1: float | None = None
    completed: bool
    is_mock: bool = False
