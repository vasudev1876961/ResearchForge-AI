# Experiment Predictor Generalization Report — Phase 10.2.3

## Key Verified Results (Recomputed From Persisted OOF Predictions)

| Protocol | Top Candidate | N OOF | Fold-Mean MAE | Fold-Mean RMSE | Fold-Mean R² | Pooled R² |
|---|---|---:|---:|---:|---:|---:|
| `macro_f1` **LODO** (unseen dataset) | **`model_family_median`** | 204 | **0.042762** | **0.075314** | **0.832152** | 0.812137 |
| `macro_f1` **LODO** (best learned) | `rf_100` | 204 | 0.053359 | 0.086464 | 0.796104 | 0.769309 |
| `macro_f1` **LODO** (saved) | `et_100` | 204 | 0.059065 | 0.096166 | 0.739131 | 0.726319 |
| `macro_f1` **Grouped** (seen dataset, unseen config) | **`et_100`** | 204 | **0.017192** | **0.028815** | **0.969262** | 0.977586 |
| `macro_f1` **Grouped** (baseline) | `model_family_median` | 204 | 0.039684 | 0.076333 | 0.809330 | 0.831823 |
| `train_seconds` **LODO** (winner) | **`rf_100`** | 241 | **0.034115** | **0.054160** | **0.683578** | 0.519464 |
| `train_seconds` **LODO** (saved) | `gb_100` | 241 | 0.036494 | 0.056880 | 0.652977 | 0.497890 |

## Root Cause of Imputer Warning `[9 10]`
Numeric `SimpleImputer` indices **`[9, 10]`** correspond exactly to **`hp_min_samples_split`** (`idx 9`, 100% `None`) and **`hp_min_samples_leaf`** (`idx 10`, 100% `None`). Both were removed in **schema `v2.1.0`** (`21` features total).

## Recommended Two-Path Policy (Disabled Pending Promotion)
1. **Known dataset families (`breast_cancer`, `wine`, `digits`, `iris`), unseen hyperparameter configs:** Learned `et_100` (`macro_f1`) and `rf_100` (`train_seconds`).
2. **Unseen dataset families / OOD:** `model_family_median` fallback or honest abstention.
