"""Hybrid retrieval fusion (RRF & weighted) with honest fallback (WP2.20)."""

from __future__ import annotations

from researchforge.literature.contracts import RetrievalResult, RetrievalStrategy


def fuse_rrf(
    lexical: list[RetrievalResult],
    semantic: list[RetrievalResult],
    *,
    k: int = 60,
    limit: int = 10,
) -> list[RetrievalResult]:
    """Fuse lexical and semantic rankings using Reciprocal Rank Fusion.

    If `semantic` is empty, returns `lexical` unchanged (still labeled LEXICAL)
    so lexical-only results are never misrepresented as hybrid.
    """
    if not semantic:
        return lexical[:limit]

    scores: dict[str, float] = {}
    lex_scores: dict[str, float] = {}
    sem_scores: dict[str, float] = {}
    reps: dict[str, RetrievalResult] = {}
    any_mock = any(r.is_mock_semantic for r in semantic)

    for r in lexical:
        key = r.chunk_id or r.paper_id or f"lex-{r.rank}"
        scores[key] = scores.get(key, 0.0) + (1.0 / (k + r.rank))
        lex_scores[key] = r.lexical_score if r.lexical_score is not None else r.score
        reps.setdefault(key, r)

    for r in semantic:
        key = r.chunk_id or r.paper_id or f"sem-{r.rank}"
        scores[key] = scores.get(key, 0.0) + (1.0 / (k + r.rank))
        sem_scores[key] = r.semantic_score if r.semantic_score is not None else r.score
        reps.setdefault(key, r)

    ordered = sorted(scores.items(), key=lambda pair: pair[1], reverse=True)[:limit]
    results: list[RetrievalResult] = []
    for idx, (key, score) in enumerate(ordered, start=1):
        base = reps[key]
        results.append(
            base.model_copy(
                update={
                    "rank": idx,
                    "strategy": RetrievalStrategy.HYBRID,
                    "score": score,
                    "lexical_score": lex_scores.get(key),
                    "semantic_score": sem_scores.get(key),
                    "is_mock_semantic": any_mock,
                }
            )
        )
    return results


def fuse_weighted(
    lexical: list[RetrievalResult],
    semantic: list[RetrievalResult],
    *,
    lexical_weight: float = 0.5,
    limit: int = 10,
) -> list[RetrievalResult]:
    """Min-max normalized weighted fusion (falls back honestly to lexical if empty)."""
    if not semantic:
        return lexical[:limit]
    sem_weight = 1.0 - lexical_weight
    any_mock = any(r.is_mock_semantic for r in semantic)

    def _norm(items: list[RetrievalResult]) -> dict[str, float]:
        vals = [i.score for i in items]
        lo, hi = min(vals), max(vals)
        span = (hi - lo) or 1.0
        return {(i.chunk_id or i.paper_id or f"r-{i.rank}"): (i.score - lo) / span for i in items}

    lex_n = _norm(lexical) if lexical else {}
    sem_n = _norm(semantic)
    reps: dict[str, RetrievalResult] = {}
    for item in (*lexical, *semantic):
        reps.setdefault(item.chunk_id or item.paper_id or f"r-{item.rank}", item)

    combined = {
        key: lexical_weight * lex_n.get(key, 0.0) + sem_weight * sem_n.get(key, 0.0) for key in reps
    }
    ordered = sorted(combined.items(), key=lambda pair: pair[1], reverse=True)[:limit]
    return [
        reps[key].model_copy(
            update={
                "rank": idx,
                "strategy": RetrievalStrategy.HYBRID,
                "score": score,
                "lexical_score": lex_n.get(key),
                "semantic_score": sem_n.get(key),
                "is_mock_semantic": any_mock,
            }
        )
        for idx, (key, score) in enumerate(ordered, start=1)
    ]
