"""Phase 10.2.2 tests: v2 features, grouping, pure-Python metrics & artifact security."""

from __future__ import annotations

from pathlib import Path

import pytest

from researchforge.core.errors import SecurityError
from researchforge.training import (
    ABLATION_SETS,
    ModelRegistryStore,
    assert_no_target_leakage,
    assign_claim_doc_components,
    build_predictor_feature_row,
    component_size_summary,
    compute_group_overlap,
    compute_regression_metrics,
    compute_sha256,
    compute_verifier_metrics,
    deduplicate_train_texts,
    partition_scifact_official,
    spearman_correlation,
    verify_model_artifact,
)

pytestmark = pytest.mark.unit


def test_predictor_feature_schema_v2_and_leakage_guard() -> None:
    for name, cols in ABLATION_SETS.items():
        assert_no_target_leakage(cols), f"leakage in {name}"
    with pytest.raises(ValueError, match="target leakage"):
        assert_no_target_leakage(("n_samples", "observed_macro_f1"))

    rec_p91 = {
        "source_id": "p91-obs-abc",
        "features": {
            "dataset_id": "breast_cancer",
            "model_id": "logistic_regression",
            "hyperparameters": {"C": 1.0, "solver": "lbfgs"},
            "seed": 42,
        },
    }
    row_v1 = build_predictor_feature_row(rec_p91, feature_set="v1_four_features")
    assert list(row_v1.keys()) == list(ABLATION_SETS["v1_four_features"])
    assert row_v1["n_samples"] == 569

    row_v2 = build_predictor_feature_row(rec_p91, feature_set="v2_full")
    assert row_v2["train_split_fraction"] == 0.80
    assert row_v2["hp_C"] == 1.0 and row_v2["hp_C_present"] == 1
    assert row_v2["hp_n_estimators"] is None and row_v2["hp_n_estimators_present"] == 0
    assert row_v2["seed_present"] == 1

    rec_p6 = {
        "source_id": "p6-pred-xyz",
        "features": {"dataset_id": "breast_cancer", "model_id": "logistic_regression"},
    }
    row_p6 = build_predictor_feature_row(rec_p6, feature_set="v2_full")
    assert row_p6["train_split_fraction"] == 0.60
    assert row_p6["random_seed"] is None and row_p6["seed_present"] == 0


def test_scifact_partition_dedup_and_connected_components() -> None:
    rows = [
        {"source_id": "scifact:train:1:100", "text": "claim 1 doc 100", "label": "SUPPORTED"},
        {"source_id": "scifact:train:1:200", "text": "claim 1 doc 200", "label": "SUPPORTED"},
        {"source_id": "scifact:train:2:200", "text": "claim 2 doc 200", "label": "CONTRADICTED"},
        {
            "source_id": "scifact:train:3:none",
            "text": "unlinked 3",
            "label": "INSUFFICIENT_EVIDENCE",
        },
        {
            "source_id": "scifact:train:4:none",
            "text": "unlinked 4",
            "label": "INSUFFICIENT_EVIDENCE",
        },
        {
            "source_id": "scifact:train:4:none",
            "text": "unlinked 4",
            "label": "INSUFFICIENT_EVIDENCE",
        },
        {"source_id": "scifact:dev:5:200", "text": "dev 5 doc 200", "label": "SUPPORTED"},
    ]
    train_raw, dev_raw = partition_scifact_official(rows)
    assert len(train_raw) == 6 and len(dev_raw) == 1
    train_dedup, dropped = deduplicate_train_texts(train_raw)
    assert len(train_dedup) == 5 and dropped == 1

    comps = assign_claim_doc_components(train_dedup)
    # Claims 1 & 2 share doc 200 -> same component; unlinked 3 & 4 stay separate!
    assert comps[0] == comps[1] == comps[2]
    assert comps[3] != comps[4]
    assert comps[3] != comps[0]
    summary = component_size_summary(comps)
    assert summary["n_components"] == 3 and summary["max_size"] == 3

    overlap = compute_group_overlap(train_dedup, dev_raw)
    assert overlap == {"claim_overlap": 0, "real_doc_overlap": 1}


def test_pure_python_regression_and_verifier_metrics() -> None:
    reg = compute_regression_metrics([0.5, 0.7, 0.9], [0.5, 0.6, 0.9])
    assert reg["mae"] is not None and reg["r2"] is not None and reg["r2"] > 0.8
    assert reg["spearman_rho"] == pytest.approx(1.0)
    assert spearman_correlation([1.0, 1.0], [2.0, 3.0]) is None

    ver = compute_verifier_metrics(
        ["SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE", "CONTRADICTED"],
        ["SUPPORTED", "SUPPORTED", "INSUFFICIENT_EVIDENCE", "CONTRADICTED"],
    )
    assert ver["accuracy"] == 0.75
    assert ver["false_support_rate"] == pytest.approx(1 / 3, abs=1e-5)
    assert ver["false_contradiction_rate"] == 0.0
    assert ver["insufficient_evidence_recall"] == 1.0


def test_artifact_provenance_and_db_idempotency(tmp_path: Path) -> None:
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    art = models_dir / "m.joblib"
    art.write_bytes(b"local-verified-model")
    sha = compute_sha256(art)

    with pytest.raises(SecurityError, match="training manifest provenance"):
        verify_model_artifact(
            art,
            allowed_root=models_dir,
            expected_sha256=sha,
            serialization_format="joblib_local_verified",
            require_local_provenance=True,
        )
    assert (
        verify_model_artifact(
            art,
            allowed_root=models_dir,
            expected_sha256=sha,
            serialization_format="joblib_local_verified",
            require_local_provenance=True,
            training_manifest_sha256="c" * 64,
        )
        == sha
    )

    db_path = tmp_path / "reg.sqlite3"
    s1 = ModelRegistryStore(db_path)
    s1.initialize()
    assert s1.get_schema_version() == "10.0.0"
    s1.close()
    s2 = ModelRegistryStore(db_path)
    s2.initialize()
    assert s2.get_schema_version() == "10.0.0"
    assert s2.list_models() == []
    s2.close()
