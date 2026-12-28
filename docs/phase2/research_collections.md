# Research Collections (WP2.23)

Implemented in `LiteratureStore` (`research_collections`, `collection_papers`).
- Supports create (unique name), list, get, add paper (deduplicated via composite PK), remove paper, collection-scoped lexical search, and collection-scoped citation export.
- Removing a paper from a collection deletes only the membership row in `collection_papers`; shared paper records and CAS document artifacts are preserved.
