# Database Migration Report (WP2.17)

- **Schema Upgrade:** Non-destructive additive migration from **`1.0.0` (Phase 1)** → **`2.0.0` (Phase 2)** in `LiteratureStore.initialize()`.
- **New Tables:** `papers`, `paper_identifiers`, `documents`, `document_sections`, `document_chunks`, `citation_resolutions`, `research_collections`, `collection_papers`, `kg_nodes`, `kg_edges`, plus FTS5 virtual tables `papers_fts` and `chunks_fts`.
- **Verification:** `tests/integration/test_literature_storage.py` creates a genuine Phase 1 DB with a persisted project, runs the v2.0.0 migration, verifies the Phase 1 project survived intact, tests FK constraints, duplicates, collections, FTS5 search, and KG persistence.
