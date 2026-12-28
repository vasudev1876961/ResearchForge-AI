"""Citation resolution, consistency checking, and export (WP2.12).

NOTE: A resolved DOI or bibliographic record establishes bibliographic identity,
NOT the scientific truth of claims made within that paper.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from difflib import SequenceMatcher

from researchforge.literature.contracts import (
    CitationReference,
    CitationResolutionResult,
    CitationResolutionStatus,
    IdentifierScheme,
    LiteratureQuery,
    ScientificPaper,
)
from researchforge.literature.http import LiteratureHttpError
from researchforge.literature.normalization import (
    normalize_doi,
    normalize_title,
    parse_arxiv_id,
)
from researchforge.literature.providers.base import LiteratureProvider


def resolve_citation(
    citation: CitationReference,
    providers: Sequence[LiteratureProvider],
) -> CitationResolutionResult:
    """Resolve a citation against ordered providers and flag metadata conflicts."""
    checked: list[str] = []
    unavailable: list[str] = []
    conflicts: list[str] = []
    matched: ScientificPaper | None = None

    norm_doi = normalize_doi(citation.doi)
    ax_base, ax_ver = parse_arxiv_id(citation.arxiv_id)

    # 1. Strong DOI lookup
    if norm_doi:
        for provider in providers:
            caps = provider.capabilities()
            if not caps.supports_doi_lookup:
                continue
            checked.append(caps.name)
            try:
                paper = provider.lookup_by_doi(norm_doi)
            except LiteratureHttpError:
                unavailable.append(caps.name)
                continue
            if paper is not None:
                matched = paper
                break

    # 2. arXiv lookup
    if matched is None and ax_base:
        target = f"{ax_base}{ax_ver or ''}"
        for provider in providers:
            caps = provider.capabilities()
            if caps.name != "arxiv" or not caps.supports_id_lookup:
                continue
            checked.append(caps.name)
            try:
                paper = provider.lookup_by_id(target)
            except LiteratureHttpError:
                unavailable.append(caps.name)
                continue
            if paper is not None:
                matched = paper
                break

    # 3. Title search fallback
    if matched is None and citation.title:
        norm_q_title = normalize_title(citation.title)
        for provider in providers:
            caps = provider.capabilities()
            if not caps.supports_search:
                continue
            if caps.name not in checked:
                checked.append(caps.name)
            try:
                candidates, _ = provider.search(LiteratureQuery(text=citation.title, limit=5))
            except LiteratureHttpError:
                unavailable.append(caps.name)
                continue
            strong = [
                (SequenceMatcher(None, norm_q_title, p.normalized_title).ratio(), p)
                for p in candidates
            ]
            strong.sort(key=lambda pair: pair[0], reverse=True)
            if strong and strong[0][0] >= 0.90:
                if len(strong) > 1 and strong[1][0] >= 0.90:
                    return CitationResolutionResult(
                        citation=citation,
                        status=CitationResolutionStatus.AMBIGUOUS,
                        providers_checked=tuple(checked),
                        note="Multiple candidates matched title with high similarity.",
                    )
                matched = strong[0][1]
                break

    if matched is None:
        if unavailable and len(unavailable) >= len(checked) and checked:
            return CitationResolutionResult(
                citation=citation,
                status=CitationResolutionStatus.PROVIDER_UNAVAILABLE,
                providers_checked=tuple(checked),
                note=f"All checked providers unavailable: {', '.join(unavailable)}.",
            )
        return CitationResolutionResult(
            citation=citation,
            status=CitationResolutionStatus.NOT_FOUND,
            providers_checked=tuple(checked),
            note="No matching bibliographic record found.",
        )

    # Check bibliographic consistency
    if citation.title:
        sim = SequenceMatcher(
            None, normalize_title(citation.title), matched.normalized_title
        ).ratio()
        if sim < 0.75:
            conflicts.append(f"title_mismatch(sim={sim:.2f})")
    if (
        citation.year
        and matched.publication_date
        and matched.publication_date.year
        and abs(citation.year - matched.publication_date.year) > 1
    ):
        conflicts.append(
            f"year_mismatch(cited={citation.year}, resolved={matched.publication_date.year})"
        )

    if conflicts:
        return CitationResolutionResult(
            citation=citation,
            status=CitationResolutionStatus.METADATA_CONFLICT,
            matched_paper=matched,
            providers_checked=tuple(checked),
            conflicts=tuple(conflicts),
            note="Bibliographic record found but conflicts with cited metadata.",
        )

    has_strong_id = bool(
        matched.get_identifier(IdentifierScheme.DOI)
        or matched.get_identifier(IdentifierScheme.ARXIV)
    )
    status = (
        CitationResolutionStatus.RESOLVED
        if has_strong_id and matched.authors and matched.publication_date
        else CitationResolutionStatus.PARTIALLY_RESOLVED
    )
    return CitationResolutionResult(
        citation=citation,
        status=status,
        matched_paper=matched,
        providers_checked=tuple(checked),
        note="Bibliographic identity resolved (does not verify scientific claims).",
    )


def _bibtex_key(paper: ScientificPaper) -> str:
    first_author = "unknown"
    if paper.authors:
        parts = re.findall(r"[A-Za-z]+", paper.authors[0].name)
        if parts:
            first_author = parts[-1].lower()
    year = (
        str(paper.publication_date.year)
        if paper.publication_date and paper.publication_date.year
        else "nd"
    )
    title_word = "work"
    t_parts = re.findall(r"[A-Za-z0-9]+", paper.title)
    if t_parts:
        title_word = t_parts[0].lower()
    return f"{first_author}{year}{title_word}"


def format_bibtex(paper: ScientificPaper) -> str:
    """Export a paper as BibTeX without fabricating missing fields."""
    key = _bibtex_key(paper)
    entry_type = "article" if paper.venue else "misc"
    fields: list[str] = [f"  title = {{{paper.title}}}"]
    if paper.authors:
        fields.append(f"  author = {{{' and '.join(a.name for a in paper.authors)}}}")
    if paper.publication_date and paper.publication_date.year:
        fields.append(f"  year = {{{paper.publication_date.year}}}")
    if paper.venue:
        fields.append(f"  journal = {{{paper.venue.name}}}")
    doi = paper.get_identifier(IdentifierScheme.DOI)
    if doi:
        fields.append(f"  doi = {{{doi}}}")
    ax = paper.get_identifier(IdentifierScheme.ARXIV)
    if ax:
        fields.append(f"  eprint = {{{ax}}}")
        fields.append("  archivePrefix = {arXiv}")
    if paper.source_url:
        fields.append(f"  url = {{{paper.source_url}}}")
    return f"@{entry_type}{{{key},\n" + ",\n".join(fields) + "\n}"


def format_human_citation(paper: ScientificPaper) -> str:
    """Export concise human-readable bibliographic citation."""
    authors = ", ".join(a.name for a in paper.authors[:5])
    if len(paper.authors) > 5:
        authors += " et al."
    year = (
        f"({paper.publication_date.year})"
        if paper.publication_date and paper.publication_date.year
        else "(n.d.)"
    )
    venue = f" {paper.venue.name}." if paper.venue else ""
    doi = paper.get_identifier(IdentifierScheme.DOI)
    ax = paper.get_identifier(IdentifierScheme.ARXIV)
    ident = f" doi:{doi}" if doi else (f" arXiv:{ax}" if ax else "")
    prefix = f"{authors} " if authors else ""
    return f"{prefix}{year}. {paper.title}.{venue}{ident}".strip()


def export_citations(papers: Sequence[ScientificPaper], fmt: str = "bibtex") -> str:
    """Export citations in `bibtex`, `json`, or `text` format."""
    if fmt == "bibtex":
        return "\n\n".join(format_bibtex(p) for p in papers)
    if fmt == "text":
        return "\n".join(format_human_citation(p) for p in papers)
    if fmt == "json":
        payload = [p.model_dump(mode="json") for p in papers]
        return json.dumps(payload, indent=2, sort_keys=True)
    raise ValueError(f"Unsupported citation export format: {fmt!r}")
