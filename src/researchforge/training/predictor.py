"""Phase 10.1/10.2.1 Experiment Predictor schema, candidate registry, OOD check & inference."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from researchforge.training.contracts import (
    ModelRegistryEntry,
    PredictorInferenceRequest,
    PredictorInferenceResult,
)

PREDICTOR_FEATURE_SCHEMA_VERSION = "1.1.0"
PREDICTOR_TARGETS: tuple[str, ...] = (
    "accuracy",
    "macro_f1",
    "roc_auc",
    "train_seconds",
    "inference_seconds",
    "wall_seconds",
)

# Full pre-execution schema (zero target leakage)
PREDICTOR_FEATURES: tuple[str, ...] = (
    "n_samples",
    "n_features",
    "n_classes",
    "model_family",
    "C",
    "n_estimators",
    "max_depth",
    "kernel",
    "solver",
    "random_seed",
)

# Subset actually consumed by the initial Phase 10.1 scikit-learn pipeline
PREDICTOR_ACTIVE_FEATURES: tuple[str, ...] = (
    "n_samples",
    "n_features",
    "n_classes",
    "model_id",
)

KNOWN_PREDICTOR_DATASETS: frozenset[str] = frozenset({"breast_cancer", "wine", "digits", "iris"})
KNOWN_PREDICTOR_MODELS: frozenset[str] = frozenset(
    {"logistic_regression", "random_forest", "svm", "decision_tree", "dummy"}
)

PREDICTOR_DATASET_META: dict[str, tuple[int, int, int]] = {
    "breast_cancer": (569, 30, 2),
    "wine": (178, 13, 3),
    "digits": (1797, 64, 10),
    "iris": (150, 4, 3),
}

# Full candidate registry (Protocol A/B + baselines)
PREDICTOR_CANDIDATES: tuple[dict[str, Any], ...] = (
    {"name": "global_median", "family": "global_median", "params": {}},
    {"name": "model_family_median", "family": "model_family_median", "params": {}},
    {"name": "ridge_0.1", "family": "ridge", "params": {"alpha": 0.1}},
    {"name": "ridge_1.0", "family": "ridge", "params": {"alpha": 1.0}},
    {"name": "ridge_10.0", "family": "ridge", "params": {"alpha": 10.0}},
    {
        "name": "rf_100",
        "family": "random_forest",
        "params": {"n_estimators": 100, "max_depth": 5, "n_jobs": 1, "random_state": 42},
    },
    {
        "name": "rf_200",
        "family": "random_forest",
        "params": {"n_estimators": 200, "max_depth": None, "n_jobs": 1, "random_state": 42},
    },
    {
        "name": "gb_100",
        "family": "gradient_boosting",
        "params": {
            "n_estimators": 100,
            "learning_rate": 0.1,
            "max_depth": 3,
            "random_state": 42,
        },
    },
    {
        "name": "et_100",
        "family": "extra_trees",
        "params": {"n_estimators": 100, "max_depth": None, "n_jobs": 1, "random_state": 42},
    },
)

# Exact 4-candidate subset executed in the initial Phase 10.1 run
PREDICTOR_PHASE10_1_CANDIDATE_NAMES: tuple[str, ...] = (
    "ridge_1.0",
    "rf_100",
    "gb_100",
    "et_100",
)

PREDICTOR_ACTIVE_CANDIDATES: tuple[dict[str, Any], ...] = tuple(
    c for c in PREDICTOR_CANDIDATES if c["name"] in PREDICTOR_PHASE10_1_CANDIDATE_NAMES
)


def resolve_predictor_candidates(candidate_set: str = "full") -> tuple[dict[str, Any], ...]:
    """Single source of truth for dry-run and execution candidate selection."""
    if candidate_set == "full":
        return PREDICTOR_CANDIDATES
    if candidate_set == "phase10_1":
        return PREDICTOR_ACTIVE_CANDIDATES
    raise ValueError(f"Unknown predictor candidate_set: {candidate_set!r}")


def filter_predictor_eligible_records(
    rows: Sequence[dict[str, Any]],
    *,
    target: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split records into (eligible, excluded) using the exact target presence rule."""
    key = f"observed_{target}"
    eligible: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for row in rows:
        feats = row.get("features", {})
        if isinstance(feats, dict) and feats.get(key) is not None:
            eligible.append(row)
        else:
            excluded.append(row)
    return eligible, excluded


