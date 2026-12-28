# Citation Verification (WP2.12)

Implemented in `src/researchforge/literature/citations.py`.
- Resolution order: DOI lookup → arXiv ID lookup → title similarity fallback.
- Statuses: `RESOLVED`, `PARTIALLY_RESOLVED`, `AMBIGUOUS`, `NOT_FOUND`, `METADATA_CONFLICT`, `PROVIDER_UNAVAILABLE`, `UNVERIFIED`.
- Bibliographic consistency checks flag title similarity `< 0.75` and publication year mismatches `> 1` year.
- Exports: BibTeX (`bibtex`), structured JSON (`json`), and human-readable text (`text`). Missing fields are never fabricated.
- **Integrity note:** Resolving a DOI establishes bibliographic identity only, **not** scientific claim truth.
