"""Deterministic scientific annotation assistance engine (Phase 10.2.6).

Zero unapproved dependencies; never claims calibrated probabilities or silently
assigns human labels.
"""

from __future__ import annotations

import collections
import math
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

ASSISTANCE_VERSION = "1.0.0"

_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "are",
        "was",
        "were",
        "have",
        "has",
        "had",
        "not",
        "but",
        "can",
        "may",
        "will",
        "into",
        "than",
        "more",
        "less",
        "also",
        "been",
        "being",
        "their",
        "there",
        "these",
        "those",
        "such",
        "both",
        "between",
        "during",
        "after",
        "before",
        "which",
        "when",
        "while",
        "where",
        "over",
        "under",
        "about",
        "using",
        "used",
    }
)
_TOKEN_RE = re.compile(r"[a-z][a-z0-9\-]{2,}")
_NUM_RE = re.compile(
    r"(?<!\w)\d+(?:\.\d+)?(?:%|(?:\s*(?:mg|kg|g|ml|nm|mm|cm|fold|years?|days?|months?)\b))?",
    re.I,
)
_NEG_TERMS: frozenset[str] = frozenset(
    {
        "no",
        "not",
        "never",
        "none",
        "neither",
        "nor",
        "without",
        "fails",
        "failed",
        "absence",
        "absent",
    }
)
_DIR_TERMS: frozenset[str] = frozenset(
    {
        "increase",
        "increases",
        "increased",
        "higher",
        "greater",
        "improve",
        "improves",
        "improved",
        "elevated",
        "decrease",
        "decreases",
        "decreased",
        "lower",
        "reduce",
        "reduces",
        "reduced",
        "inhibit",
        "inhibits",
        "inhibited",
        "suppress",
        "suppresses",
    }
)


def _extract_tokens(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS]


def _extract_numbers(text: str) -> list[str]:
    return sorted({m.group(0).strip().lower() for m in _NUM_RE.finditer(text)})


def _extract_terms_from_set(text: str, vocab: frozenset[str]) -> list[str]:
    words = set(re.findall(r"[a-z]+", text.lower()))
    return sorted(words & vocab)


@dataclass(frozen=True)
class RankedSentence:
    index: int
    score: float
    matched_terms: list[str]
    text_preview: str


@dataclass(frozen=True)
class AssistanceReport:
    assistance_version: str
    claim_keywords: list[str]
    claim_numbers: list[str]
    claim_negations: list[str]
    claim_comparisons: list[str]
    relevant_sentence_ids: list[int]
    ranked_sentences: list[dict[str, Any]]
    matched_terms: list[str]
    missing_concepts: list[str]
    numerical_agreements: list[str]
    numerical_discrepancies: list[str]
    negation_conflicts: list[str]
    contradiction_indicators: list[str]
    coverage_ratio: float
    review_priority: str
    priority_score: float
    explanation: str
    limitations: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _score_sentences_bm25(
    query_tokens: list[str],
    sentences: Sequence[str],
) -> list[tuple[int, float, list[str]]]:
    if not sentences or not query_tokens:
        return []
    q_set = set(query_tokens)
    sent_toks = [_extract_tokens(s) for s in sentences]
    n = len(sent_toks)
    avgdl = sum(len(t) for t in sent_toks) / max(n, 1)
    df: dict[str, int] = collections.Counter()
    for toks in sent_toks:
        for term in set(toks) & q_set:
            df[term] += 1

    scored: list[tuple[int, float, list[str]]] = []
    for idx, toks in enumerate(sent_toks):
        tf = collections.Counter(toks)
        dl = len(toks) or 1
        score = 0.0
        matched: list[str] = []
        for term in sorted(q_set):
            if tf[term] == 0:
                continue
            matched.append(term)
            idf = math.log(1.0 + (n - df[term] + 0.5) / (df[term] + 0.5))
            denom = tf[term] + 1.5 * (1.0 - 0.75 + 0.75 * (dl / max(avgdl, 1.0)))
            score += idf * ((tf[term] * 2.5) / denom)
        scored.append((idx, round(score, 4), matched))
    scored.sort(key=lambda item: (-item[1], item[0]))
    return scored


