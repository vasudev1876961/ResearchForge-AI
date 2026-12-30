"""Phase 10.2.5 tests: annotation lifecycle, QC, Dataset v3, notebooks & checkpoint import."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from researchforge.annotation import (
    ANNOTATION_SCHEMA_VERSION,
    AnnotationLabel,
    AnnotationRecord,
    AnnotationStore,
    CheckpointImportManifest,
    build_blind_item,
    build_dataset_v3_summary,
    compute_cohens_kappa,
    split_abstract_sentences,
    validate_annotation,
    validate_checkpoint_import,
)
from researchforge.core.errors import SecurityError, ValidationError

pytestmark = pytest.mark.unit


def _make_record(label: AnnotationLabel, **kwargs: object) -> AnnotationRecord:
    base = {
        "record_id": "scifact_v2:train:10:200",
        "claim_id": "10",
        "document_id": "200",
        "claim_text_hash": "a" * 64,
        "evidence_text_hash": "b" * 64,
        "reviewer_id": "rev-1",
        "assigned_label": label,
    }
    base.update(kwargs)
    return AnnotationRecord.model_validate(base)


def test_annotation_store_revisions_validation_and_kappa(tmp_path: Path) -> None:
    sents = split_abstract_sentences("First sentence. Second sentence! Third sentence?")
    assert len(sents) == 3

    # SUPPORTED requires sentence selection + rationale
    with pytest.raises(ValidationError, match="evidence sentence"):
        validate_annotation(_make_record(AnnotationLabel.SUPPORTED, rationale="ok"), n_sentences=3)
    with pytest.raises(ValidationError, match="rationale"):
        validate_annotation(
            _make_record(AnnotationLabel.SUPPORTED, selected_sentence_ids=[0]), n_sentences=3
        )
    with pytest.raises(ValidationError, match="Invalid evidence sentence"):
        validate_annotation(
            _make_record(AnnotationLabel.SUPPORTED, selected_sentence_ids=[5], rationale="bad idx"),
            n_sentences=3,
        )

    store = AnnotationStore(tmp_path / "ann.sqlite3")
    store.initialize()
    try:
        assert ANNOTATION_SCHEMA_VERSION == "11.0.0"
        r1 = store.save_revision(
            _make_record(AnnotationLabel.INSUFFICIENT_EVIDENCE, review_duration_seconds=12.0),
            n_sentences=3,
        )
        r2 = store.save_revision(
            _make_record(
                AnnotationLabel.SUPPORTED,
                selected_sentence_ids=[0],
                rationale="Direct support in sentence 0.",
                review_duration_seconds=18.0,
            ),
            n_sentences=3,
        )
        assert r1.revision_number == 1 and r2.revision_number == 2
        assert len(store.history_for_record(r1.record_id)) == 2
        stats = store.summary_stats(total_queue=304)
        assert stats["reviewed_count"] == 1 and stats["remaining_count"] == 303
        assert stats["mean_review_seconds"] == 18.0
    finally:
        store.close()

    assert compute_cohens_kappa(["A", "B", "A", "B"], ["A", "B", "A", "B"]) == 1.0
    assert compute_cohens_kappa(["A", "A"], ["A", "A"]) is None


def test_blind_mode_strips_weak_label_and_dataset_v3_separates_tiers() -> None:
    raw = {
        "index": 0,
        "record_id": "scifact_v2:train:10:200",
        "claim_id": "10",
        "document_id": "200",
        "claim_text": "Claim",
        "title": "Title",
        "abstract_text": "Evidence.",
        "sentences": ["Evidence."],
        "retrieval_score": 14.2,
        "dataset_source": "scifact-v2-bm25-full-abstract",
    }
    blind = build_blind_item(raw, None)
    assert "retrieval_score" not in blind and "label_provenance" not in blind

    v3 = build_dataset_v3_summary(
        [{"label": "SUPPORTED"}, {"label": "CONTRADICTED"}],
        [
            _make_record(AnnotationLabel.INSUFFICIENT_EVIDENCE),
            _make_record(AnnotationLabel.AMBIGUOUS),
        ],
    )
    assert v3["gold_only_count"] == 2
    assert v3["human_reviewed_usable_count"] == 1
    assert v3["excluded_for_review_or_skip_count"] == 1
    assert v3["ready_for_3class_gold_training"] is False


def test_checkpoint_import_security_and_notebooks_syntax(tmp_path: Path) -> None:
    ckpt = tmp_path / "ckpt"
    ckpt.mkdir()
    (ckpt / "model.safetensors").write_bytes(b"weights")
    (ckpt / "config.json").write_text("{}", encoding="utf-8")

    ok = CheckpointImportManifest(
        checkpoint_id="scibert-v1",
        base_model_id="allenai/scibert_scivocab_uncased",
        architecture="AutoModelForSequenceClassification",
        dataset_version="scifact-v3",
        dataset_sha256="c" * 64,
        label_mapping={"SUPPORTED": 0, "CONTRADICTED": 1, "INSUFFICIENT_EVIDENCE": 2},
        file_hashes={"model.safetensors": "d" * 64, "config.json": "e" * 64},
        primary_metric_value=0.75,
    )
    validate_checkpoint_import(ckpt, ok)

    with pytest.raises(SecurityError, match="trust_remote_code"):
        validate_checkpoint_import(ckpt, ok.model_copy(update={"trust_remote_code": True}))
    with pytest.raises(SecurityError, match="Path traversal"):
        validate_checkpoint_import(ckpt, ok.model_copy(update={"file_hashes": {"../evil": "0"}}))
    with pytest.raises(SecurityError, match="Disallowed file type"):
        validate_checkpoint_import(
            ckpt, ok.model_copy(update={"file_hashes": {"modeling.py": "0"}})
        )

    nb_dir = Path(__file__).resolve().parents[2] / "notebooks"
    nbs = sorted(nb_dir.glob("*.ipynb"))
    assert len(nbs) >= 6
    for nb_path in nbs:
        nb = json.loads(nb_path.read_text(encoding="utf-8"))
        for cell in nb["cells"]:
            if cell["cell_type"] == "code":
                ast.parse("".join(cell["source"]), filename=nb_path.name)
