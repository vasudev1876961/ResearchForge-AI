# Phase 9 Consolidated Acquisition & Resource Approval Proposals

None of the items below have been executed. Each requires separate explicit authorization.

1. **Local Git Checkpoint (Phases 8–9):** Commit new `memory/` and `training_data/` modules, tests, and docs locally (no push to GitHub).
2. **Public Dataset Downloads (CC-BY-4.0 / MIT):**
   - `SciFact` (~35 MB, 1,409 claims, `CC-BY-4.0`) — for **Verifier**
   - `SciDocs` (~136 MB, 25,657 docs, `CC-BY-4.0`) — for **Embedding**
   - `QASPER` (~40 MB, 5,049 QA pairs, `CC-BY-4.0`) — for **Scientific LLM**
   - `OpenML-CC18` metadata (~20 MB, 72 tasks, `CC-BY-4.0`) — for **Experiment Predictor**
   - `BugsInPy` metadata (~25 MB, 493 Python bugs, `MIT`, read-only metadata — never execute downloaded patches) — for **Debugger**
3. **Expanded Local Observation Study:** Phase 7 **Design B** (2 datasets × 2 models × 2 strategies × 10 trials × 3 independent seeds = `259` max container runs, ~`28 min` estimated wall time).
4. **Embedding Model Acquisition:** `BAAI/bge-small-en-v1.5` (~130 MB, MIT) or `all-MiniLM-L6-v2` (~90 MB, Apache-2.0) for CPU-side semantic retrieval.
5. **Phase 10 Model Training:** Only after sufficient eligible, licensed, and non-contaminated training data is approved.
