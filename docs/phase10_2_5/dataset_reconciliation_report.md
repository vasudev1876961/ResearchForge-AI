# Dataset Reconciliation Report — Phase 10.2.5

| Dataset Version | Train Records | Unique Claims | Duplicate Claim–Doc Pairs | `INSUFFICIENT_EVIDENCE` | Why Counts Differ |
|---|---:|---:|---:|---:|---|
| Official `claims_train.jsonl` | `868` | `809` | `0` | `304` | Authoritative source |
| Phase 10.2.2 deduplicated | `865` | `809` | `0` | `303` | `deduplicate_train_texts()` removed `3` exact duplicate texts (`2` `SUPPORTED`, `1` `INSUFFICIENT_EVIDENCE`) |
| Phase 10.2.4 Dataset v2 | `868` | `809` | `0` | `304` | Rebuilt from raw `claims_train.jsonl` with BM25 top-1 abstracts (no silent text dedup) |

**Why only 200 of 304 weak negatives appeared in `annotation_review_queue.csv`:** The initial Phase 10.2.4 CSV preview sliced `(train_q + dev_q)[:200]`. **The Phase 10.2.5 Annotation Workbench loads the COMPLETE `304`-record train queue directly from `verifier_dataset_v2_train.jsonl`**, with an optional stratified pilot subset toggle.
