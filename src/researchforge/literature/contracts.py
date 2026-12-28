"""Typed domain contracts for scientific literature intelligence (WP2.3, WP2.26)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field, field_validator

from researchforge.core.models import DomainModel, new_id, utc_now


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Timestamps must be timezone-aware UTC datetimes.")
    return dt


class IdentifierScheme(StrEnum):
    DOI = "doi"
    ARXIV = "arxiv"
    OPENALEX = "openalex"
    CROSSREF = "crossref"
    SEMANTIC_SCHOLAR = "semantic_scholar"
    OTHER = "other"


class PublicationType(StrEnum):
    PREPRINT = "preprint"
    JOURNAL_ARTICLE = "journal_article"
    CONFERENCE_PAPER = "conference_paper"
    WORKSHOP_PAPER = "workshop_paper"
    BOOK_CHAPTER = "book_chapter"
    THESIS = "thesis"
    DATASET = "dataset"
    SOFTWARE = "software"
    UNKNOWN = "unknown"


class CitationResolutionStatus(StrEnum):
    RESOLVED = "RESOLVED"
    PARTIALLY_RESOLVED = "PARTIALLY_RESOLVED"
    AMBIGUOUS = "AMBIGUOUS"
    NOT_FOUND = "NOT_FOUND"
    METADATA_CONFLICT = "METADATA_CONFLICT"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    UNVERIFIED = "UNVERIFIED"


class DeduplicationRelation(StrEnum):
    EXACT_DUPLICATE = "EXACT_DUPLICATE"
    VERSION_OF = "VERSION_OF"
    PREPRINT_OF_PUBLISHED = "PREPRINT_OF_PUBLISHED"
    PROBABLE_MATCH = "PROBABLE_MATCH"
    UNCERTAIN_MATCH = "UNCERTAIN_MATCH"
    DISTINCT = "DISTINCT"


class ExtractionStatus(StrEnum):
    EXTRACTED = "EXTRACTED"
    SCANNED_NO_TEXT = "SCANNED_NO_TEXT"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class RetrievalStrategy(StrEnum):
    LEXICAL = "lexical"
    SEMANTIC = "semantic"
    HYBRID = "hybrid"


class GraphNodeType(StrEnum):
    PAPER = "paper"
    AUTHOR = "author"
    VENUE = "venue"
    TOPIC = "topic"
    METHOD = "method"
    DATASET = "dataset"
    CONCEPT = "concept"


class GraphEdgeType(StrEnum):
    AUTHORED_BY = "AUTHORED_BY"
    PUBLISHED_IN = "PUBLISHED_IN"
    CITES = "CITES"
    REFERENCES = "REFERENCES"
    VERSION_OF = "VERSION_OF"
    ASSOCIATED_WITH_TOPIC = "ASSOCIATED_WITH_TOPIC"
    USES_METHOD = "USES_METHOD"
    EVALUATED_ON = "EVALUATED_ON"


class EdgeProvenanceKind(StrEnum):
    AUTHORITATIVE_METADATA = "AUTHORITATIVE_METADATA"
    DETERMINISTIC_INFERENCE = "DETERMINISTIC_INFERENCE"
    UNVERIFIED_EXTRACTION = "UNVERIFIED_EXTRACTION"


class LiteratureErrorCategory(StrEnum):
    AUTH_FAILURE = "AUTH_FAILURE"
    RATE_LIMITED = "RATE_LIMITED"
    NETWORK_ERROR = "NETWORK_ERROR"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    PROVIDER_OUTAGE = "PROVIDER_OUTAGE"
    UNSUPPORTED_OPERATION = "UNSUPPORTED_OPERATION"
    RESOURCE_LIMIT = "RESOURCE_LIMIT"
    SECURITY_BLOCKED = "SECURITY_BLOCKED"


class LiteratureResourceLimits(DomainModel):
    """Configurable CPU/RAM/network safety bounds for Phase 2 operations."""

    http_timeout_seconds: float = Field(default=20.0, gt=0.0, le=120.0)
    http_max_retries: int = Field(default=3, ge=0, le=8)
    max_concurrent_requests: int = Field(default=2, ge=1, le=8)
    max_pdf_bytes: int = Field(default=25 * 1024 * 1024, ge=1024)
    max_json_response_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    max_pdf_pages: int = Field(default=150, ge=1, le=2000)
    index_batch_size: int = Field(default=64, ge=1, le=1000)
    embedding_batch_size: int = Field(default=16, ge=1, le=256)
    min_free_ram_mb_for_embeddings: int = Field(default=2048, ge=256)


class PaperIdentifier(DomainModel):
    scheme: IdentifierScheme
    value: str = Field(min_length=1, max_length=255)
    version: str | None = Field(default=None, max_length=32)


class AuthorAffiliation(DomainModel):
    name: str = Field(min_length=1, max_length=255)
    ror_id: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, max_length=16)


class PaperAuthor(DomainModel):
    name: str = Field(min_length=1, max_length=255)
    normalized_name: str | None = Field(default=None, max_length=255)
    orcid: str | None = Field(default=None, max_length=64)
    affiliations: tuple[AuthorAffiliation, ...] = Field(default=())


class PublicationVenue(DomainModel):
    name: str = Field(min_length=1, max_length=255)
    normalized_name: str | None = Field(default=None, max_length=255)
    venue_type: str | None = Field(default=None, max_length=64)
    issn: str | None = Field(default=None, max_length=64)


class PublicationDate(DomainModel):
    year: int | None = Field(default=None, ge=1600, le=2100)
    month: int | None = Field(default=None, ge=1, le=12)
    day: int | None = Field(default=None, ge=1, le=31)
    iso: str | None = Field(default=None, max_length=64)


class PaperAbstract(DomainModel):
    text: str = Field(min_length=1)
    source_provider: str = Field(min_length=1, max_length=64)
    is_reconstructed: bool = Field(default=False)


class LiteratureProvenance(DomainModel):
    provider: str = Field(min_length=1, max_length=64)
    provider_record_id: str = Field(min_length=1, max_length=255)
    retrieved_at: datetime = Field(default_factory=utc_now)
    source_url: str | None = Field(default=None, max_length=1000)
    query: str | None = Field(default=None, max_length=1000)
    normalization_version: str = Field(default="1.0.0", min_length=1, max_length=32)
    license_tag: str | None = Field(default=None, max_length=120)
    raw_artifact_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @field_validator("retrieved_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class ScientificPaper(DomainModel):
    """Normalized scientific publication record preserving partial metadata."""

    paper_id: str = Field(default_factory=new_id, min_length=1)
    title: str = Field(min_length=1, max_length=1000)
    normalized_title: str = Field(min_length=1, max_length=1000)
    publication_type: PublicationType = Field(default=PublicationType.UNKNOWN)
    version: str | None = Field(default=None, max_length=32)
    identifiers: tuple[PaperIdentifier, ...] = Field(default=())
    authors: tuple[PaperAuthor, ...] = Field(default=())
    venue: PublicationVenue | None = Field(default=None)
    publication_date: PublicationDate | None = Field(default=None)
    abstract: PaperAbstract | None = Field(default=None)
    topics: tuple[str, ...] = Field(default=())
    referenced_ids: tuple[str, ...] = Field(default=())
    citation_count: int | None = Field(default=None, ge=0)
    is_open_access: bool | None = Field(default=None)
    open_access_pdf_url: str | None = Field(default=None, max_length=1000)
    source_url: str | None = Field(default=None, max_length=1000)
    provenance: tuple[LiteratureProvenance, ...] = Field(default=())
    raw_metadata: dict[str, Any] = Field(default_factory=dict)

    def get_identifier(self, scheme: IdentifierScheme) -> str | None:
        for ident in self.identifiers:
            if ident.scheme == scheme:
                return ident.value
        return None


class LiteratureQuery(DomainModel):
    text: str = Field(min_length=1, max_length=1000)
    year_from: int | None = Field(default=None, ge=1600, le=2100)
    year_to: int | None = Field(default=None, ge=1600, le=2100)
    limit: int = Field(default=10, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=1000)


class ProviderResponseMetadata(DomainModel):
    provider: str
    query: str | None = None
    total_available: int | None = None
    returned_count: int = Field(ge=0)
    latency_ms: float = Field(ge=0.0)
    retrieved_at: datetime = Field(default_factory=utc_now)
    from_cache: bool = False

    @field_validator("retrieved_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class RetrievalFailure(DomainModel):
    provider: str
    category: LiteratureErrorCategory
    message: str
    status_code: int | None = None
    retryable: bool = False
    occurred_at: datetime = Field(default_factory=utc_now)

    @field_validator("occurred_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class LiteratureSearchRequest(DomainModel):
    query: LiteratureQuery
    providers: tuple[str, ...] = Field(default=("arxiv", "openalex"))
    mode: str = Field(default="natural_language", pattern=r"^(natural_language|keyword|title)$")


class LiteratureSearchResult(DomainModel):
    query: LiteratureQuery
    papers: tuple[ScientificPaper, ...] = Field(default=())
    provider_metadata: tuple[ProviderResponseMetadata, ...] = Field(default=())
    failures: tuple[RetrievalFailure, ...] = Field(default=())


class CitationReference(DomainModel):
    raw_citation: str = Field(min_length=1, max_length=2000)
    title: str | None = Field(default=None, max_length=1000)
    authors: tuple[str, ...] = Field(default=())
    year: int | None = Field(default=None, ge=1600, le=2100)
    doi: str | None = Field(default=None, max_length=255)
    arxiv_id: str | None = Field(default=None, max_length=120)


class CitationResolutionResult(DomainModel):
    resolution_id: str = Field(default_factory=new_id, min_length=1)
    citation: CitationReference
    status: CitationResolutionStatus
    matched_paper: ScientificPaper | None = None
    providers_checked: tuple[str, ...] = Field(default=())
    conflicts: tuple[str, ...] = Field(default=())
    note: str = Field(default="")
    resolved_at: datetime = Field(default_factory=utc_now)

    @field_validator("resolved_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class DeduplicationDecision(DomainModel):
    relation: DeduplicationRelation
    left_paper_id: str
    right_paper_id: str
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: tuple[str, ...] = Field(default=())


class DocumentReference(DomainModel):
    document_id: str = Field(default_factory=new_id, min_length=1)
    paper_id: str | None = None
    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(ge=0)
    media_type: str = Field(default="application/pdf")
    source_url: str | None = None
    page_count: int | None = Field(default=None, ge=0)
    extraction_status: ExtractionStatus = ExtractionStatus.EXTRACTED
    parser_name: str = Field(default="pypdf")
    parser_version: str = Field(default="unknown")
    extraction_errors: tuple[str, ...] = Field(default=())
    acquired_at: datetime = Field(default_factory=utc_now)

    @field_validator("acquired_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class DocumentSection(DomainModel):
    section_id: str = Field(default_factory=new_id, min_length=1)
    document_id: str
    heading: str
    canonical_name: str | None = None
    start_page: int = Field(ge=1)
    end_page: int = Field(ge=1)
    text: str
    confidence: float = Field(ge=0.0, le=1.0)


class DocumentChunk(DomainModel):
    chunk_id: str = Field(default_factory=new_id, min_length=1)
    document_id: str
    paper_id: str | None = None
    section_name: str | None = None
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    char_start: int | None = Field(default=None, ge=0)
    char_end: int | None = Field(default=None, ge=0)
    text: str = Field(min_length=1)
    normalized_text: str = Field(min_length=1)
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    chunk_strategy: str = Field(default="section_paragraph")


class EvidencePassage(DomainModel):
    chunk_id: str
    document_id: str
    paper_id: str | None = None
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    section_name: str | None = None
    exact_text: str
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class RetrievalResult(DomainModel):
    rank: int = Field(ge=1)
    strategy: RetrievalStrategy
    score: float
    lexical_score: float | None = None
    semantic_score: float | None = None
    paper_id: str | None = None
    title: str | None = None
    chunk_id: str | None = None
    document_id: str | None = None
    snippet: str = ""
    evidence: EvidencePassage | None = None
    is_mock_semantic: bool = False


class ResearchCollection(DomainModel):
    collection_id: str = Field(default_factory=new_id, min_length=1)
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    objective: str = Field(default="", max_length=2000)
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("created_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class KnowledgeGraphNode(DomainModel):
    node_id: str = Field(min_length=1, max_length=255)
    node_type: GraphNodeType
    label: str = Field(min_length=1, max_length=500)
    properties: dict[str, Any] = Field(default_factory=dict)


class KnowledgeGraphEdge(DomainModel):
    source_id: str = Field(min_length=1, max_length=255)
    target_id: str = Field(min_length=1, max_length=255)
    edge_type: GraphEdgeType
    provenance_kind: EdgeProvenanceKind
    source_provider: str = Field(default="internal")
    properties: dict[str, Any] = Field(default_factory=dict)
