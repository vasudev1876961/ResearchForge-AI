# Scientific Knowledge Graph (WP2.21–WP2.22)

Implemented in `src/researchforge/literature/graph.py` using **`networkx` (`3.7`, BSD-3)**.
- **Node types:** `paper`, `author`, `venue`, `topic`, `method`, `dataset`, `concept`.
- **Edge types:** `AUTHORED_BY`, `PUBLISHED_IN`, `CITES`, `REFERENCES`, `VERSION_OF`, `ASSOCIATED_WITH_TOPIC`, `USES_METHOD`, `EVALUATED_ON`.
- **Provenance:** Every edge records `provenance_kind` (`AUTHORITATIVE_METADATA`, `DETERMINISTIC_INFERENCE`, `UNVERIFIED_EXTRACTION`) and `source_provider`.
- **Anti-fabrication:** `REFERENCES` edges are created **only** when the referenced identifier exists in ingested metadata. LLM-based method/dataset extraction is deferred to Phase 3.
- **Operations & Exports:** `paper_neighbors()`, `stats()`, SQLite persistence (`kg_nodes`, `kg_edges`), JSON export, and GraphML export.
