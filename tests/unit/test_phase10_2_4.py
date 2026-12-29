"""Phase 10.2.4 tests: BM25 retrieval, evaluation metrics & neural observability."""

from __future__ import annotations

from pathlib import Path

import pytest

from researchforge.training import (
    BM25Retriever,
    EpochMetricRecord,
    TrainingHistoryLogger,
    evaluate_retrieval,
    tokenize,
)

pytestmark = pytest.mark.unit


def test_bm25_retriever_deterministic_ranking_and_exclusion() -> None:
    docs = [
        ("d2", "Soap optimizer improves convergence on vision transformers."),
        ("d1", "Soap optimizer improves convergence on vision transformers."),
        ("d3", "AdamW optimizer baseline for facial emotion recognition."),
        ("d4", "Unrelated astronomy nebula spectra."),
    ]
    ret = BM25Retriever(docs)
    assert tokenize("SOAP-Optimizer 2.0!") == ["soap", "optimizer", "2", "0"]
    hits = ret.search("soap optimizer convergence", top_k=2)
    assert [h.doc_id for h in hits] == ["d1", "d2"]  # deterministic tie-break by doc_id
    assert hits[0].rank == 1 and hits[0].score > 0.0

    excl = ret.search("soap optimizer", top_k=2, exclude_doc_ids={"d1", "d2"})
    assert excl[0].doc_id == "d3"


def test_evaluate_retrieval_metrics() -> None:
    res = evaluate_retrieval(
        [["a", "b", "c"], ["x", "y", "z"], ["p", "q"]],
        [{"b"}, {"x"}, set()],
    )
    assert res["queries_evaluated"] == 2
    assert res["recall_at_1"] == 0.5
    assert res["recall_at_3"] == 1.0
    assert res["mrr"] == 0.75
    assert res["retrieval_failure_rate"] == 0.0


def test_training_history_logger_persists_all_formats(tmp_path: Path) -> None:
    logger = TrainingHistoryLogger(tmp_path / "logs")
    msg = logger.log_epoch(
        EpochMetricRecord(
            epoch=1,
            total_epochs=3,
            train_loss=0.81,
            val_loss=0.72,
            macro_f1=0.68,
            learning_rate=2e-5,
            is_best_checkpoint=True,
        )
    )
    assert "Epoch 1/3" in msg
    logger.flush()
    assert (tmp_path / "logs" / "training_events.jsonl").exists()
    assert (tmp_path / "logs" / "training_history.json").exists()
    assert (tmp_path / "logs" / "training_history.csv").exists()
