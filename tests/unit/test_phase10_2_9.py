"""Phase 10.2.9 regression tests: unified status resolver & blind-mode API privacy."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from researchforge.annotation.contracts import AnnotationLabel, AnnotationRecord
from researchforge.api import ResearchForgeDataService

pytestmark = pytest.mark.unit


def test_unified_status_resolver_and_true_blind_privacy(tmp_path: Path) -> None:
    p92 = tmp_path / "phase9_2"
    p92.mkdir(parents=True)
    (p92 / "original_vs_recovered_verification.csv").write_text(
        "run_id,config_sha256,dataset_id,model_id,seed,original_status,recovered_status,verified_with_eps,discrepancies_after_fix\n"
        "run-1,abc123,iris,dummy,42,VERIFICATION_FAILED,COMPLETED_VERIFIED,2.22e-16,{}\n",
        encoding="utf-8",
    )
    ds_dir = tmp_path / "phase10_2_4" / "verifier_dataset_v2"
    ds_dir.mkdir(parents=True)
    row = {
        "source_id": "scifact_v2:train:0:10608397",
        "claim_id": "0",
        "doc_id": "10608397",
        "claim_text": "0-dimensional biomaterials lack inductive properties.",
        "title": "High-performance neuroprosthetic control",
        "abstract_text": "Background text. Results text.",
        "label": "INSUFFICIENT_EVIDENCE",
        "label_provenance": "WEAK_NEGATIVE_UNREVIEWED",
        "retrieval_score": 8.1,
    }
    (ds_dir / "verifier_dataset_v2_train.jsonl").write_text(
        json.dumps(row) + "\n", encoding="utf-8"
    )
    (tmp_path / "data").mkdir(parents=True)

    svc = ResearchForgeDataService(runtime_root=tmp_path)
    svc.ann_store.initialize()
    try:
        # 1. Exact recovery match -> RECOVERED_VERIFIED
        res = svc.resolve_effective_status(
            run_id="run-1", original_status="VERIFICATION_FAILED", config_sha256="abc123"
        )
        assert res["effective_status"] == "RECOVERED_VERIFIED"
        assert res["original_status"] == "VERIFICATION_FAILED"
        # Wrong hash must NOT falsely claim recovery!
        res_bad = svc.resolve_effective_status(
            run_id="run-1", original_status="VERIFICATION_FAILED", config_sha256="WRONG"
        )
        assert res_bad["effective_status"] == "VERIFICATION_FAILED"

        # 2. Save a prior annotation and verify blind mode hides it!
        rec = AnnotationRecord(
            record_id="scifact_v2:train:0:10608397",
            claim_id="0",
            document_id="10608397",
            claim_text_hash="a" * 64,
            evidence_text_hash="b" * 64,
            reviewer_id="rev-1",
            assigned_label=AnnotationLabel.SUPPORTED,
            selected_sentence_ids=[0],
            rationale="Prior test rationale.",
        )
        svc.save_annotation(rec, n_sentences=2)

        q_blind = svc.annotation_queue(blind=True)["items"][0]
        assert "latest_annotation" not in q_blind
        assert q_blind["review_status"] == "UNREVIEWED"
        assert q_blind["quality_review_flag"] is True

        q_rev = svc.annotation_queue(blind=False)["items"][0]
        assert q_rev["latest_annotation"]["assigned_label"] == "SUPPORTED"
    finally:
        svc.close()
