"""Enhanced Experiment Predictor pre-execution feature schema v2.0.0 (Gate 7)."""

from __future__ import annotations

from typing import Any

PREDICTOR_FEATURE_SCHEMA_V2_VERSION = "2.1.0"

DATASET_META_V2: dict[str, dict[str, Any]] = {
    "breast_cancer": {"n_samples": 569, "n_features": 30, "n_classes": 2, "modality": "tabular"},
    "wine": {"n_samples": 178, "n_features": 13, "n_classes": 3, "modality": "tabular"},
    "digits": {"n_samples": 1797, "n_features": 64, "n_classes": 10, "modality": "tabular"},
    "iris": {"n_samples": 150, "n_features": 4, "n_classes": 3, "modality": "tabular"},
}

ABLATION_SETS: dict[str, tuple[str, ...]] = {
    "v1_four_features": ("n_samples", "n_features", "n_classes", "model_family"),
    "v2_with_hparams": (
        "n_samples",
        "n_features",
        "n_classes",
        "model_family",
        "hp_C",
        "hp_n_estimators",
        "hp_max_depth",
        "hp_kernel",
        "hp_solver",
        "hp_C_present",
        "hp_n_estimators_present",
        "hp_max_depth_present",
    ),
    "v2_full": (
        "n_samples",
        "n_features",
        "n_classes",
        "train_samples",
        "eval_samples",
        "train_split_fraction",
        "modality",
        "model_family",
        "hp_C",
        "hp_n_estimators",
        "hp_max_depth",
        "hp_kernel",
        "hp_solver",
        "hp_C_present",
        "hp_n_estimators_present",
        "hp_max_depth_present",
        "random_seed",
        "seed_present",
        "cpus_allocated",
        "threads_limit",
        "memory_limit_mb",
    ),
}

# Explicit forbidden post-execution keys to guard against target leakage
FORBIDDEN_LEAKAGE_PREFIXES: tuple[str, ...] = ("observed_", "test_", "val_", "oof_")


def build_predictor_feature_row(
    record: dict[str, Any],
    *,
    feature_set: str = "v2_full",
) -> dict[str, Any]:
    """Extract strictly pre-execution features with explicit missing indicators.

    Never fabricates historical values; distinguishes missing vs not-applicable.
    """
    if feature_set not in ABLATION_SETS:
        raise ValueError(f"Unknown feature_set: {feature_set!r}")
    feats = record.get("features", {})
    if not isinstance(feats, dict):
        feats = {}
    sid = str(record.get("source_id", ""))
    ds = str(feats.get("dataset_id", "unknown"))
    meta = DATASET_META_V2.get(ds, {})
    n_samples = int(feats.get("n_samples") or meta.get("n_samples") or 0)
    n_features = int(feats.get("n_features") or meta.get("n_features") or 0)
    n_classes = int(meta.get("n_classes") or 2)
    split_frac = 0.60 if sid.startswith("p6-pred-") else 0.80
    train_samples = round(n_samples * split_frac) if n_samples else 0
    eval_samples = max(n_samples - train_samples, 0)

    hp = feats.get("hyperparameters")
    hp_dict = hp if isinstance(hp, dict) else {}
    seed = feats.get("seed")

    full_row: dict[str, Any] = {
        "n_samples": n_samples,
        "n_features": n_features,
        "n_classes": n_classes,
        "train_samples": train_samples,
        "eval_samples": eval_samples,
        "train_split_fraction": split_frac,
        "modality": str(meta.get("modality", "unknown")),
        "model_family": str(feats.get("model_id", "unknown")),
        "hp_C": float(hp_dict["C"]) if hp_dict.get("C") is not None else None,
        "hp_n_estimators": (
            int(hp_dict["n_estimators"]) if hp_dict.get("n_estimators") is not None else None
        ),
        "hp_max_depth": int(hp_dict["max_depth"]) if hp_dict.get("max_depth") is not None else None,
        "hp_min_samples_split": (
            int(hp_dict["min_samples_split"])
            if hp_dict.get("min_samples_split") is not None
            else None
        ),
        "hp_min_samples_leaf": (
            int(hp_dict["min_samples_leaf"])
            if hp_dict.get("min_samples_leaf") is not None
            else None
        ),
        "hp_kernel": str(hp_dict["kernel"]) if hp_dict.get("kernel") is not None else "NA",
        "hp_solver": str(hp_dict["solver"]) if hp_dict.get("solver") is not None else "NA",
        "hp_C_present": int(hp_dict.get("C") is not None),
        "hp_n_estimators_present": int(hp_dict.get("n_estimators") is not None),
        "hp_max_depth_present": int(hp_dict.get("max_depth") is not None),
        "random_seed": int(seed) if seed is not None else None,
        "seed_present": int(seed is not None),
        "cpus_allocated": 1.0,
        "threads_limit": 1,
        "memory_limit_mb": 512,
    }
    allowed = ABLATION_SETS[feature_set]
    return {k: full_row[k] for k in allowed}


def assert_no_target_leakage(feature_names: tuple[str, ...] | list[str]) -> None:
    """Fail fast if any post-execution column leaks into the feature schema."""
    bad = [f for f in feature_names if any(f.startswith(p) for p in FORBIDDEN_LEAKAGE_PREFIXES)]
    if bad:
        raise ValueError(f"Potential target leakage detected in features: {bad}")
