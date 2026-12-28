# Literature Architecture (WP2.3–WP2.24)

```mermaid
flowchart LR
    CLI["researchforge CLI\n(literature / citation / collection / graph)"] --> Prov["Providers\narXiv | OpenAlex | Crossref"]
    Prov --> HTTP["SafeHttpClient\nSSRF Guard + Retry + Rate Limit"]
    Prov --> Norm["Normalization\nDOI / arXiv / OpenAlex / Dates"]
    Norm --> Dedup["Deduplication\nExact / Version / Preprint / Uncertain"]
    Dedup --> Store["LiteratureStore (SQLite v2.0.0)\n+ FTS5 BM25 Index"]
    Acq["PDF Acquisition\n(Approved OA or Local)"] --> CAS["SHA-256 CAS"]
    Acq --> Parse["pypdf Parser & Section Extractor"]
    Parse --> Chunk["Source-Linked Chunker"]
    Chunk --> Store
    Store --> Lex["Lexical (FTS5 BM25)"]
    Store --> Sem["Semantic Interface\n(Test Mock Only)"]
    Lex --> Hybrid["Hybrid RRF / Weighted"]
    Sem --> Hybrid
    Store --> KG["NetworkX Knowledge Graph\n(Provenance-Tagged Edges)"]
```

All new code lives under `src/researchforge/literature/` adhering to downward layer boundaries verified by `tests/unit/test_import_boundaries.py`.
