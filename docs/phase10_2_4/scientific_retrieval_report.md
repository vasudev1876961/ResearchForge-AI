# Scientific BM25 Evidence Retrieval Report — Phase 10.2.4

Pure-Python Okapi BM25 retriever (`src/researchforge/training/retrieval_bm25.py`, `k1=1.5`, `b=0.75`, deterministic tie-breaking by `doc_id`, zero new dependencies) evaluated against annotated SciFact `cited_doc_ids`.

| Split | Annotated Queries | Recall@1 | Recall@3 | Recall@5 | Recall@10 | MRR | nDCG@10 | Failure Rate | Mean Latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Official `train`** | `505` | `0.720462` | `0.839769` | `0.885974` | **`0.923267`** | **`0.808967`** | **`0.834179`** | `0.069307` | `14.718 ms` |
| **Official `dev`** | `188` | `0.701684` | `0.834220` | `0.862145` | **`0.924202`** | **`0.793366`** | **`0.821386`** | `0.063830` | `15.755 ms` |
