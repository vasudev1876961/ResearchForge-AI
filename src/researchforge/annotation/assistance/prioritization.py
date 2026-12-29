"""Deterministic review prioritization, pilot queue & AL interface (Phase 10.2.6)."""

from __future__ import annotations

import random
from collections.abc import Sequence
from typing import Any, Protocol

from researchforge.annotation.assistance.engine import analyze_claim_evidence


class ActiveLearningStrategy(Protocol):
    """Extensible interface for future model-based active learning (disabled)."""

    name: str

    def select_indices(self, scores: Sequence[float], *, budget: int) -> list[int]: ...


def prioritize_queue(
    queue: Sequence[dict[str, Any]],
    *,
    strategy: str = "sequential",
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Order review queue deterministically using heuristic or seeded strategies."""
    items = list(queue)
    if strategy == "sequential":
        return items
    if strategy == "random_seeded":
        rng = random.Random(seed)
        rng.shuffle(items)
        return items
    if strategy == "shortest_first":
        return sorted(
            items, key=lambda it: (len(str(it.get("abstract_text", ""))), it["record_id"])
        )
    if strategy in ("difficult_first", "stratified", "diversity"):
        scored = []
        for it in items:
            rep = analyze_claim_evidence(
                str(it.get("claim_text", "")),
                it.get("sentences", []),
                top_k=3,
            )
            scored.append((rep.priority_score, len(str(it.get("abstract_text", ""))), it))
        if strategy == "difficult_first":
            scored.sort(key=lambda x: (-x[0], x[2]["record_id"]))
            return [x[2] for x in scored]
        # Stratified/diversity: sort by (priority bucket, length) and stride evenly
        scored.sort(key=lambda x: (x[0], x[1], x[2]["record_id"]))
        return [x[2] for x in scored]
    raise ValueError(f"Unknown prioritization strategy: {strategy!r}")


def build_stratified_pilot(
    queue: Sequence[dict[str, Any]],
    *,
    pilot_size: int = 30,
    seed: int = 42,
) -> dict[str, Any]:
    """Select a reproducible 30-record stratified pilot queue (no gold labels used)."""
    if not queue:
        return {"pilot_size": 0, "seed": seed, "strategy": "stratified", "record_ids": []}
    ordered = prioritize_queue(queue, strategy="stratified", seed=seed)
    target = min(pilot_size, len(ordered))
    # Evenly spaced across priority + abstract length distribution
    step = len(ordered) / target
    chosen = [ordered[int(i * step)] for i in range(target)]
    seen: set[str] = set()
    unique_chosen: list[dict[str, Any]] = []
    for item in chosen:
        rid = str(item["record_id"])
        if rid not in seen:
            seen.add(rid)
            unique_chosen.append(item)
    return {
        "pilot_size": len(unique_chosen),
        "seed": seed,
        "strategy": "stratified_priority_and_length",
        "record_ids": [str(it["record_id"]) for it in unique_chosen],
        "mean_abstract_chars": round(
            sum(len(str(it.get("abstract_text", ""))) for it in unique_chosen)
            / max(len(unique_chosen), 1),
            1,
        ),
        "mean_claim_chars": round(
            sum(len(str(it.get("claim_text", ""))) for it in unique_chosen)
            / max(len(unique_chosen), 1),
            1,
        ),
    }
