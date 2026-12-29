# Two-Path Experiment Predictor Inference Policy — Phase 10.2.4

**Default Runtime Path:** `deterministic_fallback` (all learned models remain `is_promoted=False`).

| Path | Condition | Source | Reported Reference |
|---|---|---|---|
| **1. Known dataset-family** | `dataset_id ∈ {breast_cancer, wine, digits, iris}` & known model family | `et_100` (`macro_f1`), `rf_100` (`train_seconds`) | Grouped `macro_f1` MAE=`0.017192`, R²=`0.969262` |
| **2. Unseen dataset-family** | New tabular dataset within envelope | `model_family_median` baseline | LODO `macro_f1` MAE=`0.042762`, R²=`0.832152` |
| **3. Unsupported / OOD** | CNNs, transformers, LLMs, GPU jobs, `n_samples > 5000` | Honest abstention | `abstained=True` |
| **4. Deterministic fallback** | Unpromoted / missing artifact | `deterministic_fallback` | Active default |

No confidence scores or calibrated prediction intervals are manufactured.
