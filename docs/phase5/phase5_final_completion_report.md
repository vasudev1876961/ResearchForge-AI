# ResearchForge AI — Phase 5 Final Completion Report

**Date:** 2026-12-28
**Status:** Complete (awaiting separate authorization for Phase 6)
**Schema Version:** `5.0.0` (additive SQLite migration preserving all Phase 1–4.1 tables)

## 1. Executive Summary

Phase 5 completed the mandatory application-driven experiment execution subsystem, sequential scheduler, hash-bound group approvals with replay protection, independent pure-Python metric verification (including tied-score binary ROC-AUC, multiclass OVR macro ROC-AUC, and log loss), live sandbox security validation, one smoke test, the complete 27-run sequential tabular benchmark, one separately tracked reproducibility rerun, all nine benchmark report exports, and 27 observed predictor training records.

All 27 benchmark executions ran inside the hardened WSL2 Docker sandbox (`researchforge-sandbox:phase4.1`, `sha256:839eca84b3be8ddef21d799967a87541d2cb63da8666ca38a6a75eea2fa114a1`) with zero host-side execution of scientific code, zero failed runs, and 100% independent metric verification.

## 2. Independent Readiness Classifications

| Subsystem | Classification | Notes |
|---|---|---|
| Core Platform & Storage (Phases 1–5) | **OPERATIONAL** | SQLite v5.0.0, SHA-256 artifacts, CLI, approvals, replay protection |
| Hardened WSL2 Docker Execution (Gate B) | **OPERATIONAL** | All 15 live isolation/cgroup/OOM/tmpfs/timeout/symlink controls verified |
| Scientific Experiment Management & 27-Run Benchmark | **OPERATIONAL** | 27/27 completed, 27/27 independently verified, byte-for-byte repro match |
| LLM-Driven Planning & Reasoning | **MOCK/OFFLINE** | Live LLM inference remains subject to separate approval |
| Custom ML Intelligence Models (Router/Verifier/Predictor) | **DATA COLLECTION ONLY** | 27 observed `ExperimentPredictorRecord` records emitted; no model trained |

## 3. Environment & Immutable Sandbox Image

- **Host:** Windows 11 Home, Intel Core i5-1240P (12 cores / 16 threads), `15.73 GB` RAM (`0.78 GB` free at Gate A inspection), Intel Iris Xe integrated GPU (no CUDA), `116.34 GB` free on `C:`.
- **WSL2 Runtime:** Ubuntu `24.04.1 LTS`, Docker Engine CE `29.10.2`, `containerd v2.4.3`, `runc 1.5.3`, cgroups v2 (`systemd`).
- **Sandbox Image:** `researchforge-sandbox:phase4.1` (`sha256:839eca84b3be8ddef21d799967a87541d2cb63da8666ca38a6a75eea2fa114a1`, `652,481,375` B, `USER 65534:65534`, single-thread BLAS).
- **Verified Installed Packages (`pip freeze`):** `joblib==1.4.2`, `numpy==2.2.3`, `pandas==2.2.3`, `python-dateutil==4.0.0`, `pytz==2026.6`, `scikit-learn==1.6.1`, `scipy==1.15.2`, `threadpoolctl==3.8.0`, `tzdata==2026.6`.

## 4. Gate B — Live Sandbox Security Validation

Executed via `scripts/gate_b_security_validation.py` and persisted to `%LOCALAPPDATA%\ResearchForgeAI\execution_readiness.json`:

- `non_root`: `true` (`uid=65534`, `gid=65534`)
- `readonly_rootfs`: `true`
- `input_mount_readonly`: `true`
- `output_mount_writable`: `true`
- `network_disabled`: `true`
- `caps_dropped`: `true` (`CapEff=0000000000000000`)
- `no_new_privileges`: `true` (`NoNewPrivs=1`)
- `seccomp_enabled`: `true` (`Seccomp=2`)
- `no_docker_socket`: `true`
- `tmpfs_noexec`: `true`
- `tmpfs_size_enforced`: `true` (`64m` cap enforced)
- `resource_limits`: `true` (`cpu.max=100000 100000`, `memory.max=536870912`, `memory.swap.max=0`, `pids.max=64`, live OOM kill exit `137`)
- `timeout_cleanup`: `true` (0 remaining containers)
- `log_truncation`: `true` (`5 MB` cap helper verified)
- `linux_symlink_detection`: `true`

## 5. Implemented Phase 5 Modules

