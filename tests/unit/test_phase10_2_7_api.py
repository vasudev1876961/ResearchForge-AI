"""Phase 10.2.7 API tests using isolated disposable temp runtime directory."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from researchforge.annotation.contracts import AnnotationLabel, AnnotationRecord
from researchforge.api import ResearchForgeDataService

pytestmark = pytest.mark.unit


def test_api_data_service_with_empty_and_populated_root(tmp_path: Path) -> None:
    svc = ResearchForgeDataService(runtime_root=tmp_path)
    assert svc.health()["status"] == "ok"
    assert svc.capabilities()["live_llm_chat"] == "unavailable_offline_mode"
    assert svc.list_experiments()["total"] == 0
    assert svc.list_models()["total"] == 0
    assert svc.list_datasets()["total"] == 0
    assert svc.knowledge_graph()["total_nodes"] == 0

    ds_dir = tmp_path / "phase10_2_4" / "verifier_dataset_v2"
    ds_dir.mkdir(parents=True)
    row = {
        "source_id": "scifact_v2:train:1:100",
        "claim_id": "1",
        "doc_id": "100",
        "claim_text": "Drug X reduces tumor size by 25%.",
        "title": "Trial X",
        "abstract_text": "Drug X reduced tumor size by 25%. Safety was acceptable.",
        "label": "INSUFFICIENT_EVIDENCE",
        "label_provenance": "WEAK_NEGATIVE_UNREVIEWED",
        "retrieval_score": 9.5,
    }
    (ds_dir / "verifier_dataset_v2_train.jsonl").write_text(
        json.dumps(row) + "\n", encoding="utf-8"
    )
    (tmp_path / "data").mkdir(parents=True)
    svc2 = ResearchForgeDataService(runtime_root=tmp_path)
    svc2.ann_store.initialize()
    try:
        q = svc2.annotation_queue()
        assert q["total_full_queue"] == 1
        assert "retrieval_score" not in q["items"][0]  # blind mode enforced!
        assist = svc2.annotation_assist("scifact_v2:train:1:100")
        assert assist is not None and "25%" in assist["numerical_agreements"]

        rec = AnnotationRecord(
            record_id="scifact_v2:train:1:100",
            claim_id="1",
            document_id="100",
            claim_text_hash="a" * 64,
            evidence_text_hash="b" * 64,
            reviewer_id="test",
            assigned_label=AnnotationLabel.INSUFFICIENT_EVIDENCE,
        )
        saved = svc2.save_annotation(rec, n_sentences=2)
        assert saved["saved"]["revision_number"] == 1
    finally:
        svc2.close()
