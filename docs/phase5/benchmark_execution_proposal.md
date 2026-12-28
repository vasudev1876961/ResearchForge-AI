# Phase 5 — MVP Benchmark Execution Proposal (WP5.51 — Awaiting Explicit Approval)

**Status:** **PREPARED ONLY — NOT YET EXECUTED**

## 1. Proposed 27-Run Matrix (`3 x 3 x 3`)
- **Datasets (built-in `scikit-learn 1.6.1`, zero external downloads):** `breast_cancer` (`569x30`, binary), `wine` (`178x13`, 3-class), `digits` (`1797x64`, 10-class).
- **Algorithms (registered factories only):** `logistic_regression`, `random_forest`, `svm`.
- **Random Seeds (identical stratified 80/20 split per `(dataset, seed)`):** `42`, `123`, `2026`.
- **Total Runs:** **`27`** sequential runs (max concurrency = **`1`**).
- **Sandbox Image:** `researchforge-sandbox:phase4.1` (`sha256:839eca84b3be8ddef21d799967a87541d2cb63da8666ca38a6a75eea2fa114a1`).
- **Per-Run Limits:** `1.0` CPU, `512 MB` RAM (swap disabled), `64` PIDs, `60s` wall timeout, `64 MB` `noexec` tmpfs, `--network=none`, `--read-only`, `USER 65534:65534`, single-thread BLAS.
- **Worst-Case Budget:** `27 * 60s = 1,620s` (27 min max; expected ~1–3 min total on CPU).
- **Estimated Artifacts:** `< 5 MB` total under `%LOCALAPPDATA%\ResearchForgeAI\`.

**Reply explicitly to approve executing (a) the 1-run smoke test (`breast_cancer` + `logistic_regression` + seed `42`) and/or (b) the full 27-run sequential benchmark.**
