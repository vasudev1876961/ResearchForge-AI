"""Unit tests for normalization, dedup, citations, chunking, retrieval, and KG."""

from __future__ import annotations

from pathlib import Path

import pytest

from researchforge.core.contracts import ProvenanceCategory, VerificationOutcome
from researchforge.literature.chunking import ChunkingConfig, chunk_sections, chunk_to_evidence
from researchforge.literature.citations import (
    export_citations,
    format_bibtex,
    format_human_citation,
    resolve_citation,
)
from researchforge.literature.contracts import (
    CitationReference,
    CitationResolutionStatus,
    DeduplicationRelation,
    ExtractionStatus,
    IdentifierScheme,
    LiteratureProvenance,
    PaperAuthor,
    PaperIdentifier,
    PublicationDate,
    PublicationType,
    PublicationVenue,
    RetrievalResult,
    RetrievalStrategy,
    ScientificPaper,
)
from researchforge.literature.deduplication import compare_papers, deduplicate_papers
from researchforge.literature.graph import ScientificKnowledgeGraph
from researchforge.literature.hybrid import fuse_rrf, fuse_weighted
from researchforge.literature.normalization import (
    map_publication_type,
    normalize_doi,
    normalize_openalex_id,
    normalize_publication_date,
    normalize_title,
    normalize_url,
    parse_arxiv_id,
    reconstruct_openalex_abstract,
)
from researchforge.literature.parsing import ParsedDocument, ParsedPage, extract_sections
from researchforge.literature.semantic import (
    DeterministicTestEmbeddingProvider,
    rank_semantic,
)
from researchforge.literature.training_contracts import (
    ClaimEvidenceTrainingExample,
    QueryDocumentRelevance,
    QueryPassageRelevance,
)

pytestmark = pytest.mark.unit


def _make_paper(
    title: str,
    *,
    doi: str | None = None,
    arxiv: str | None = None,
    version: str | None = None,
    authors: tuple[str, ...] = ("Alice Smith",),
    year: int | None = 2024,
    pub_type: PublicationType = PublicationType.PREPRINT,
    refs: tuple[str, ...] = (),
    oa_id: str | None = None,
) -> ScientificPaper:
    ids: list[PaperIdentifier] = []
    if doi:
        ids.append(PaperIdentifier(scheme=IdentifierScheme.DOI, value=doi))
    if arxiv:
        ids.append(PaperIdentifier(scheme=IdentifierScheme.ARXIV, value=arxiv, version=version))
    if oa_id:
        ids.append(PaperIdentifier(scheme=IdentifierScheme.OPENALEX, value=oa_id))
    return ScientificPaper(
        title=title,
        normalized_title=normalize_title(title),
        publication_type=pub_type,
        version=version,
        identifiers=tuple(ids),
        authors=tuple(PaperAuthor(name=a, normalized_name=a.lower()) for a in authors),
        publication_date=PublicationDate(year=year) if year else None,
        venue=PublicationVenue(name="NeurIPS", normalized_name="neurips")
        if pub_type == PublicationType.CONFERENCE_PAPER
        else None,
        topics=("optimization",),
        referenced_ids=refs,
        provenance=(LiteratureProvenance(provider="test_fixture", provider_record_id=title[:16]),),
    )


def test_normalization_helpers() -> None:
    assert normalize_doi("https://doi.org/10.1000/ABC.123.") == "10.1000/abc.123"
    assert normalize_doi("doi:10.48550/arXiv.2409.11321") == "10.48550/arxiv.2409.11321"
    assert normalize_doi("not-a-doi") is None

    assert parse_arxiv_id("https://arxiv.org/abs/2409.11321v2") == ("2409.11321", "v2")
    assert parse_arxiv_id("arXiv:2409.11321.pdf") == ("2409.11321", None)
    assert parse_arxiv_id("invalid") == (None, None)

    assert normalize_openalex_id("https://openalex.org/w123456") == "W123456"
    assert normalize_openalex_id("bad") is None
    assert normalize_url("https://example.org/p.pdf") == "https://example.org/p.pdf"
    assert normalize_url("ftp://example.org/p.pdf") is None
    assert normalize_publication_date(iso="2024-09-17").year == 2024  # type: ignore[union-attr]
    assert map_publication_type("proceedings-article") == PublicationType.CONFERENCE_PAPER
    assert reconstruct_openalex_abstract({"SOAP": [0], "beats": [1], "AdamW": [2]}) == (
        "SOAP beats AdamW"
    )
    assert reconstruct_openalex_abstract(None) is None


