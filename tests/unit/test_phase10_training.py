"""Unit & integration tests for Phase 10.0-10.2 training infrastructure & registry."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from researchforge.core.errors import SecurityError, WorkflowTransitionError
from researchforge.core.models import utc_now
from researchforge.training import (
    ModelRegistryEntry,
    ModelRegistryStore,
    ModelTrainingConfig,
    PredictorInferenceRequest,
    TrainingLifecycleState,
    VerifierInferenceRequest,
    VerifierInferenceResult,
    build_predictor_dry_run_plan,
    build_verifier_dry_run_plan,
    check_predictor_ood,
    compute_sha256,
    create_training_approval,
    filter_predictor_eligible_records,
    predictor_fallback_infer,
    predictor_infer,
    resolve_predictor_candidates,
    resolve_verifier_candidates,
    validate_training_transition,
    verifier_fallback_infer,
    verifier_infer,
    verify_model_artifact,
    verify_training_approval,
)

pytestmark = pytest.mark.unit


def test_training_lifecycle_approval_and_replay() -> None:
    validate_training_transition(
        TrainingLifecycleState.DRAFT, TrainingLifecycleState.DATA_VALIDATING
    )
    with pytest.raises(WorkflowTransitionError):
        validate_training_transition(
            TrainingLifecycleState.REJECTED, TrainingLifecycleState.PROMOTED
        )

    cfg = ModelTrainingConfig(
        component="EXPERIMENT_PREDICTOR",
        dataset_version="p92-241",
        dataset_sha256="a" * 64,
        model_family="ridge",
        target_name="macro_f1",
    )
    appr = create_training_approval(cfg, approved_by="reviewer")
    verify_training_approval(appr, cfg)

    consumed = {appr.approval_id}
    with pytest.raises(SecurityError, match="replay"):
        verify_training_approval(appr, cfg, consumed_approvals=consumed)

    tampered = cfg.model_copy(update={"random_seed": 999})
    with pytest.raises(SecurityError, match="changed"):
        verify_training_approval(appr, tampered)

    expired = appr.model_copy(update={"expires_at": utc_now() - timedelta(minutes=1)})
    with pytest.raises(SecurityError, match="expired"):
        verify_training_approval(expired, cfg)


def test_dry_run_plans_fallbacks_and_registry_rollback(tmp_path: Path) -> None:
    p_plan = build_predictor_dry_run_plan()
    assert p_plan["total_planned_fits"] == 9 * 2 * 4
    p_exec = build_predictor_dry_run_plan(candidate_set="phase10_1", targets=("macro_f1",))
    assert p_exec["candidates"] == 4 and p_exec["total_planned_fits"] == 16
    assert p_exec["records"] == 204
    v_full = build_verifier_dry_run_plan(candidate_set="full")
    assert v_full["total_planned_fits"] == 7 * 5
    v_exec = build_verifier_dry_run_plan(candidate_set="phase10_2")
    assert v_exec["candidates"] == 5 and v_exec["total_planned_fits"] == 25

    pr = predictor_fallback_infer(
        PredictorInferenceRequest(
            dataset_id="wine", n_samples=178, n_features=13, n_classes=3, model_family="svm"
        )
    )
    assert pr.abstained is True and pr.model_version == "deterministic_fallback"

    vr_hit = verifier_fallback_infer(
        VerifierInferenceRequest(
            claim_text="accuracy 0.98", evidence_text="The model reached accuracy 0.98 on test."
        )
    )
    assert vr_hit.predicted_label == "SUPPORTED" and vr_hit.abstained is False

    vr_miss = verifier_fallback_infer(
        VerifierInferenceRequest(claim_text="novel method", evidence_text="Standard SVM.")
    )
    assert vr_miss.predicted_label == "INSUFFICIENT_EVIDENCE" and vr_miss.abstained is True

    store = ModelRegistryStore(tmp_path / "reg.sqlite3")
    store.initialize()
    try:
        assert store.get_schema_version() == "10.0.0"
        entry = ModelRegistryEntry(
            component="EXPERIMENT_PREDICTOR",
            model_family="ridge",
            version="1.0.0",
            artifact_sha256="b" * 64,
            dataset_version="p92-241",
            status=TrainingLifecycleState.PROMOTED,
            is_promoted=True,
        )
        store.register(entry)
        assert len(store.list_models(component="EXPERIMENT_PREDICTOR")) == 1
        store.rollback_to_fallback("EXPERIMENT_PREDICTOR")
        rolled = store.list_models(component="EXPERIMENT_PREDICTOR")[0]
        assert rolled.is_promoted is False and rolled.status == TrainingLifecycleState.ARCHIVED
    finally:
        store.close()


def test_candidate_registry_and_eligibility_consistency() -> None:
    assert len(resolve_predictor_candidates("full")) == 9
    assert len(resolve_predictor_candidates("phase10_1")) == 4
    with pytest.raises(ValueError):
        resolve_predictor_candidates("unknown")

    assert len(resolve_verifier_candidates("full")) == 7
    assert len(resolve_verifier_candidates("phase10_2")) == 5
    with pytest.raises(ValueError):
        resolve_verifier_candidates("unknown")

    rows = [
        {"record_id": "1", "features": {"observed_macro_f1": 0.9, "observed_train_seconds": 0.1}},
        {"record_id": "2", "features": {"observed_train_seconds": 0.2}},
    ]
    elig_f1, excl_f1 = filter_predictor_eligible_records(rows, target="macro_f1")
    assert [r["record_id"] for r in elig_f1] == ["1"]
    assert [r["record_id"] for r in excl_f1] == ["2"]
    elig_ts, excl_ts = filter_predictor_eligible_records(rows, target="train_seconds")
    assert len(elig_ts) == 2 and len(excl_ts) == 0


def test_ood_fallback_and_hybrid_verifier_precedence() -> None:
    in_dist = PredictorInferenceRequest(
        dataset_id="iris", n_samples=150, n_features=4, n_classes=3, model_family="svm"
    )
    assert check_predictor_ood(in_dist) == (False, "")

    ood_req = PredictorInferenceRequest(
        dataset_id="imagenet", n_samples=100000, n_features=512, n_classes=1000, model_family="cnn"
    )
    is_ood, reason = check_predictor_ood(ood_req)
    assert is_ood is True and "unseen dataset_id" in reason
    res_ood = predictor_infer(ood_req)
    assert res_ood.abstained is True and "Out-of-distribution" in res_ood.reason

    det_override = VerifierInferenceResult(
        predicted_label="CONTRADICTED",
        confidence=None,
        abstained=False,
        model_version="deterministic_numeric",
        rationale="Direct numerical mismatch.",
    )
    v_res = verifier_infer(
        VerifierInferenceRequest(claim_text="x=0.9", evidence_text="x=0.5"),
        deterministic_override=det_override,
    )
    assert v_res.predicted_label == "CONTRADICTED"
    assert v_res.model_version == "deterministic_numeric"


def test_model_artifact_verification_security(tmp_path: Path) -> None:
    allowed = tmp_path / "models"
    allowed.mkdir()
    art = allowed / "model.joblib"
    art.write_bytes(b"verified-placeholder-bytes")
    sha = compute_sha256(art)

    entry = ModelRegistryEntry(
        component="EXPERIMENT_PREDICTOR",
        model_family="et_100",
        version="1.0.0",
        artifact_sha256=sha,
        dataset_version="p92-241",
    )
    assert (
        verify_model_artifact(
            art,
            allowed_root=allowed,
            expected_sha256=sha,
            serialization_format="joblib_local_verified",
            registry_entry=entry,
        )
        == sha
    )
    with pytest.raises(SecurityError, match="Disallowed serialization format"):
        verify_model_artifact(
            art,
            allowed_root=allowed,
            expected_sha256=sha,
            serialization_format="untrusted_pickle",
        )
    with pytest.raises(SecurityError, match="hash mismatch"):
        verify_model_artifact(
            art,
            allowed_root=allowed,
            expected_sha256="0" * 64,
            serialization_format="joblib_local_verified",
        )
    outside = tmp_path / "outside.joblib"
    outside.write_bytes(b"escape")
    with pytest.raises(SecurityError, match="escapes allowed root"):
        verify_model_artifact(
            outside,
            allowed_root=allowed,
            expected_sha256=compute_sha256(outside),
            serialization_format="joblib_local_verified",
        )
