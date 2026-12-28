"""Deterministic IR evaluation metrics and benchmark schemas (WP3.4).

Does NOT fabricate relevance judgments. Metrics must only be computed on
verified, legitimate human/curated labels.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from pydantic import Field

from researchforge.core.contracts import ProvenanceCategory
from researchforge.core.models import DomainModel, new_id


class RelevanceJudgment(DomainModel):
    query_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    grade: int = Field(ge=0, le=3)
    human_verified: bool = Field(default=False)
    provenance: ProvenanceCategory
    annotator: str = Field(min_length=1)


class RetrievalBenchmarkCase(DomainModel):
    query_id: str = Field(default_factory=new_id, min_length=1)
    domain: str = Field(min_length=1)
    query_text: str = Field(min_length=1)
    split: str = Field(default="eval", pattern=r"^(dev|eval|holdout)$")
    candidate_ids: tuple[str, ...] = Field(default=())


def precision_at_k(ranked_ids: Sequence[str], relevant_ids: set[str], k: int) -> float:
    if k <= 0:
        return 0.0
    top = list(ranked_ids[:k])
    if not top:
        return 0.0
    hits = sum(1 for doc_id in top if doc_id in relevant_ids)
    return hits / k


def recall_at_k(ranked_ids: Sequence[str], relevant_ids: set[str], k: int) -> float:
    if not relevant_ids or k <= 0:
        return 0.0
    top = list(ranked_ids[:k])
    hits = sum(1 for doc_id in top if doc_id in relevant_ids)
    return hits / len(relevant_ids)


def mean_reciprocal_rank(
    rankings: Sequence[tuple[Sequence[str], set[str]]],
) -> float:
    if not rankings:
        return 0.0
    total = 0.0
    for ranked_ids, relevant_ids in rankings:
        for idx, doc_id in enumerate(ranked_ids, start=1):
            if doc_id in relevant_ids:
                total += 1.0 / idx
                break
    return total / len(rankings)


def dcg_at_k(ranked_ids: Sequence[str], grades: dict[str, int], k: int) -> float:
    score = 0.0
    for idx, doc_id in enumerate(ranked_ids[:k], start=1):
        rel = grades.get(doc_id, 0)
        if rel > 0:
            score += (2**rel - 1) / math.log2(idx + 1)
    return score


def ndcg_at_k(ranked_ids: Sequence[str], grades: dict[str, int], k: int) -> float:
    if k <= 0 or not grades:
        return 0.0
    ideal = sorted(grades.values(), reverse=True)[:k]
    idcg = sum(
        (2**rel - 1) / math.log2(idx + 1) for idx, rel in enumerate(ideal, start=1) if rel > 0
    )
    if idcg == 0.0:
        return 0.0
    return dcg_at_k(ranked_ids, grades, k) / idcg