def test_deduplication_distinguishes_versions_and_title_only() -> None:
    p1 = _make_paper("SOAP Optimizer", doi="10.1000/soap", authors=("Nikhil Vyas",))
    p2 = _make_paper("SOAP Optimizer", doi="10.1000/soap", authors=("Nikhil Vyas",))
    assert compare_papers(p1, p2).relation == DeduplicationRelation.EXACT_DUPLICATE

    ax_v1 = _make_paper("SOAP Optimizer", arxiv="2409.11321", version="v1")
    ax_v2 = _make_paper("SOAP Optimizer", arxiv="2409.11321", version="v2")
    assert compare_papers(ax_v1, ax_v2).relation == DeduplicationRelation.VERSION_OF

    ax_pub = _make_paper(
        "SOAP Optimizer", arxiv="2409.11321", pub_type=PublicationType.CONFERENCE_PAPER
    )
    assert compare_papers(ax_v1, ax_pub).relation == DeduplicationRelation.PREPRINT_OF_PUBLISHED

    # Same title but different authors/year must NOT merge automatically!
    t1 = _make_paper("Deep Learning Survey", authors=("Alice One",), year=2020)
    t2 = _make_paper("Deep Learning Survey", authors=("Bob Two",), year=2024)
    assert compare_papers(t1, t2).relation == DeduplicationRelation.UNCERTAIN_MATCH

    canonical, decisions = deduplicate_papers([p1, p2, ax_v1, ax_v2])
    assert len(canonical) == 3  # p1+p2 merged; ax_v1 & ax_v2 preserved!
    assert any(d.relation == DeduplicationRelation.EXACT_DUPLICATE for d in decisions)
    assert any(d.relation == DeduplicationRelation.VERSION_OF for d in decisions)


def test_citation_export_and_resolution_helpers() -> None:
    p = _make_paper("Muon Study", doi="10.1000/muon", arxiv="2410.00001", year=2024)
    bib = format_bibtex(p)
    assert "doi = {10.1000/muon}" in bib
    assert "Muon Study" in format_human_citation(p)
    assert "Muon Study" in export_citations([p], fmt="json")
    assert "Muon Study" in export_citations([p], fmt="text")
    with pytest.raises(ValueError):
        export_citations([p], fmt="xml")

    class _StubProvider:
        def capabilities(self):  # type: ignore[no-untyped-def]
            from researchforge.literature.providers.base import ProviderCapabilities

            return ProviderCapabilities(name="crossref", supports_doi_lookup=True)

        def lookup_by_doi(self, doi: str):  # type: ignore[no-untyped-def]
            return p if doi == "10.1000/muon" else None

        def lookup_by_id(self, identifier: str):  # type: ignore[no-untyped-def]
            return None

        def search(self, query):  # type: ignore[no-untyped-def]
            return [p], None

    ok = resolve_citation(
        CitationReference(
            raw_citation="Muon 2024", doi="10.1000/muon", title="Muon Study", year=2024
        ),
        [_StubProvider()],  # type: ignore[list-item]
    )
    assert ok.status == CitationResolutionStatus.RESOLVED

    conflict = resolve_citation(
        CitationReference(
            raw_citation="Bad year", doi="10.1000/muon", title="Unrelated", year=1999
        ),
        [_StubProvider()],  # type: ignore[list-item]
    )
    assert conflict.status == CitationResolutionStatus.METADATA_CONFLICT
    assert conflict.conflicts


