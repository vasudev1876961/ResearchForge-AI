# Phase 2 Implementation Plan (WP2.1)

## 1. Architecture Placement
Add a single cohesive subpackage `src/researchforge/literature/` respecting existing downward import boundaries (`literature` may import `core`, `security`, `storage`; `cli` composes `literature`).

## 2. Modules
- `contracts.py` — Typed Pydantic v2 literature, citation, document, chunk, retrieval, collection, KG, and future training-foundation contracts.
- `http.py` — `SafeHttpClient` with SSRF/URL validation, timeouts, retries, exponential backoff + jitter, `Retry-After`, rate limiting, size caps, redaction, error categorization.
- `normalization.py` — Canonical DOI, arXiv (with version), OpenAlex, title, author, date, venue, URL, abstract, publication-type normalizers.
- `deduplication.py` — Deterministic-first multi-signal deduplicator with version & preprint/published classification and merge evidence logs.
- `providers/` — `base.py` (`LiteratureProvider` protocol), `arxiv.py`, `openalex.py`, `crossref.py` (+ Semantic Scholar evaluation documented as deferred).
- `citations.py` — Citation resolver, cross-provider consistency check, BibTeX/JSON/human-readable exporters.
- `acquisition.py` — Controlled open-access PDF downloader & local PDF ingest with SSRF/content-type/size/SHA-256 checks into existing `ContentAddressedStore`.
- `parsing.py` — `pypdf` page-level extraction, scanned/image-only detection, error capture, parser versioning, plus deterministic section extraction.
- `chunking.py` — Paragraph/section/page-aware chunker preserving exact source text, offsets, hashes, and page/section provenance.
- `storage.py` — Versioned SQLite migration (`1.0.0` → `2.0.0`, non-destructive!) + literature/citation/document/chunk/collection/graph/FTS5 repositories.
- `retrieval.py` — SQLite FTS5 + BM25 lexical retrieval engine with safe query sanitization and filters.
- `semantic.py` — Pluggable `EmbeddingProvider` interface + deterministic test provider (real pretrained embedding model integration explicitly deferred pending RAM/approval).
- `hybrid.py` — Reciprocal Rank Fusion (RRF) & weighted score fusion preserving per-strategy scores and honest mode labeling (`lexical` vs. `semantic_test` vs. `hybrid`).
- `graph.py` — NetworkX scientific knowledge graph with provenance-tagged edges, traversal, stats, JSON/GraphML export, and SQLite persistence.
- `collections.py` — Research collection service preventing silent deletion of shared artifacts.
- `training_contracts.py` — Future query-passage/citation/claim training record DTOs (no training, no fabricated labels).

## 3. CLI Additions
Add `literature`, `citation`, `collection`, and `graph` Typer subcommands while preserving every Phase 1 command.

## 4. Verification Strategy
- Offline fixture-based unit/provider/migration/security/retrieval/graph/CLI tests (`uv run pytest`, ≥85% coverage).
- Bounded live availability probe for arXiv/OpenAlex/Crossref (reported honestly alongside offline E2E demo).
- `ruff check .`, `ruff format --check .`, `mypy src`, import-boundary tests.
