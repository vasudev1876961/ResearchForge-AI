"""Deterministic-first paper deduplication engine (WP2.11)."""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher

from researchforge.literature.contracts import (
    DeduplicationDecision,
    DeduplicationRelation,
    IdentifierScheme,
    PublicationType,
    ScientificPaper,
)


@dataclass(frozen=True, slots=True)
class DeduplicationThresholds:
    probable_title_similarity: float = 0.92
    uncertain_title_similarity: float = 0.80
    min_author_overlap_for_probable: float = 0.5


def _author_last_names(paper: ScientificPaper) -> set[str]:
    names: set[str] = set()
    for author in paper.authors:
        base = (author.normalized_name or author.name).strip().lower()
        parts = base.split()
        if parts:
            names.add(parts[-1])
    return names


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _extract_version(paper: ScientificPaper, scheme: IdentifierScheme) -> str | None:
    for ident in paper.identifiers:
        if ident.scheme == scheme and ident.version:
            return ident.version
    return paper.version


def compare_papers(
    left: ScientificPaper,
    right: ScientificPaper,
    *,
    thresholds: DeduplicationThresholds | None = None,
) -> DeduplicationDecision:
    """Classify relationship between two papers without merging on title alone."""
    cfg = thresholds or DeduplicationThresholds()
    evidence: list[str] = []

    # 1. Normalized DOI
    left_doi = left.get_identifier(IdentifierScheme.DOI)
    right_doi = right.get_identifier(IdentifierScheme.DOI)
    if left_doi and right_doi and left_doi == right_doi:
        evidence.append(f"exact_doi:{left_doi}")
        if left.version and right.version and left.version != right.version:
            return DeduplicationDecision(
                relation=DeduplicationRelation.VERSION_OF,
                left_paper_id=left.paper_id,
                right_paper_id=right.paper_id,
                confidence=1.0,
                evidence=(*evidence, f"versions:{left.version}!={right.version}"),
            )
        return DeduplicationDecision(
            relation=DeduplicationRelation.EXACT_DUPLICATE,
            left_paper_id=left.paper_id,
            right_paper_id=right.paper_id,
            confidence=1.0,
            evidence=tuple(evidence),
        )

    # 2. Canonical arXiv ID
    left_ax = left.get_identifier(IdentifierScheme.ARXIV)
    right_ax = right.get_identifier(IdentifierScheme.ARXIV)
    if left_ax and right_ax and left_ax == right_ax:
        evidence.append(f"exact_arxiv:{left_ax}")
        lv = _extract_version(left, IdentifierScheme.ARXIV)
        rv = _extract_version(right, IdentifierScheme.ARXIV)
        types = {left.publication_type, right.publication_type}
        if PublicationType.PREPRINT in types and (
            PublicationType.JOURNAL_ARTICLE in types or PublicationType.CONFERENCE_PAPER in types
        ):
            return DeduplicationDecision(
                relation=DeduplicationRelation.PREPRINT_OF_PUBLISHED,
                left_paper_id=left.paper_id,
                right_paper_id=right.paper_id,
                confidence=0.98,
                evidence=tuple(evidence),
            )
        if lv and rv and lv != rv:
            return DeduplicationDecision(
                relation=DeduplicationRelation.VERSION_OF,
                left_paper_id=left.paper_id,
                right_paper_id=right.paper_id,
                confidence=0.99,
                evidence=(*evidence, f"versions:{lv}!={rv}"),
            )
        return DeduplicationDecision(
            relation=DeduplicationRelation.EXACT_DUPLICATE,
            left_paper_id=left.paper_id,
            right_paper_id=right.paper_id,
            confidence=0.99,
            evidence=tuple(evidence),
        )

    # 3. OpenAlex exact ID
    left_oa = left.get_identifier(IdentifierScheme.OPENALEX)
    right_oa = right.get_identifier(IdentifierScheme.OPENALEX)
    if left_oa and right_oa and left_oa == right_oa:
        return DeduplicationDecision(
            relation=DeduplicationRelation.EXACT_DUPLICATE,
            left_paper_id=left.paper_id,
            right_paper_id=right.paper_id,
            confidence=0.99,
            evidence=(f"exact_openalex:{left_oa}",),
        )

    # 4. Cautious secondary signals (NEVER merge solely on title similarity)
    title_sim = SequenceMatcher(None, left.normalized_title, right.normalized_title).ratio()
    author_overlap = _jaccard(_author_last_names(left), _author_last_names(right))
    left_year = left.publication_date.year if left.publication_date else None
    right_year = right.publication_date.year if right.publication_date else None
    same_year = left_year is not None and right_year is not None and left_year == right_year

    if title_sim >= cfg.uncertain_title_similarity:
        evidence.append(f"title_sim:{title_sim:.3f}")
        evidence.append(f"author_overlap:{author_overlap:.3f}")
        if same_year:
            evidence.append(f"same_year:{left_year}")
        if (
            title_sim >= cfg.probable_title_similarity
            and author_overlap >= cfg.min_author_overlap_for_probable
            and same_year
        ):
            types = {left.publication_type, right.publication_type}
            rel = (
                DeduplicationRelation.PREPRINT_OF_PUBLISHED
                if PublicationType.PREPRINT in types and len(types) > 1
                else DeduplicationRelation.PROBABLE_MATCH
            )
            return DeduplicationDecision(
                relation=rel,
                left_paper_id=left.paper_id,
                right_paper_id=right.paper_id,
                confidence=round((title_sim * 0.6) + (author_overlap * 0.4), 3),
                evidence=tuple(evidence),
            )
        return DeduplicationDecision(
            relation=DeduplicationRelation.UNCERTAIN_MATCH,
            left_paper_id=left.paper_id,
            right_paper_id=right.paper_id,
            confidence=round(title_sim * 0.6, 3),
            evidence=tuple(evidence),
        )

    return DeduplicationDecision(
        relation=DeduplicationRelation.DISTINCT,
        left_paper_id=left.paper_id,
        right_paper_id=right.paper_id,
        confidence=0.95,
        evidence=(f"title_sim:{title_sim:.3f}",),
    )


