# Verification Failure Root-Cause Report (Phase 9.2 Gate 2)

**Date:** 2026-12-29
**Affected Study:** Phase 9.1 Manual 204-Run Observation Study (`matrix_sha256: 9d81592144ccb0e8111c275fe4eccf75bf77890f2a22474aadca563989f9635a`)

## 1. Summary of Failures
- Total runs executed: **`204`** (`204` unique `config_sha256`, `0` duplicates).
- Originally completed: **`158`** (`60/60` Logistic Regression, `48/48` Random Forest, `48/48` SVM, `2/36` Decision Tree, `0/12` Dummy Classifier).
- Originally failed verification: **`46`** (`34` Decision Tree, `12` Dummy Classifier).
- **Single failure metric across 46/46 runs:** **`log_loss` ONLY**. Zero discrepancies on accuracy, balanced accuracy, macro precision/recall/F1, weighted F1, or ROC-AUC.

## 2. Exact Mathematical Root Cause
- Inside the sandbox container (`scikit-learn==1.6.1`), `sklearn.metrics.log_loss` clips probabilities using `np.finfo(float).eps = 2.220446049250313e-16` (`-ln(eps) = 36.043653389`).
- The host-side pure-Python verifier (`src/researchforge/experiments/metrics.py::compute_log_loss`) used hardcoded `eps = 1e-15` (`-ln(eps) = 34.538776395`).
- Difference per hard-wrong `p = 0.0` prediction: **`1.504877`**.
- Verified exact matches:
  - `breast_cancer` / `dummy` (`42/114` wrong): `42/114 × 1.504877 = 0.554428` vs observed discrepancy **`0.554429`**.
  - `digits` / `dummy` (`323/360` wrong): `323/360 × 1.504877 = 1.350209` vs observed discrepancy **`1.350209`**.
  - `breast_cancer` / `decision_tree` (`8/114` wrong): `8/114 × 1.504877 = 0.105605` vs observed discrepancy **`0.105605`**.
- The 2 Iris Decision Tree runs that initially passed had 0 hard-wrong predictions on their splits.

## 3. Corrective Action & Artifact-Only Recovery
- Fixed `compute_log_loss` default `eps` to `sys.float_info.epsilon` (matching `scikit-learn >= 1.5`).
- Added regression test in `tests/unit/test_phase5_gate_cd.py`.
- Re-verified all 204 existing artifacts via `scripts/recover_p92_verifications.py` with **zero retraining**:
  - **Recovered:** **`46 / 46`** (`34` Decision Tree + `12` Dummy Classifier)
  - **Still failed:** **`0`**
  - **Reruns needed:** **`0`**
- Original failure statuses remain preserved verbatim in SQLite `experiment_runs_v5` and exported side-by-side in `%LOCALAPPDATA%\ResearchForgeAI\phase9_2\original_vs_recovered_verification.csv`.
