"""Unit tests for Phase 5 registries, matrix, lifecycle, metrics, and aggregation."""

from __future__ import annotations

from pathlib import Path

import pytest

from researchforge.core.errors import ValidationError, WorkflowTransitionError
from researchforge.experiments import (
    MVP_BENCHMARK_DATASETS,
    MVP_BENCHMARK_MODELS,
    MVP_BENCHMARK_SEEDS,
    ExperimentConfiguration,
    ExperimentPredictorRecord,
    ExperimentRunRecord,
    ExperimentStatus,
    aggregate_experiment_runs,
    compute_classification_metrics,
    expand_experiment_matrix,
    get_algorithm,
    get_dataset,
    load_predictions_csv,
    template_sha256,
    validate_experiment_transition,
    validate_model_config,
    verify_reported_metrics,
)

pytestmark = pytest.mark.unit


def test_registries_and_hyperparameter_validation() -> None:
    ds = get_dataset("breast_cancer")
    assert ds.n_samples == 569 and ds.n_features == 30 and ds.n_classes == 2
    assert len(ds.fingerprint_sha256) == 64

    with pytest.raises(ValidationError):
        get_dataset("nonexistent_dataset")

    alg = get_algorithm("logistic_regression")
    assert alg.requires_scaling is True
    with pytest.raises(ValidationError):
        get_algorithm("evil_arbitrary_import.Class")

    assert validate_model_config("logistic_regression", {"C": 0.5, "max_iter": 500}) == []
    errs = validate_model_config(
        "logistic_regression", {"C": -1, "max_iter": 0, "unknown_param": 1}
    )
    assert len(errs) == 3
    assert validate_model_config("random_forest", {"max_depth": 0})


def test_matrix_expansion_hash_stability_and_lifecycle() -> None:
    c1 = ExperimentConfiguration(dataset_id="wine", model_id="svm", seed=42)
    c2 = ExperimentConfiguration(dataset_id="wine", model_id="svm", seed=42)
    c3 = ExperimentConfiguration(dataset_id="wine", model_id="svm", seed=123)
    assert c1.config_sha256 == c2.config_sha256
    assert c1.config_sha256 != c3.config_sha256

    group, runs = expand_experiment_matrix(
        name="mvp-3x3x3",
        datasets=MVP_BENCHMARK_DATASETS,
        models=MVP_BENCHMARK_MODELS,
        seeds=MVP_BENCHMARK_SEEDS,
    )
    assert group.total_runs == 27
    assert len(runs) == 27
    assert len({r.config_sha256 for r in runs}) == 27
    assert group.status == ExperimentStatus.AWAITING_APPROVAL
    assert len(template_sha256()) == 64

    # Combinatorial guard
    with pytest.raises(ValidationError):
        expand_experiment_matrix(
            name="too-big",
            datasets=MVP_BENCHMARK_DATASETS,
            models=MVP_BENCHMARK_MODELS,
            seeds=(1, 2, 3, 4),
            max_group_size=10,
        )

    validate_experiment_transition(ExperimentStatus.DRAFT, ExperimentStatus.VALIDATED)
    with pytest.raises(WorkflowTransitionError):
        validate_experiment_transition(ExperimentStatus.FAILED, ExperimentStatus.RUNNING)


def test_independent_metric_recomputation_and_aggregation() -> None:
    y_true = [0, 0, 1, 1, 1]
    y_pred = [0, 1, 1, 1, 0]
    m = compute_classification_metrics(y_true, y_pred)
    assert m["accuracy"] == pytest.approx(0.6)
    assert m["macro_f1"] == pytest.approx(0.583333, abs=1e-5)

    ok = verify_reported_metrics(run_id="r1", reported=m, y_true=y_true, y_pred=y_pred)
    assert ok.verified is True

    bad = verify_reported_metrics(
        run_id="r2", reported={**m, "accuracy": 0.99}, y_true=y_true, y_pred=y_pred
    )
    assert bad.verified is False
    assert "accuracy" in bad.discrepancies

    cfg = ExperimentConfiguration(dataset_id="iris", model_id="logistic_regression", seed=42)
    r_ok1 = ExperimentRunRecord(
        config=cfg,
        config_sha256=cfg.config_sha256,
        status=ExperimentStatus.COMPLETED,
        metrics={"accuracy": 0.90},
    )
    cfg2 = cfg.model_copy(update={"seed": 123})
    r_ok2 = ExperimentRunRecord(
        config=cfg2,
        config_sha256=cfg2.config_sha256,
        status=ExperimentStatus.COMPLETED,
        metrics={"accuracy": 0.94},
    )
    cfg3 = cfg.model_copy(update={"seed": 2026})
    r_fail = ExperimentRunRecord(
        config=cfg3,
        config_sha256=cfg3.config_sha256,
        status=ExperimentStatus.FAILED,
    )
    aggs = aggregate_experiment_runs([r_ok1, r_ok2, r_fail], metric_names=("accuracy",))
    assert aggs[0].n_success == 2
    assert aggs[0].n_failed == 1
    assert aggs[0].mean == pytest.approx(0.92)
    assert aggs[0].sample_std is not None and aggs[0].sample_std > 0

    assert (
        ExperimentPredictorRecord(
            dataset_id="iris",
            n_samples=150,
            n_features=4,
            n_classes=3,
            model_id="logistic_regression",
            config_sha256=cfg.config_sha256,
            completed=True,
        ).completed
        is True
    )


def test_load_predictions_csv_and_matrix_validation(tmp_path: Path) -> None:
    p = tmp_path / "preds.csv"
    p.write_text("sample_index,y_true,y_pred\n0,0,0\n1,1,1\n2,1,0\n", encoding="utf-8")
    yt, yp, yprob = load_predictions_csv(p)
    assert yt == [0, 1, 1] and yp == [0, 1, 0] and yprob is None

    p_prob = tmp_path / "preds_prob.csv"
    p_prob.write_text(
        "sample_index,y_true,y_pred,prob_class_0,prob_class_1\n"
        "0,0,0,0.9,0.1\n1,1,1,0.2,0.8\n2,1,0,0.6,0.4\n",
        encoding="utf-8",
    )
    yt2, yp2, yprob2 = load_predictions_csv(p_prob)
    assert yt2 == [0, 1, 1] and yp2 == [0, 1, 0] and yprob2 is not None and len(yprob2) == 3

    empty = tmp_path / "empty.csv"
    empty.write_text("sample_index,y_true,y_pred\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_predictions_csv(empty)

    with pytest.raises(ValidationError):
        expand_experiment_matrix(name="bad", datasets=(), models=("svm",), seeds=(42,))
    with pytest.raises(ValidationError):
        expand_experiment_matrix(
            name="dup", datasets=("iris", "iris"), models=("svm",), seeds=(42,)
        )
    with pytest.raises(ValidationError):
        expand_experiment_matrix(name="dups", datasets=("iris",), models=("svm",), seeds=(42, 42))
