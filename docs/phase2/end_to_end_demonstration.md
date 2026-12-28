# End-to-End Demonstration (WP2.29)

Executed in an isolated temporary directory (`%TEMP%\rf_phase2_demo`, deleted after run) against **live** `arXiv` and `OpenAlex` APIs with **zero errors**:

```text
init: schema_version="2.0.0", fts5_available=true
collection create: "Optimizer Study" (54a28d7f-6345-4466-8263-2ad3ddb0298e)
literature search "AdamW SOAP Muon optimizer" -p arxiv -p openalex -n 3
  -> returned=6 dedup_events=0 errors=0
literature retrieve "SOAP" --collection-id ...
  -> lexical_hits=3
graph build:
  -> node_count=93 (author=28, paper=6, topic=58, venue=1)
  -> edge_count=102 (ASSOCIATED_WITH_TOPIC=70, AUTHORED_BY=28, PUBLISHED_IN=3, REFERENCES=1)
  -> connected_components=2
graph export: kg.json written
citation export --format text: 6 real citations exported
status (new process): papers=6, schema_version="2.0.0", initialized=true
```

**Observed Quality Insight (Real Retrieval Behavior):** OpenAlex returned highly relevant ML optimization papers (*SOAP, Muon, and Beyond*, *Muown: Row-Norm Control for Muon Optimization*, *Optimizer Memory Schedules*), whereas arXiv's unquoted `all:` query returned particle-physics *muon* papers (`2005`–`2020`). Adding domain/category filtering (`cat:cs.LG`) and quoted/AND queries is a clear, evidence-backed improvement for a future iteration.

*Note:* Live semantic/hybrid retrieval with neural embeddings was **not** run because no pretrained embedding model is approved/installed. PDF ingestion and blank-PDF detection are verified via offline automated tests (`test_phase2_extra_coverage.py`).
