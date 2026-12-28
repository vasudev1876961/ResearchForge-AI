"""Built-in dataset and scientific algorithm registries (WP5.7, WP5.11-WP5.13)."""

from __future__ import annotations

from typing import Any

from researchforge.core.errors import ValidationError
from researchforge.experiments.contracts import AlgorithmSpec, DatasetMetadata, canonical_sha256


def _ds(ds_id: str, name: str, n_samples: int, n_features: int, n_classes: int) -> DatasetMetadata:
    fp = canonical_sha256(
        {
            "dataset_id": ds_id,
            "source": "sklearn.datasets",
            "version": "1.6.1",
            "n_samples": n_samples,
            "n_features": n_features,
            "n_classes": n_classes,
        }
    )
    return DatasetMetadata(
        dataset_id=ds_id,
        name=name,
        n_samples=n_samples,
        n_features=n_features,
        n_classes=n_classes,
        fingerprint_sha256=fp,
    )


BUILTIN_DATASETS: dict[str, DatasetMetadata] = {
    "breast_cancer": _ds("breast_cancer", "Breast Cancer Wisconsin Diagnostic", 569, 30, 2),
    "wine": _ds("wine", "Wine Recognition", 178, 13, 3),
    "digits": _ds("digits", "Optical Recognition of Handwritten Digits", 1797, 64, 10),
    "iris": _ds("iris", "Iris Flower (smoke-test only)", 150, 4, 3),
}

SCIENTIFIC_ALGORITHMS: dict[str, AlgorithmSpec] = {
    "logistic_regression": AlgorithmSpec(
        model_id="logistic_regression",
        algorithm_name="LogisticRegression",
        supports_random_seed=True,
        supports_probabilities=True,
        requires_scaling=True,
        default_params={"C": 1.0, "max_iter": 1000},
        allowed_params=("C", "max_iter", "penalty", "solver"),
        limitations="Linear decision boundary; sensitive to feature scaling.",
    ),
    "random_forest": AlgorithmSpec(
        model_id="random_forest",
        algorithm_name="RandomForestClassifier",
        supports_random_seed=True,
        supports_probabilities=True,
        requires_scaling=False,
        default_params={"n_estimators": 100, "max_depth": None},
        allowed_params=("n_estimators", "max_depth", "min_samples_split", "min_samples_leaf"),
        limitations="Higher memory/time than linear models; uncalibrated probabilities possible.",
    ),
    "svm": AlgorithmSpec(
        model_id="svm",
        algorithm_name="SVC",
        supports_random_seed=True,
        supports_probabilities=True,
        requires_scaling=True,
        default_params={"C": 1.0, "kernel": "rbf", "probability": True},
        allowed_params=("C", "kernel", "gamma", "probability"),
        limitations="O(n^2)-O(n^3) scaling; probability=True uses internal CV.",
    ),
    "decision_tree": AlgorithmSpec(
        model_id="decision_tree",
        algorithm_name="DecisionTreeClassifier",
        supports_random_seed=True,
        supports_probabilities=True,
        requires_scaling=False,
        default_params={"max_depth": None},
        allowed_params=("max_depth", "min_samples_split", "criterion"),
        limitations="High variance; prone to overfitting without depth limits.",
    ),
    "dummy": AlgorithmSpec(
        model_id="dummy",
        algorithm_name="DummyClassifier",
        supports_random_seed=True,
        supports_probabilities=True,
        requires_scaling=False,
        default_params={"strategy": "most_frequent"},
        allowed_params=("strategy",),
        limitations="Non-informative baseline reference only.",
    ),
}


def get_dataset(dataset_id: str) -> DatasetMetadata:
    key = dataset_id.strip().lower()
    if key not in BUILTIN_DATASETS:
        raise ValidationError(f"Unknown or unapproved dataset: '{dataset_id}'.")
    return BUILTIN_DATASETS[key]


def get_algorithm(model_id: str) -> AlgorithmSpec:
    key = model_id.strip().lower()
    if key not in SCIENTIFIC_ALGORITHMS:
        raise ValidationError(f"Unknown or unapproved algorithm: '{model_id}'.")
    return SCIENTIFIC_ALGORITHMS[key]


def validate_model_config(model_id: str, hyperparameters: dict[str, Any]) -> list[str]:
    """Validate hyperparameter names and basic value bounds without dynamic imports."""
    spec = get_algorithm(model_id)
    errors: list[str] = []
    allowed = set(spec.allowed_params)
    for k, v in hyperparameters.items():
        if k not in allowed:
            errors.append(f"Unsupported hyperparameter '{k}' for '{model_id}'.")
            continue
        if k == "C" and (not isinstance(v, (int, float)) or v <= 0):
            errors.append(f"Hyperparameter 'C' must be > 0 (got {v!r}).")
        if k in {"max_iter", "n_estimators"} and (not isinstance(v, int) or v <= 0):
            errors.append(f"Hyperparameter '{k}' must be a positive int (got {v!r}).")
        if k == "max_depth" and v is not None and (not isinstance(v, int) or v <= 0):
            errors.append(f"Hyperparameter 'max_depth' must be None or positive int (got {v!r}).")
    return errors
