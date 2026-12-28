"""Typed domain contracts for leakage-safe hyperparameter optimization (WP6.23-WP6.30)."""

from __future__ import annotations

from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

from pydantic import Field

from researchforge.core.models import DomainModel, new_id, utc_now
from researchforge.experiments.contracts import canonical_sha256


class OptimizationDirection(StrEnum):
    MAXIMIZE = "MAXIMIZE"
    MINIMIZE = "MINIMIZE"


class ParameterDistribution(StrEnum):
    INT_UNIFORM = "INT_UNIFORM"
    FLOAT_UNIFORM = "FLOAT_UNIFORM"
    FLOAT_LOG_UNIFORM = "FLOAT_LOG_UNIFORM"
    CATEGORICAL = "CATEGORICAL"
    FIXED = "FIXED"


class TrialStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    INFEASIBLE = "INFEASIBLE"
    PRUNED = "PRUNED"
    CANCELLED = "CANCELLED"


class StudyStatus(StrEnum):
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    CANCELLED = "CANCELLED"


class SearchParameter(DomainModel):
    """Non-executable, strictly bounded hyperparameter dimension."""

    name: str = Field(min_length=1)
    distribution: ParameterDistribution
    low: float | None = None
    high: float | None = None
    choices: tuple[Any, ...] = Field(default=())
    fixed_value: Any = None
    condition_param: str | None = None
    condition_value: Any = None


class SearchSpace(DomainModel):
    model_id: str = Field(min_length=1)
    version: str = "1.0.0"
    parameters: tuple[SearchParameter, ...] = Field(min_length=1)
    description: str = ""

    @property
    def space_sha256(self) -> str:
        return canonical_sha256(self.model_dump(mode="json"))


class OptimizationObjective(DomainModel):
    metric_name: str = Field(default="macro_f1")
    direction: OptimizationDirection = OptimizationDirection.MAXIMIZE
    evaluation_partition: str = Field(default="validation")


class TrialBudget(DomainModel):
    max_trials: int = Field(default=10, ge=1, le=200)
    max_total_wall_seconds: int = Field(default=600, ge=10)
    max_per_trial_seconds: int = Field(default=60, ge=5, le=120)
    max_failed_trials: int = Field(default=5, ge=0)
    max_consecutive_failures: int = Field(default=3, ge=1)
    max_artifact_bytes: int = Field(default=50 * 1024 * 1024, ge=1024)


class OptimizationConstraint(DomainModel):
    max_train_seconds: float | None = Field(default=None, gt=0.0)
    max_inference_seconds: float | None = Field(default=None, gt=0.0)
    min_validation_macro_f1: float | None = Field(default=None, ge=0.0, le=1.0)


class OptimizationStudy(DomainModel):
    study_id: str = Field(default_factory=new_id, min_length=1)
    name: str = Field(min_length=1, max_length=160)
    dataset_id: str
    model_id: str
    strategy_name: str = Field(default="random_search")
    search_space: SearchSpace
    space_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    objective: OptimizationObjective = Field(default_factory=OptimizationObjective)
    budget: TrialBudget = Field(default_factory=TrialBudget)
    constraints: OptimizationConstraint = Field(default_factory=OptimizationConstraint)
    study_seed: int = Field(default=42, ge=0)
    split_seed: int = Field(default=42, ge=0)
    status: StudyStatus = StudyStatus.AWAITING_APPROVAL
    approval_granted: bool = False
    approved_by: str | None = None
    study_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: datetime = Field(default_factory=utc_now)


class OptimizationTrial(DomainModel):
    trial_id: str = Field(default_factory=new_id, min_length=1)
    study_id: str
    trial_number: int = Field(ge=0)
    params: dict[str, Any] = Field(default_factory=dict)
    params_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: TrialStatus = TrialStatus.PENDING
    objective_value: float | None = None
    validation_metrics: dict[str, Any] = Field(default_factory=dict)
    train_seconds: float | None = Field(default=None, ge=0.0)
    inference_seconds: float | None = Field(default=None, ge=0.0)
    wall_seconds: float | None = Field(default=None, ge=0.0)
    feasible: bool = True
    error: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class OptimizationApproval(DomainModel):
    """Bounded dynamic-trial authorization scoped to dataset, space & budget (WP6.42)."""

    approval_id: str = Field(default_factory=new_id, min_length=1)
    study_id: str
    study_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    space_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    dataset_id: str
    model_id: str
    strategy_name: str
    max_trials: int = Field(ge=1)
    image_id: str
    network_disabled: bool = True
    approved_by: str = Field(min_length=1)
    approved_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime = Field(default_factory=lambda: utc_now() + timedelta(hours=24))
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class OptimizationResult(DomainModel):
    study_id: str
    best_trial_id: str | None = None
    best_objective_value: float | None = None
    best_params: dict[str, Any] = Field(default_factory=dict)
    n_completed: int = Field(ge=0)
    n_failed: int = Field(ge=0)
    n_infeasible: int = Field(ge=0)
    selection_partition: str = "validation"


class ParetoPoint(DomainModel):
    trial_id: str
    objective_value: float
    cost_value: float
    dominated: bool = False


class RouterTrainingRecord(DomainModel):
    """Observed strategy-selection record for future ResearchForge Router (WP6.62)."""

    record_id: str = Field(default_factory=new_id, min_length=1)
    task_category: str = "hyperparameter_optimization"
    available_strategies: tuple[str, ...] = Field(default=())
    selected_strategy: str
    selection_mechanism: str = "manual_benchmark"
    budget_trials: int = Field(ge=1)
    best_observed_value: float | None = None
    is_mock: bool = False
    human_reviewed: bool = False
    training_eligible: bool = False
    recorded_at: datetime = Field(default_factory=utc_now)
