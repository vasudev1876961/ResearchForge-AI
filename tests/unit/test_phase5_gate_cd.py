"""Unit tests for Phase 5 Gate C (approvals, scheduler) and Gate D (metrics, probabilities)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from researchforge.core.errors import SecurityError
from researchforge.core.models import utc_now
from researchforge.experiments import (
    APPROVED_IMAGE_ID,
    ExperimentRunRecord,
    ExperimentStatus,
    ExperimentStore,
    aggregate_experiment_runs,
    compute_binary_roc_auc,
    compute_classification_metrics,
    compute_confusion_matrix,
    compute_log_loss,
    compute_multiclass_roc_auc_ovr_macro,
    create_group_approval,
    expand_experiment_matrix,
    template_sha256,
    validate_probabilities,
    verify_group_approval_for_run,
    verify_reported_metrics,
)


def test_binary_roc_auc_exact_and_tied_scores() -> None:
    assert compute_binary_roc_auc([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9]) == pytest.approx(1.0)
    assert compute_binary_roc_auc([0, 0, 1, 1], [0.9, 0.8, 0.2, 0.1]) == pytest.approx(0.0)
    # All tied scores -> 0.5
    assert compute_binary_roc_auc([0, 1, 0, 1], [0.5, 0.5, 0.5, 0.5]) == pytest.approx(0.5)
    # Mixed ties: y=[0, 1, 0, 1], scores=[0.2, 0.5, 0.5, 0.8]
    # Ranks: 0.2->1, 0.5->2.5, 0.5->2.5, 0.8->4 -> pos_rank_sum=6.5, U=6.5-3=3.5, AUC=3.5/4=0.875
    assert compute_binary_roc_auc([0, 1, 0, 1], [0.2, 0.5, 0.5, 0.8]) == pytest.approx(0.875)
    # Single class -> None
    assert compute_binary_roc_auc([1, 1, 1], [0.1, 0.5, 0.9]) is None


def test_multiclass_roc_auc_log_loss_and_confusion_matrix() -> None:
    y_true = [0, 1, 2, 0, 1, 2]
    y_pred = [0, 1, 2, 0, 2, 2]
    y_prob = [
        [0.9, 0.05, 0.05],
        [0.05, 0.9, 0.05],
        [0.05, 0.05, 0.9],
        [0.8, 0.1, 0.1],
        [0.1, 0.4, 0.5],
        [0.05, 0.15, 0.8],
    ]
    auc = compute_multiclass_roc_auc_ovr_macro(y_true, y_prob, [0, 1, 2])
    assert auc is not None
    assert 0.95 <= auc <= 1.0

    ll = compute_log_loss(y_true, y_prob, [0, 1, 2])
    assert 0.0 < ll < 0.5

    # Exact hard 0.0/1.0 probability clipping matches sklearn >= 1.5 (finfo(float).eps)
    ll_hard_wrong = compute_log_loss([0, 1], [[1.0, 0.0], [1.0, 0.0]], [0, 1])
    assert ll_hard_wrong == pytest.approx(18.02182669, abs=1e-5)

    cm = compute_confusion_matrix(y_true, y_pred, [0, 1, 2])
    assert cm == [[2, 0, 0], [0, 1, 1], [0, 0, 2]]

    m = compute_classification_metrics(y_true, y_pred, y_prob=y_prob)
    assert "roc_auc" in m and "log_loss" in m and "precision_macro" in m
    v = verify_reported_metrics(
        run_id="r1",
        reported=m,
        y_true=y_true,
        y_pred=y_pred,
        y_prob=y_prob,
    )
    assert v.verified is True
    assert "roc_auc" in v.checked_metrics
    assert "log_loss" in v.checked_metrics


def test_validate_probabilities_rejects_bad_inputs() -> None:
    with pytest.raises(ValueError, match="row count"):
        validate_probabilities([[0.5, 0.5]], n_samples=2, n_classes=2)
    with pytest.raises(ValueError, match="length"):
        validate_probabilities([[1.0]], n_samples=1, n_classes=2)
    with pytest.raises(ValueError, match="Invalid probability"):
        validate_probabilities([[float("nan"), 0.5]], n_samples=1, n_classes=2)
    with pytest.raises(ValueError, match="sums to"):
        validate_probabilities([[0.3, 0.3]], n_samples=1, n_classes=2)


def test_group_approval_binding_and_replay_protection() -> None:
    group, runs = expand_experiment_matrix(
        name="approval-test",
        datasets=("iris",),
        models=("logistic_regression",),
        seeds=(42, 123),
    )
    approval = create_group_approval(group, runs, approved_by="reviewer-1")
    tmpl = template_sha256()

    # Happy path
    verify_group_approval_for_run(
        approval,
        group,
        runs[0],
        consumed_run_ids=set(),
        current_template_sha256=tmpl,
        current_image_id=APPROVED_IMAGE_ID,
    )

    # Replay rejected
    with pytest.raises(SecurityError, match="replay"):
        verify_group_approval_for_run(
            approval,
            group,
            runs[0],
            consumed_run_ids={runs[0].run_id},
            current_template_sha256=tmpl,
            current_image_id=APPROVED_IMAGE_ID,
        )

    # Template hash mismatch rejected
    with pytest.raises(SecurityError, match="template hash"):
        verify_group_approval_for_run(
            approval,
            group,
            runs[0],
            consumed_run_ids=set(),
            current_template_sha256="0" * 64,
            current_image_id=APPROVED_IMAGE_ID,
        )

    # Image ID mismatch rejected
    with pytest.raises(SecurityError, match="image ID"):
        verify_group_approval_for_run(
            approval,
            group,
            runs[0],
            consumed_run_ids=set(),
            current_template_sha256=tmpl,
            current_image_id="sha256:deadbeef",
        )

    # Expired approval rejected
    expired = approval.model_copy(update={"expires_at": utc_now() - timedelta(minutes=1)})
    with pytest.raises(SecurityError, match="expired"):
        verify_group_approval_for_run(
            expired,
            group,
            runs[0],
            consumed_run_ids=set(),
            current_template_sha256=tmpl,
            current_image_id=APPROVED_IMAGE_ID,
        )


def test_aggregation_single_run_std_is_none() -> None:
    _, runs = expand_experiment_matrix(
        name="single-agg",
        datasets=("iris",),
        models=("logistic_regression",),
        seeds=(42,),
    )
    completed: ExperimentRunRecord = runs[0].model_copy(
        update={"status": ExperimentStatus.COMPLETED, "metrics": {"accuracy": 0.95}}
    )
    aggs = aggregate_experiment_runs([completed], metric_names=("accuracy",))
    assert len(aggs) == 1
    assert aggs[0].mean == pytest.approx(0.95)
    assert aggs[0].sample_std is None


def test_experiment_store_approval_persistence_and_transitions(tmp_path: Path) -> None:
    store = ExperimentStore(tmp_path / "exp.db")
    store.initialize()
    try:
        group, runs = expand_experiment_matrix(
            name="persist-test",
            datasets=("iris",),
            models=("logistic_regression",),
            seeds=(42,),
        )
        store.save_group(group, runs)
        approval = create_group_approval(group, runs, approved_by="tester")
        store.save_group_approval(approval)
        loaded = store.get_group_approval(group.group_id)
        assert loaded.approval_sha256 == approval.approval_sha256

        store.record_approval_consumption(approval.approval_id, runs[0].run_id)
        assert runs[0].run_id in store.list_consumed_run_ids(approval.approval_id)

        store.record_transition(
            runs[0].run_id,
            ExperimentStatus.AWAITING_APPROVAL,
            ExperimentStatus.APPROVED,
            reason="unit test",
        )
        trans = store.list_transitions(runs[0].run_id)
        assert len(trans) == 1
        assert trans[0]["to_state"] == "APPROVED"
    finally:
        store.close()
