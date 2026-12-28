# Deduplication Strategy (WP2.11)

Implemented in `src/researchforge/literature/deduplication.py`. Deterministic-first ordering:
1. Exact normalized DOI (distinguishing `VERSION_OF` when versions differ).
2. Canonical arXiv ID (distinguishing `VERSION_OF` and `PREPRINT_OF_PUBLISHED`).
3. Exact OpenAlex ID.
4. Cautious secondary signals (`title_sim`, author last-name Jaccard overlap, same publication year). **Never merges papers solely on title similarity** — title-only matches become `UNCERTAIN_MATCH` and are preserved.
All merge decisions and evidence strings are returned as `DeduplicationDecision` objects.
