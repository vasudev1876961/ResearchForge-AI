"""Scientific literature intelligence, citation verification, retrieval & KG."""

from researchforge.literature.acquisition import download_open_access_pdf, ingest_local_pdf
from researchforge.literature.chunking import ChunkingConfig, chunk_sections, chunk_to_evidence
from researchforge.literature.citations import (
    export_citations,
    format_bibtex,
    format_human_citation,
    resolve_citation,
)
from researchforge.literature.deduplication import (
    DeduplicationThresholds,
    compare_papers,
    deduplicate_papers,
)
from researchforge.literature.graph import ScientificKnowledgeGraph
from researchforge.literature.http import LiteratureHttpError, SafeHttpClient, validate_external_url
from researchforge.literature.hybrid import fuse_rrf, fuse_weighted
from researchforge.literature.parsing import extract_sections, parse_pdf_file
from researchforge.literature.semantic import (
    DeterministicTestEmbeddingProvider,
    EmbeddingProvider,
    rank_semantic,
)
from researchforge.literature.storage import (
    LITERATURE_SCHEMA_VERSION,
    LiteratureStore,
    sanitize_fts_query,
)

__all__ = [
    "LITERATURE_SCHEMA_VERSION",
    "ChunkingConfig",
    "DeduplicationThresholds",
    "DeterministicTestEmbeddingProvider",
    "EmbeddingProvider",
    "LiteratureHttpError",
    "LiteratureStore",
    "SafeHttpClient",
    "ScientificKnowledgeGraph",
    "chunk_sections",
    "chunk_to_evidence",
    "compare_papers",
    "deduplicate_papers",
    "download_open_access_pdf",
    "export_citations",
    "extract_sections",
    "format_bibtex",
    "format_human_citation",
    "fuse_rrf",
    "fuse_weighted",
    "ingest_local_pdf",
    "parse_pdf_file",
    "rank_semantic",
    "resolve_citation",
    "sanitize_fts_query",
    "validate_external_url",
]
