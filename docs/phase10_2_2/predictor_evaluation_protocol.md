# Experiment Predictor Evaluation Protocol — Phase 10.2.2

```mermaid
flowchart LR
    A["241 Verified Records"] --> B{"Target Eligibility"}
    B -->|macro_f1: 204 p9.1 test| C["Feature Pipeline v2 (No Leakage)"]
    B -->|train_seconds: 241| C
    C --> D["Protocol A: 5-Fold Grouped Config CV"]
    C --> E["Protocol B: 4-Fold LODO"]
    D --> F["OOF Predictions + Fold Metrics"]
    E --> F
    F --> G["Pure-Python Metrics (MAE/RMSE/R2/MedAE/Spearman)"]
    G --> H["Final Refit (--mode final) -> joblib_local_verified"]
```

- **Baselines:** `global_median`, `model_family_median` (computed strictly inside each training fold).
- **Ablation sets:** `v1_four_features`, `v2_with_hparams`, `v2_full` (all pass `assert_no_target_leakage`).
- **Leakage rule:** Phase 6 validation `macro_f1` (10 records) is excluded from held-out test `macro_f1`. Repeated seeds share the same `group_id` so equivalent configurations never cross Protocol A folds.
- **Generalization honesty:** With only 4 dataset families (`breast_cancer`, `wine`, `digits`, `iris`), LODO estimates are model-selection estimates; a 5th+ untouched dataset is required for unbiased external test claims.
