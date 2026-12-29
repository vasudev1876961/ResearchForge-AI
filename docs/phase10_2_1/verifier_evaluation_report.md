# Scientific Verifier Evaluation Report — Phase 10.2.1

## Status: `CROSS-VALIDATION COMPLETED` | `LEAKAGE RISK FOUND` | `DO NOT PROMOTE`

Metrics below are verified from `%LOCALAPPDATA%\ResearchForgeAI\phase10\verifier\output\verifier_cv_eval.json` (`sha256: a42cb359437f...`).

### 1. Reconciled Candidate Comparison (Exploratory 5-Fold `GroupKFold(doc_id)`)

| Candidate | Records | Unique Docs | Mean Accuracy | Mean Macro F1 | Status |
|---|---:|---:|---:|---:|---|
| `dummy_majority` | 1,189 | 853 | 0.427242 | 0.199530 | Baseline |
| **`tfidf_logreg_c1`** | 1,189 | 853 | 0.758611 | **0.715341** | Exploratory best (DO NOT PROMOTE) |
| `tfidf_logreg_c10` | 1,189 | 853 | 0.768695 | 0.702529 | Exploratory |
| `tfidf_linsvm_c1` | 1,189 | 853 | 0.779637 | 0.671528 | Exploratory |
| `tfidf_sgd_log` | 1,189 | 853 | **0.782154** | 0.633851 | Exploratory (`max_iter=30` convergence warnings) |

### 2. Data Integrity Audit Findings (Gate 6 — Critical)
| Check | Measured Value | Assessment |
|---|---:|---|
| Dataset / License | `SciFact v1.0` (`CC-BY-4.0`) | Verified |
| Official `train` records in `scifact.jsonl` | **868** | Mixed with `dev` |
| Official `dev` records in `scifact.jsonl` | **321** | **Mixed into CV** |
| Official `test` records in `scifact.jsonl` | 0 | Unlabeled in official release |
| Unique `claim_id`s | 1,109 (`809` train + `300` dev) | 0 cross-split claim overlap |
| **Claims spanning multiple `doc_id`s** | **47** | **Can split across `doc_id`-grouped folds** |
| Official `train`/`dev` shared `doc_id`s | 181 | Known property of SciFact |
| Duplicate full-text pairs | 4 groups (`2` cross `train`/`dev`) | Deduplication required |
| Frozen 60-case benchmark excluded | **Yes** | Untouched |

**Verdict:** Do **not** promote `tfidf_logreg_c1` from this run. Future CV must restrict training to official `train` (868 records) grouped by `claim_id` (or connected claim–doc components), holding out official `dev` (321 records) and the frozen 60-case ResearchForge benchmark.

### 3. Missing Artifacts & Diagnostics
- Per-class precision/recall/F1, confusion matrix, false-support rate, false-contradiction rate, selective risk, Brier score, and ECE **cannot** be computed from the persisted summary JSON because out-of-fold predictions and probabilities were not saved.
- Shortcut-learning baselines (`claim_only`, `evidence_only`, `joint_claim_evidence`) and `v0_deterministic_lexical` / `tfidf_logreg_c0.1` have not yet been executed.
