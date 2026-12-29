"""Unit & security tests for Phase 9.1 acquisition safety & dataset adapters."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from researchforge.core.errors import SecurityError
from researchforge.training_data import (
    DatasetAcquisitionApproval,
    IntelligenceComponent,
    adapt_bugsinpy_metadata,
    adapt_openml_run_record,
    adapt_qasper_record,
    adapt_scidocs_pair,
    adapt_scifact_record,
    ingest_approved_local_file,
    safe_extract_archive,
    sha256_file,
)

pytestmark = pytest.mark.unit


def test_safe_extract_archive_and_traversal_rejection(tmp_path: Path) -> None:
    good_zip = tmp_path / "good.zip"
    with zipfile.ZipFile(good_zip, "w") as zf:
        zf.writestr("claims.jsonl", '{"id": 1}\n')
    out = safe_extract_archive(good_zip, tmp_path / "ext_good")
    assert len(out) == 1 and out[0].name == "claims.jsonl"

    bad_zip = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../escape.txt", "nope")
    with pytest.raises(SecurityError, match="traversal"):
        safe_extract_archive(bad_zip, tmp_path / "ext_bad")

    bomb_zip = tmp_path / "bomb.zip"
    with zipfile.ZipFile(bomb_zip, "w") as zf:
        zf.writestr("big.txt", "a" * 2048)
    with pytest.raises(SecurityError, match="max_extracted_bytes"):
        safe_extract_archive(bomb_zip, tmp_path / "ext_bomb", max_extracted_bytes=1024)


def test_ingest_approved_local_file_and_replay_protection(tmp_path: Path) -> None:
    src = tmp_path / "scifact.jsonl"
    src.write_text('{"id": 1}\n', encoding="utf-8")
    digest = sha256_file(src)
    appr = DatasetAcquisitionApproval(
        source_id="scifact",
        source_url="https://github.com/allenai/scifact",
        version="1.0",
        license_spdx="CC-BY-4.0",
        max_download_bytes=1024,
        max_extracted_bytes=4096,
        approved_by="reviewer",
        approval_sha256="a" * 64,
    )
    consumed: set[str] = set()
    art = ingest_approved_local_file(
        approval=appr,
        source_path=src,
        dest_dir=tmp_path / "raw",
        expected_sha256=digest,
        consumed_approvals=consumed,
    )
    assert art.sha256 == digest and art.already_present is False

    # Replay rejected
    with pytest.raises(SecurityError, match="replay"):
        ingest_approved_local_file(
            approval=appr,
            source_path=src,
            dest_dir=tmp_path / "raw",
            consumed_approvals=consumed,
        )

    # Hash mismatch rejected
    with pytest.raises(SecurityError, match="SHA-256 mismatch"):
        ingest_approved_local_file(
            approval=appr,
            source_path=src,
            dest_dir=tmp_path / "raw",
            expected_sha256="0" * 64,
        )


def test_all_five_dataset_adapters_normalize_cleanly() -> None:
    sf = adapt_scifact_record(
        {
            "id": "1",
            "claim": "X helps Y.",
            "evidence_text": "X improved Y.",
            "label": "SUPPORT",
            "doc_id": "d1",
        }
    )
    assert sf.component == IntelligenceComponent.VERIFIER and sf.label == "SUPPORTED"

    qa = adapt_qasper_record(
        {
            "paper_id": "p1",
            "question_id": "q1",
            "question": "What metric?",
            "answer": "F1",
            "evidence": "We report F1.",
        }
    )
    assert qa.component == IntelligenceComponent.SCIENTIFIC_LLM and qa.group_id == "qasper_paper:p1"

    sd = adapt_scidocs_pair(
        {
            "query_id": "q1",
            "doc_id": "d9",
            "query": "graph neural nets",
            "doc_text": "GNN survey",
            "relevance": 2,
        }
    )
    assert sd.component == IntelligenceComponent.EMBEDDING and sd.label == "POSITIVE"

    om = adapt_openml_run_record(
        {"run_id": 42, "task_id": 31, "flow_name": "sklearn.SVC", "predictive_accuracy": 0.912345}
    )
    assert om.component == IntelligenceComponent.EXPERIMENT_PREDICTOR and om.label == "0.912345"

    bp = adapt_bugsinpy_metadata(
        {
            "project": "pandas",
            "bug_id": 12,
            "summary": "KeyError on empty df",
            "category": "source_code",
        }
    )
    assert bp.component == IntelligenceComponent.DEBUGGER and bp.features["patch_executed"] is False
