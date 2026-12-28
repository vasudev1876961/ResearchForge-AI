"""Structured domain-aware scientific literature query builder (WP3.2)."""

from __future__ import annotations

from dataclasses import dataclass

from researchforge.literature.normalization import normalize_whitespace

# Configurable domain hints — not hardcoded exclusively to AI/ML.
DOMAIN_ARXIV_CATEGORIES: dict[str, tuple[str, ...]] = {
    "machine_learning": ("cs.LG", "stat.ML"),
    "computer_vision": ("cs.CV",),
    "nlp": ("cs.CL",),
    "optimization": ("cs.LG", "math.OC"),
    "explainable_ai": ("cs.LG", "cs.AI"),
    "scientific_computing": ("cs.NA", "math.NA", "physics.comp-ph"),
    "physics": ("physics.gen-ph", "hep-ex"),
    "biology": ("q-bio",),
}

AMBIGUOUS_TERMS: frozenset[str] = frozenset(
    {"muon", "soap", "transformer", "attention", "diffusion", "adam", "graph", "alignment"}
)


@dataclass(frozen=True, slots=True)
class StructuredLiteratureQuery:
    """Provider-agnostic structured search request with provenance."""

    raw_text: str
    phrases: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    excluded_terms: tuple[str, ...] = ()
    domain: str | None = None
    arxiv_categories: tuple[str, ...] = ()
    year_from: int | None = None
    year_to: int | None = None

    @property
    def normalized_text(self) -> str:
        return normalize_whitespace(self.raw_text)

    @property
    def ambiguous_terms_detected(self) -> tuple[str, ...]:
        tokens = {t.lower().strip(".,;:!?()[]{}") for t in self.normalized_text.split()}
        return tuple(sorted(tokens & AMBIGUOUS_TERMS))

    def to_arxiv_query(self) -> str:
        """Render arXiv API search syntax with exact phrases, categories, and exclusions."""
        clauses: list[str] = []
        for phrase in self.phrases:
            clauses.append(f'all:"{normalize_whitespace(phrase)}"')
        for kw in self.keywords:
            clauses.append(f"all:{normalize_whitespace(kw)}")
        if not clauses and self.normalized_text:
            clauses.append(f"all:{self.normalized_text}")

        body = " AND ".join(clauses)
        cats = list(self.arxiv_categories)
        if not cats and self.domain and self.domain.lower() in DOMAIN_ARXIV_CATEGORIES:
            cats = list(DOMAIN_ARXIV_CATEGORIES[self.domain.lower()])
        if cats:
            cat_clause = " OR ".join(f"cat:{c}" for c in cats)
            body = f"({body}) AND ({cat_clause})"
        for neg in self.excluded_terms:
            body = f"{body} ANDNOT all:{normalize_whitespace(neg)}"
        return body

    def to_openalex_query(self) -> str:
        """Render OpenAlex search text preserving exact phrases and keywords."""
        parts: list[str] = [f'"{normalize_whitespace(p)}"' for p in self.phrases]
        parts.extend(normalize_whitespace(k) for k in self.keywords)
        if not parts:
            return self.normalized_text
        if self.domain and not any(self.domain.replace("_", " ") in p.lower() for p in parts):
            parts.append(self.domain.replace("_", " "))
        return " ".join(parts)

    def to_crossref_query(self) -> str:
        """Render Crossref free-text bibliographic query."""
        parts = [normalize_whitespace(p) for p in self.phrases]
        parts.extend(normalize_whitespace(k) for k in self.keywords)
        return " ".join(parts) if parts else self.normalized_text