def build_predictor_dry_run_plan(
    *,
    n_records: int | None = None,
    n_folds_lodo: int = 4,
    targets: tuple[str, ...] = ("macro_f1", "train_seconds"),
    candidate_set: str = "full",
) -> dict[str, Any]:
    """Compute exact candidate x target x fold fit count from the shared registry."""
    candidates = resolve_predictor_candidates(candidate_set)
    per_target_defaults = {"macro_f1": 204, "train_seconds": 241}
    records_by_target = {
        t: (n_records if n_records is not None else per_target_defaults.get(t, 204))
        for t in targets
    }
    total_fits = len(candidates) * len(targets) * n_folds_lodo
    return {
        "component": "EXPERIMENT_PREDICTOR",
        "feature_schema_version": PREDICTOR_FEATURE_SCHEMA_VERSION,
        "active_features": list(PREDICTOR_ACTIVE_FEATURES),
        "candidate_set": candidate_set,
        "candidate_names": [str(c["name"]) for c in candidates],
        "records": sum(records_by_target.values()) if len(targets) == 1 else records_by_target,
        "records_by_target": records_by_target,
        "targets": list(targets),
        "candidates": len(candidates),
        "folds_lodo": n_folds_lodo,
        "total_planned_fits": total_fits,
        "estimated_cpu_seconds": round(total_fits * 0.1, 1),
        "estimated_storage_mb": 2.5,
        "protocol": (
            "Leave-one-dataset-out (Protocol B, 4 dataset families); "
            "exploratory until nested/external validation"
        ),
    }


def check_predictor_ood(request: PredictorInferenceRequest) -> tuple[bool, str]:
    """Return (is_ood, reason) restricting predictions to classical tabular scope."""
    reasons: list[str] = []
    if request.dataset_id not in KNOWN_PREDICTOR_DATASETS:
        reasons.append(f"unseen dataset_id={request.dataset_id!r}")
    if request.model_family not in KNOWN_PREDICTOR_MODELS:
        reasons.append(f"unseen model_family={request.model_family!r}")
    if request.n_samples > 5000 or request.n_features > 200 or request.n_classes > 20:
        reasons.append("feature/sample/class dimensions outside training envelope")
    if reasons:
        return True, "Out-of-distribution input: " + "; ".join(reasons) + "."
    return False, ""


def predictor_fallback_infer(request: PredictorInferenceRequest) -> PredictorInferenceResult:
    """Honest abstaining fallback when no trained predictor model is promoted."""
    is_ood, ood_reason = check_predictor_ood(request)
    reason = (
        ood_reason
        if is_ood
        else (
            f"No promoted Experiment Predictor model available for "
            f"{request.dataset_id}/{request.model_family}."
        )
    )
    return PredictorInferenceResult(
        predicted_metrics={},
        model_version="deterministic_fallback",
        abstained=True,
        reason=reason,
        limitations=(
            "Trained Experiment Predictor is disabled by default until final refit, "
            "artifact verification, and explicit promotion."
        ),
    )


def predictor_infer(
    request: PredictorInferenceRequest,
    *,
    model_entry: ModelRegistryEntry | None = None,
) -> PredictorInferenceResult:
    """Typed Predictor inference enforcing promotion gate, OOD check, and fallback."""
    if model_entry is None or not model_entry.is_promoted:
        return predictor_fallback_infer(request)
    is_ood, ood_reason = check_predictor_ood(request)
    if is_ood:
        return PredictorInferenceResult(
            predicted_metrics={},
            model_version=model_entry.version,
            abstained=True,
            reason=ood_reason,
            limitations="Restricted to compatible classical tabular classification datasets.",
        )
    return PredictorInferenceResult(
        predicted_metrics={},
        model_version=model_entry.version,
        abstained=True,
        reason="No verified local model artifact loaded in host process (Docker-only sklearn).",
        limitations="Uncalibrated estimates disabled; execute inference inside verified sandbox.",
    )
