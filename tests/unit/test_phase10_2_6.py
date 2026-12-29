"""Phase 10.2.6 tests: assistance engine, prioritization, pilot queue & blind isolation."""

from __future__ import annotations

import pytest

from researchforge.annotation.assistance import (
    ASSISTANCE_VERSION,
    analyze_claim_evidence,
    build_stratified_pilot,
    prioritize_queue,
)

pytestmark = pytest.mark.unit


def test_assistance_engine_ranks_sentences_and_flags_conflicts() -> None:
    claim = "Drug X does not reduce tumor volume by 40% in mice."
    sentences = [
        "Background studies examined unrelated metabolic pathways.",
        "Drug X significantly reduced tumor volume by 25% in mice models.",
        "Toxicity assays were unremarkable across cohorts.",
    ]
    rep = analyze_claim_evidence(claim, sentences, top_k=2)
    assert rep.assistance_version == ASSISTANCE_VERSION
    assert rep.relevant_sentence_ids[0] == 1
    assert "40%" in rep.numerical_discrepancies
    assert len(rep.negation_conflicts) == 1
    assert rep.review_priority == "HIGH"
    assert "NOT calibrated probabilities" in rep.limitations


def test_prioritization_strategies_and_reproducible_pilot() -> None:
    queue = [
        {
            "record_id": f"r{i}",
            "claim_text": "Drug X reduces fever"
            if i % 2 == 0
            else "Gene Y does not inhibit growth",
            "abstract_text": "a " * (10 + i * 5),
            "sentences": [
                "Drug X reduces fever slightly." if i % 2 == 0 else "Gene Y inhibits growth."
            ],
        }
        for i in range(40)
    ]
    short = prioritize_queue(queue, strategy="shortest_first")
    assert short[0]["record_id"] == "r0"
    rand1 = prioritize_queue(queue, strategy="random_seeded", seed=42)
    rand2 = prioritize_queue(queue, strategy="random_seeded", seed=42)
    assert [x["record_id"] for x in rand1] == [x["record_id"] for x in rand2]

    with pytest.raises(ValueError, match="Unknown prioritization strategy"):
        prioritize_queue(queue, strategy="invalid")

    p1 = build_stratified_pilot(queue, pilot_size=30, seed=42)
    p2 = build_stratified_pilot(queue, pilot_size=30, seed=42)
    assert p1["pilot_size"] == 30
    assert p1["record_ids"] == p2["record_ids"]
