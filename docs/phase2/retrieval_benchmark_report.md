# Retrieval Benchmark Report (WP2.27)

## Actual Measured Live Provider Latency (Single Bounded Probe, `limit=2`)
Query: `"SOAP AdamW Muon optimizer"`

| Provider | Status | Returned | Total Available | Latency (ms) |
|---|---|---|---|---|
| `arxiv` | OK | 2 | 371,052 | 172.0 |
| `openalex` | OK | 2 | 304 | 1,532.0 |
| `crossref` | OK | 2 | 39,874 | 4,516.0 |

## Retrieval Quality Metrics (Precision@K, Recall@K, MRR, nDCG)
**NOT MEASURED in Phase 2.** No manually verified human relevance-judgment corpus exists yet, and per Phase 2 constraints **no synthetic or fabricated relevance labels** were created to compute misleading quality scores. Formal IR quality benchmarking is scheduled once human-annotated query-passage relevance sets are built in Phase 9/14.
