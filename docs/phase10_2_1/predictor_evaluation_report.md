# Experiment Predictor Evaluation Report — Phase 10.2.1

## Status: `CROSS-VALIDATION COMPLETED` | `FINAL FITTING REQUIRED` | `INDEPENDENT EVALUATION PENDING`

All metrics below are taken directly from persisted Docker sandbox outputs:
- `%LOCALAPPDATA%\ResearchForgeAI\phase10\predictor\output\predictor_macro_f1_eval.json` (`sha256: 25c336188ce7...`)
- `%LOCALAPPDATA%\ResearchForgeAI\phase10\predictor\output\predictor_train_seconds_eval.json` (`sha256: f4a7ad78b1db...`)

### 1. Reconciled Candidate Comparison (4-Fold Leave-One-Dataset-Out)

| Target | Candidate | Records | Mean Fold MAE | Mean Fold RMSE | Mean Fold R² | Status |
|---|---|---:|---:|---:|---:|---|
| `macro_f1` | `ridge_1.0` | 204 | 0.159996 | 0.171543 | -0.097158 | Exploratory |
| `macro_f1` | `rf_100` | 204 | 0.052091 | 0.082880 | **0.812532** | Exploratory |
| `macro_f1` | `gb_100` | 204 | 0.052795 | 0.084197 | 0.805902 | Exploratory |
| `macro_f1` | **`et_100`** | 204 | **0.051576** | 0.084475 | 0.796417 | Selected (lowest MAE) |
| `train_seconds` | `ridge_1.0` | 241 | 0.055748 | 0.075688 | 0.326550 | Exploratory |
| `train_seconds` | `rf_100` | 241 | 0.038181 | 0.064695 | 0.550877 | Exploratory |
| `train_seconds` | **`gb_100`** | 241 | **0.037810** | 0.064399 | 0.554839 | Selected (lowest MAE) |
| `train_seconds` | `et_100` | 241 | 0.039276 | **0.064292** | **0.555668** | Exploratory |

### 2. Why Pooled Metrics, Residuals & Per-Dataset Breakdown Are Unavailable
The Phase 10.1 sandbox script persisted only aggregate `mean_mae`, `mean_rmse`, and `mean_r2` across folds. Out-of-fold predictions, per-fold metrics, and residual arrays were **not persisted**, so pooled OOF MAE/RMSE/R², median absolute error, Spearman correlation, and residual plots **cannot** be recomputed honestly without a new manual run.

### 3. Dataset Eligibility & Feature Audit
- **Why 37 records were excluded from `macro_f1`:** The 27 Phase 5 benchmark records (`breast_cancer: 9`, `digits: 9`, `wine: 9`) and 10 Phase 6 HPO pilot records (`breast_cancer/logistic_regression`) stored their score in top-level `record.label`, **not** in `features.observed_macro_f1`. This prevented mixing the 10 Phase 6 validation-set scores into the 204 Phase 9.1 test-set `macro_f1` scores.
- **Note on `train_seconds`:** Included all 241 records (231 on 80% train splits + 10 Phase 6 records on 60% train splits).
- **Active features used (4):** `n_samples`, `n_features`, `n_classes`, `model_id`. Hyperparameter features (`C`, `n_estimators`, `max_depth`, `kernel`, `solver`, `random_seed`) were **not** passed to the estimators.
- **Target leakage:** None detected. `StandardScaler` and `OneHotEncoder` were fitted strictly inside each training fold.

### 4. Methodological Limitations
- **Exploratory model-selection estimate:** The same 4 outer LODO folds were used both to select `et_100`/`gb_100` and report their metrics. Nested CV or an untouched 5th+ dataset is required for unbiased generalization claims.
- **Small dataset-family count:** Only 4 tabular classification datasets (`breast_cancer`, `digits`, `iris`, `wine`). `digits` is significantly larger (1,797 × 64, 10 classes), explaining extrapolation difficulty (negative runtime R² when holding out `digits`).
- **Missing baselines not yet executed:** `global_median`, `model_family_median`, `ridge_0.1`, `ridge_10.0`, `rf_200`, and Protocol A (grouped config CV).
