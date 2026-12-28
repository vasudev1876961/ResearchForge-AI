# Lexical Retrieval (WP2.18)

Implemented in `LiteratureStore` (`src/researchforge/literature/storage.py`).
- **Engine:** Verified **SQLite `3.45.3` with `FTS5` + BM25** ranking (zero external DB daemon required).
- **Fallback:** Parameterized `LIKE` fallback (`_fallback_like_papers`) if FTS5 is unavailable.
- **Safety:** `sanitize_fts_query()` strips syntax/injection metacharacters and quotes tokens (`"tok"`); all filter parameters (`year_from`, `year_to`, `collection_id`, `limit`) are bound via SQLAlchemy named parameters.
- **Targets:** Both indexed `papers` (title/abstract/authors/topics) and `chunks` (returning `EvidencePassage` objects).