def analyze_claim_evidence(
    claim_text: str,
    sentences: Sequence[str],
    *,
    top_k: int = 3,
) -> AssistanceReport:
    """Produce deterministic, non-probabilistic evidence analysis for one pair."""
    c_tokens = _extract_tokens(claim_text)
    c_keywords = sorted(set(c_tokens))
    c_nums = _extract_numbers(claim_text)
    c_negs = _extract_terms_from_set(claim_text, _NEG_TERMS)
    c_dirs = _extract_terms_from_set(claim_text, _DIR_TERMS)

    full_ev = " ".join(sentences)
    e_tokens_set = set(_extract_tokens(full_ev))
    e_nums = _extract_numbers(full_ev)
    e_negs = _extract_terms_from_set(full_ev, _NEG_TERMS)
    e_dirs = _extract_terms_from_set(full_ev, _DIR_TERMS)

    matched = sorted(set(c_keywords) & e_tokens_set)
    missing = sorted(set(c_keywords) - e_tokens_set)
    coverage = round(len(matched) / len(c_keywords), 4) if c_keywords else 0.0

    num_agree = sorted(set(c_nums) & set(e_nums))
    num_disc = sorted(set(c_nums) - set(e_nums))

    neg_conflicts: list[str] = []
    if bool(c_negs) != bool(e_negs) and coverage >= 0.25:
        neg_conflicts.append(
            f"Negation asymmetry: claim={c_negs or ['none']} vs evidence={e_negs or ['none']}."
        )

    indicators: list[str] = []
    if num_disc and e_nums:
        indicators.append(f"Claim values not verbatim in evidence: {num_disc[:5]}")
    if neg_conflicts:
        indicators.extend(neg_conflicts)
    inc_terms = {
        "increase",
        "increases",
        "increased",
        "higher",
        "greater",
        "improve",
        "improves",
        "improved",
        "elevated",
    }
    dec_terms = {
        "decrease",
        "decreases",
        "decreased",
        "lower",
        "reduce",
        "reduces",
        "reduced",
        "inhibit",
        "inhibits",
        "inhibited",
        "suppress",
        "suppresses",
    }
    if (set(c_dirs) & inc_terms and set(e_dirs) & dec_terms) or (
        set(c_dirs) & dec_terms and set(e_dirs) & inc_terms
    ):
        indicators.append("Opposite directional terms detected between claim and evidence.")

    ranked_raw = _score_sentences_bm25(c_tokens, sentences)
    top_ranked = [
        asdict(
            RankedSentence(
                index=idx,
                score=sc,
                matched_terms=mt,
                text_preview=sentences[idx][:160],
            )
        )
        for idx, sc, mt in ranked_raw[:top_k]
        if sc > 0.0
    ]
    rel_ids = [int(r["index"]) for r in top_ranked]

    priority_score = round(
        coverage * 0.5
        + (0.25 if neg_conflicts else 0.0)
        + (0.2 if indicators else 0.0)
        + (0.15 if num_disc else 0.0),
        4,
    )
    priority = (
        "HIGH" if priority_score >= 0.55 else ("MEDIUM" if priority_score >= 0.30 else "STANDARD")
    )

    explanation = (
        f"Matched {len(matched)}/{len(c_keywords)} claim keywords "
        f"({coverage * 100:.1f}% coverage); "
        f"{len(rel_ids)} candidate sentence(s) highlighted; "
        f"{len(indicators)} potential conflict indicator(s)."
    )
    return AssistanceReport(
        assistance_version=ASSISTANCE_VERSION,
        claim_keywords=c_keywords,
        claim_numbers=c_nums,
        claim_negations=c_negs,
        claim_comparisons=c_dirs,
        relevant_sentence_ids=rel_ids,
        ranked_sentences=top_ranked,
        matched_terms=matched,
        missing_concepts=missing,
        numerical_agreements=num_agree,
        numerical_discrepancies=num_disc,
        negation_conflicts=neg_conflicts,
        contradiction_indicators=indicators,
        coverage_ratio=coverage,
        review_priority=priority,
        priority_score=priority_score,
        explanation=explanation,
        limitations=(
            "Deterministic lexical/numeric heuristics only — NOT calibrated probabilities "
            "and NOT verified scientific entailment. Always judge independently."
        ),
    )
