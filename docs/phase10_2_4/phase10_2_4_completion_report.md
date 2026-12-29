# Phase 10.2.4 Completion Report

## 1. Local Git Checkpoint & All Four Registered Artifacts (`SQLite v10.0.0`)
- **Local Git checkpoint:** `14f1d5f` (`45` files, **no push**).
- **Registered models: `4`, Promoted: `0`** (active runtime path remains `deterministic_fallback`).
  1. `p1022-predictor-macro-f1-et-100` (`v2.0.0`, `EVALUATED`, `2,184,323` B, `e959d8abf9c7...`)
  2. `p1022-predictor-train-seconds-gb-100` (`v2.0.0`, `EVALUATED`, `198,701` B, `09a023efc790...`, superseded by `rf_100`)
  3. **`p1024-predictor-train-seconds-rf-100`** (`v2.1.0`, `EVALUATED`, `414,531` B, `62a5acdc4188...`, **`warnings: []`**, `reload_verified: true`)
  4. `p1022-verifier-tfidf-logreg-c1` (`v1.1.0`, **`REJECTED`**, `1,304,308` B, `67331ff1e1b3...`, shortcut blocked)

## 2. Scientific Verifier Dataset v2 & BM25 Retrieval
- Pure-Python `BM25Retriever` (`src/researchforge/training/retrieval_bm25.py`) achieved **train `Recall@10=0.9233`, `MRR=0.8090`, `nDCG@10=0.8342`** (`505` queries, `14.72 ms/query`) and **dev `Recall@10=0.9242`, `MRR=0.7934`, `nDCG@10=0.8214`** (`188` queries, `15.76 ms/query`).
- Dataset v2 (`scifact-v2-bm25-full-abstract`): **`868` train** (`564` `SOURCE_ANNOTATED_GOLD` + `304` `WEAK_NEGATIVE_UNREVIEWED`), **`321` dev**, **`0` empty evidence** (down from `303`), balanced full-abstract lengths (`1,542.2` / `1,819.0` / `1,467.5` chars).
- Exported `200`-row `annotation_review_queue.csv`.

## 3. Hardware & Neural Observability
- Host: `i5-1240P` (`12C/16T`), `15.73 GB` RAM (**`1.66 GB` free**), `Intel Iris Xe` (no CUDA), `114.16 GB` free disk → external GPU required for `SciBERT` / `DeBERTa-v3-small`.
- Added `src/researchforge/training/observability.py` (`EpochMetricRecord`, `TrainingHistoryLogger`) and `tests/unit/test_phase10_2_4.py`.