def deduplicate_papers(
    papers: list[ScientificPaper],
    *,
    thresholds: DeduplicationThresholds | None = None,
) -> tuple[list[ScientificPaper], list[DeduplicationDecision]]:
    """Collapse exact/probable duplicates while preserving versions and uncertain matches."""
    canonical: list[ScientificPaper] = []
    decisions: list[DeduplicationDecision] = []
    merge_relations = {
        DeduplicationRelation.EXACT_DUPLICATE,
        DeduplicationRelation.PREPRINT_OF_PUBLISHED,
        DeduplicationRelation.PROBABLE_MATCH,
    }
    for candidate in papers:
        matched_idx: int | None = None
        for idx, existing in enumerate(canonical):
            dec = compare_papers(existing, candidate, thresholds=thresholds)
            if dec.relation != DeduplicationRelation.DISTINCT:
                decisions.append(dec)
            if dec.relation in merge_relations:
                matched_idx = idx
                break
        if matched_idx is None:
            canonical.append(candidate)
        else:
            canonical[matched_idx] = _merge_paper_metadata(canonical[matched_idx], candidate)
    return canonical, decisions


def _merge_paper_metadata(primary: ScientificPaper, secondary: ScientificPaper) -> ScientificPaper:
    """Merge non-conflicting identifiers, provenance, and missing fields."""
    seen_ids = {(i.scheme, i.value, i.version) for i in primary.identifiers}
    merged_ids = list(primary.identifiers)
    for ident in secondary.identifiers:
        key = (ident.scheme, ident.value, ident.version)
        if key not in seen_ids:
            merged_ids.append(ident)
            seen_ids.add(key)

    merged_prov = primary.provenance + secondary.provenance
    pub_type = (
        primary.publication_type
        if primary.publication_type not in {PublicationType.UNKNOWN, PublicationType.PREPRINT}
        else secondary.publication_type
        if secondary.publication_type != PublicationType.UNKNOWN
        else primary.publication_type
    )
    return primary.model_copy(
        update={
            "identifiers": tuple(merged_ids),
            "authors": primary.authors or secondary.authors,
            "venue": primary.venue or secondary.venue,
            "publication_date": primary.publication_date or secondary.publication_date,
            "abstract": primary.abstract or secondary.abstract,
            "topics": tuple(dict.fromkeys((*primary.topics, *secondary.topics))),
            "referenced_ids": tuple(
                dict.fromkeys((*primary.referenced_ids, *secondary.referenced_ids))
            ),
            "citation_count": (
                primary.citation_count
                if primary.citation_count is not None
                else secondary.citation_count
            ),
            "is_open_access": (
                primary.is_open_access
                if primary.is_open_access is not None
                else secondary.is_open_access
            ),
            "open_access_pdf_url": (primary.open_access_pdf_url or secondary.open_access_pdf_url),
            "publication_type": pub_type,
            "provenance": merged_prov,
        }
    )
