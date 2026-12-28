"""Pluggable semantic embedding interface & deterministic test provider (WP2.19).

IMPORTANT: No pretrained neural embedding model is bundled or downloaded in Phase 2
(requires RAM check + explicit user approval). `DeterministicTestEmbeddingProvider`
exists strictly for automated testing and MUST NOT be presented as real semantic retrieval.
"""

from __future__ import annotations

import hashlib
import math
from typing import Protocol

from researchforge.literature.contracts import RetrievalResult, RetrievalStrategy


class EmbeddingProvider(Protocol):
    """Protocol for CPU/GPU embedding backends."""

    @property
    def model_name(self) -> str: ...

    @property
    def is_mock(self) -> bool: ...

    @property
    def dimension(self) -> int: ...

    def embed_texts(self, texts: list[str]) -> list[list[float]]: ...


class DeterministicTestEmbeddingProvider:
    """Hash-based deterministic bag-of-tokens embedder strictly for CI/unit tests."""

    def __init__(self, dimension: int = 64) -> None:
        self._dim = dimension

    @property
    def model_name(self) -> str:
        return f"deterministic-test-hash-{self._dim}"

    @property
    def is_mock(self) -> bool:
        return True

    @property
    def dimension(self) -> int:
        return self._dim

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self._dim
            tokens = [t.lower() for t in text.split() if t.strip()]
            for tok in tokens:
                digest = hashlib.sha256(tok.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:2], "big") % self._dim
                sign = 1.0 if digest[2] % 2 == 0 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def rank_semantic(
    query: str,
    candidates: list[tuple[str, str, str]],
    provider: EmbeddingProvider,
    *,
    limit: int = 10,
) -> list[RetrievalResult]:
    """Rank `(item_id, title, text)` candidates using an EmbeddingProvider."""
    if not candidates:
        return []
    q_vec = provider.embed_texts([query])[0]
    d_vecs = provider.embed_texts([f"{title} {text}" for _, title, text in candidates])
    scored = [
        (cosine_similarity(q_vec, dv), item_id, title, text)
        for (item_id, title, text), dv in zip(candidates, d_vecs, strict=True)
    ]
    scored.sort(key=lambda row: row[0], reverse=True)
    return [
        RetrievalResult(
            rank=idx,
            strategy=RetrievalStrategy.SEMANTIC,
            score=score,
            semantic_score=score,
            paper_id=item_id,
            title=title,
            snippet=text[:280],
            is_mock_semantic=provider.is_mock,
        )
        for idx, (score, item_id, title, text) in enumerate(scored[:limit], start=1)
    ]
