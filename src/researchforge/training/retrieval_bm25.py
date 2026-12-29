"""Deterministic pure-Python BM25 lexical evidence retriever (Phase 10.2.4)."""

from __future__ import annotations

import collections
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Deterministic lowercase alphanumeric tokenizer."""
    return _TOKEN_RE.findall(text.lower())


@dataclass(frozen=True)
class RetrievalHit:
    doc_id: str
    rank: int
    score: float


class BM25Retriever:
    """In-memory Okapi BM25 retriever with deterministic tie-breaking by doc_id."""

    def __init__(
        self,
        documents: Sequence[tuple[str, str]],
        *,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self.k1 = k1
        self.b = b
        self.doc_ids: list[str] = []
        self.doc_lens: list[int] = []
        self.postings: dict[str, list[tuple[int, int]]] = collections.defaultdict(list)
        total_len = 0
        for idx, (doc_id, text) in enumerate(documents):
            toks = tokenize(text)
            self.doc_ids.append(doc_id)
            dl = len(toks)
            self.doc_lens.append(dl)
            total_len += dl
            tf = collections.Counter(toks)
            for term, count in tf.items():
                self.postings[term].append((idx, count))
        self.n_docs = len(self.doc_ids)
        self.avgdl = (total_len / self.n_docs) if self.n_docs else 1.0
        self.idf: dict[str, float] = {}
        for term, plist in self.postings.items():
            df = len(plist)
            self.idf[term] = math.log(1.0 + (self.n_docs - df + 0.5) / (df + 0.5))

    def search(
        self,
        query: str,
        *,
        top_k: int = 10,
        exclude_doc_ids: set[str] | None = None,
    ) -> list[RetrievalHit]:
        if top_k <= 0 or not self.n_docs:
            return []
        q_toks = tokenize(query)
        scores: dict[int, float] = collections.defaultdict(float)
        for term in q_toks:
            idf = self.idf.get(term)
            if idf is None:
                continue
            for idx, tf in self.postings[term]:
                dl = self.doc_lens[idx]
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / self.avgdl))
                scores[idx] += idf * ((tf * (self.k1 + 1.0)) / denom)
        candidates = [
            (score, self.doc_ids[idx])
            for idx, score in scores.items()
            if not exclude_doc_ids or self.doc_ids[idx] not in exclude_doc_ids
        ]
        # Deterministic sort: descending score, ascending doc_id
        candidates.sort(key=lambda item: (-item[0], item[1]))
        return [
            RetrievalHit(doc_id=did, rank=rank, score=round(score, 6))
            for rank, (score, did) in enumerate(candidates[:top_k], start=1)
        ]


def evaluate_retrieval(
    ranked_doc_ids_per_query: Sequence[Sequence[str]],
    relevant_doc_ids_per_query: Sequence[set[str]],
    *,
    ks: Sequence[int] = (1, 3, 5, 10),
) -> dict[str, float | int]:
    """Compute Recall@K, MRR, and nDCG@10 on queries with known relevance judgments."""
    total = 0
    recall_sums: dict[int, float] = {k: 0.0 for k in ks}
    mrr_sum = 0.0
    ndcg_sum = 0.0
    failures = 0
    for ranked, relevant in zip(ranked_doc_ids_per_query, relevant_doc_ids_per_query, strict=True):
        if not relevant:
            continue
        total += 1
        for k in ks:
            hits = sum(1 for d in ranked[:k] if d in relevant)
            recall_sums[k] += hits / len(relevant)
        rr = 0.0
        for rank, d in enumerate(ranked, start=1):
            if d in relevant:
                rr = 1.0 / rank
                break
        mrr_sum += rr
        if rr == 0.0:
            failures += 1
        dcg = sum(
            1.0 / math.log2(rank + 1)
            for rank, d in enumerate(ranked[:10], start=1)
            if d in relevant
        )
        ideal_hits = min(len(relevant), 10)
        idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
        ndcg_sum += (dcg / idcg) if idcg > 0 else 0.0
    if total == 0:
        return {"queries_evaluated": 0}
    out: dict[str, float | int] = {"queries_evaluated": total}
    for k in ks:
        out[f"recall_at_{k}"] = round(recall_sums[k] / total, 6)
    out["mrr"] = round(mrr_sum / total, 6)
    out["ndcg_at_10"] = round(ndcg_sum / total, 6)
    out["retrieval_failure_rate"] = round(failures / total, 6)
    return out