- `src/researchforge/experiments/approvals.py` — `ExperimentGroupApproval`, `create_group_approval`, `verify_group_approval_for_run` (hash-bound scope, expiry, replay protection, budget cap).
- `src/researchforge/experiments/runner.py` — `ExperimentRunner` reusing `WslDockerRunner` and `ExecutionReadinessRecord`.
- `src/researchforge/experiments/scheduler.py` — `SequentialScheduler` (`max_concurrency=1`, restart recovery, duplicate prevention, partial-completion statuses).
- `src/researchforge/experiments/template.py` — `TRUSTED_EXPERIMENT_TEMPLATE` v`1.1.0` exporting `split_manifest.json` and class probabilities in `predictions.csv`.
- `src/researchforge/experiments/metrics.py` — Pure-Python verification: accuracy, balanced accuracy, macro precision/recall/F1, weighted F1, confusion matrix, tied-score binary ROC-AUC, multiclass OVR macro ROC-AUC, log loss, and strict probability validation.
- `src/researchforge/experiments/storage.py` — Additive approval and replay-protection tables (`experiment_group_approvals`, `experiment_approval_consumptions`), run updates, and transition queries.
- `src/researchforge/experiments/aggregation.py` — Multi-seed aggregation returning `sample_std=None` when `n < 2`.
- `src/researchforge/cli/main.py` — Cleaned duplicate Phase 5 blocks and added `benchmark {approve,run,status,report}` and `experiment {inspect,metrics}`.

## 6. Executed Benchmark Summary (Gates F, G, H, I, K)

### 6.1 Separate Smoke Test (Gate F)
- Group: `ebf98a94-3684-40d1-9d45-52fea2e1942e` (`breast_cancer`, `logistic_regression`, seed `42`)
- Status: `COMPLETED`, `metrics_verified=true`, `accuracy=0.982456`, `roc_auc=0.99537`, `log_loss=0.077746`, `wall_seconds=17.953`.

### 6.2 27-Run Sequential Benchmark (Gate G)
- Group: `b626bb45-9118-4593-bb02-9ad28cfe192d`
- Result: **27/27 `COMPLETED`**, `0` failed, `0` skipped, **27/27 independently verified**
- Identical splits across all 3 models per `(dataset, seed)`: **`true`** (`overlap_count=0`)
- Total wall time: `145.735s` (mean `5.3976s`, max `6.296s`), total train time: `4.6638s`, total artifact size: `572,897` B (max `53,987` B).

### 6.3 Mean ± Sample Std Across 3 Seeds (Observed Results)

| Dataset | Model | Accuracy | Macro F1 | ROC-AUC | Log Loss |
|---|---|---|---|---|---|
| `breast_cancer` | `logistic_regression` | `0.976608 ± 0.005065` | `0.974772 ± 0.005524` | `0.994048 ± 0.001323` | `0.083185 ± 0.004889` |
| `breast_cancer` | `random_forest` | `0.959064 ± 0.005065` | `0.956158 ± 0.005340` | `0.993607 ± 0.003804` | `0.106087 ± 0.025116` |
| `breast_cancer` | `svm` | `0.979532 ± 0.013399` | `0.978113 ± 0.014180` | `0.996583 ± 0.002392` | `0.072124 ± 0.024803` |
| `digits` | `logistic_regression` | `0.976852 ± 0.005782` | `0.976740 ± 0.005922` | `0.999307 ± 0.000347` | `0.088073 ± 0.013665` |
| `digits` | `random_forest` | `0.976852 ± 0.016743` | `0.976686 ± 0.016909` | `0.999512 ± 0.000416` | `0.303832 ± 0.020430` |
| `digits` | `svm` | `0.985185 ± 0.009755` | `0.985075 ± 0.009807` | `0.999694 ± 0.000217` | `0.095906 ± 0.019340` |
| `wine` | `logistic_regression` | `0.981481 ± 0.016038` | `0.981761 ± 0.015884` | `1.000000 ± 0.000000` | `0.073091 ± 0.012046` |
| `wine` | `random_forest` | `0.972222 ± 0.027778` | `0.973158 ± 0.027442` | `0.998918 ± 0.001083` | `0.137294 ± 0.041371` |
| `wine` | `svm` | `0.981481 ± 0.016038` | `0.980641 ± 0.016765` | `1.000000 ± 0.000000` | `0.075151 ± 0.016209` |

### 6.4 Reproducibility Rerun (Gate I)
- Original run: `8cf1c9ad-b4b1-4a0c-82b6-97f534e0d626`
- Repro run: `5c76862c-e93e-4147-8a69-b9129f537cf8`
- Matches: `config_sha256_match=true`, `split_sha256_match=true`, `predictions_sha256_match=true`, `accuracy_match=true`, `macro_f1_match=true`, `roc_auc_match=true`, `log_loss_match=true`.

### 6.5 Generated Report Artifacts (Gate H & K)
Saved outside OneDrive under `%LOCALAPPDATA%\ResearchForgeAI\experiments\reports\`:
- `benchmark_run_results.{csv,json}`
- `benchmark_aggregate_results.{csv,json}`
- `benchmark_paired_comparisons.csv`
- `benchmark_resource_summary.json`
- `benchmark_failure_summary.json`
- `benchmark_verification_summary.json`
- `benchmark_manifest.json`
- `predictor_training_records.json` (27 observed non-mock records; no model trained)

## 7. Known Limitations & Phase 6 Boundary

- `tests/security/test_security.py::test_symlink_escape_rejected` remains skipped on Windows due to unprivileged symlink creation (Linux symlink detection was verified inside WSL2).
- No live LLM calls, autonomous debugging, HPO, custom model training, or web dashboard were executed under Phase 5 authorization.
- Copyright owner placeholder in `LICENSE` remains unresolved pending user confirmation.