def test_sections_chunking_and_evidence() -> None:
    parsed = ParsedDocument(
        pages=(
            ParsedPage(
                page_number=1,
                raw_text="Abstract\nThis studies SOAP.\n\nIntroduction\n" + ("word " * 80),
                normalized_text="Abstract This studies SOAP.",
            ),
        ),
        page_count=1,
        status=ExtractionStatus.EXTRACTED,
        parser_name="pypdf",
        parser_version="test",
        metadata={},
        errors=(),
    )
    sections = extract_sections("doc-1", parsed)
    assert [s.canonical_name for s in sections] == ["abstract", "introduction"]
    chunks = chunk_sections(
        sections, paper_id="p-1", config=ChunkingConfig(max_chars=150, overlap_chars=20)
    )
    assert len(chunks) >= 2
    ev = chunk_to_evidence(chunks[0])
    assert ev.exact_text == chunks[0].text
    assert ev.text_sha256 == chunks[0].text_sha256


def test_semantic_mock_hybrid_and_knowledge_graph(tmp_path: Path) -> None:
    embedder = DeterministicTestEmbeddingProvider(dimension=32)
    assert embedder.is_mock is True
    sem = rank_semantic(
        "SOAP optimizer",
        [
            ("p1", "SOAP Optimizer", "second order optimization"),
            ("p2", "Cat Breeds", "feline care"),
        ],
        embedder,
    )
    assert sem[0].is_mock_semantic is True

    lex = [
        RetrievalResult(
            rank=1, strategy=RetrievalStrategy.LEXICAL, score=2.5, lexical_score=2.5, paper_id="p1"
        )
    ]
    # Empty semantic MUST fall back honestly to LEXICAL (not HYBRID)
    fb = fuse_rrf(lex, [])
    assert fb[0].strategy == RetrievalStrategy.LEXICAL
    fused = fuse_rrf(lex, sem)
    assert fused[0].strategy == RetrievalStrategy.HYBRID
    assert fused[0].is_mock_semantic is True
    wf = fuse_weighted(lex, sem)
    assert wf[0].strategy == RetrievalStrategy.HYBRID

    p1 = _make_paper("Paper A", oa_id="W1", refs=("W2",))
    p2 = _make_paper("Paper B", oa_id="W2")
    kg = ScientificKnowledgeGraph()
    kg.ingest_papers([p1, p2])
    stats = kg.stats()
    assert stats["node_count"] >= 4
    assert stats["edges_by_type"].get("REFERENCES") == 1
    assert any("W2" in n or "paper:" in n for n in kg.paper_neighbors(p1.paper_id))
    kg.export_json(tmp_path / "kg.json")
    kg.export_graphml(tmp_path / "kg.graphml")
    assert (tmp_path / "kg.json").exists()
    assert (tmp_path / "kg.graphml").exists()

    # Training foundation DTOs validate cleanly
    assert (
        QueryDocumentRelevance(
            query="soap",
            paper_id=p1.paper_id,
            relevance_grade=2,
            provenance=ProvenanceCategory.HUMAN_VERIFIED,
            annotator="tester",
        ).relevance_grade
        == 2
    )
    assert (
        QueryPassageRelevance(
            query="soap",
            chunk_id="c1",
            is_positive=True,
            provenance=ProvenanceCategory.HUMAN_VERIFIED,
            annotator="tester",
        ).is_positive
        is True
    )
    assert (
        ClaimEvidenceTrainingExample(
            claim_text="SOAP converged faster.",
            label=VerificationOutcome.INSUFFICIENT_EVIDENCE,
            provenance=ProvenanceCategory.HUMAN_VERIFIED,
        ).label
        == VerificationOutcome.INSUFFICIENT_EVIDENCE
    )
