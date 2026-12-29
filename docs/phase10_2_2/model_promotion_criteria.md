# Model Promotion Criteria — Phase 10.2.2

A model may be registered in SQLite `v10.0.0` once trained and hash-verified, **without** automatic promotion. Promotion requires explicit human sign-off plus:

1. **Experiment Predictor:**
   - Beats both `global_median` and `model_family_median` on MAE and RMSE across Protocol A & B.
   - Final `.joblib` artifact reload-verified with SHA-256 bound to `ModelRegistryEntry` and `TrainingApproval`.
   - OOD abstention enforced for unseen datasets, CNNs/transformers/LLMs, or hardware changes.
2. **Scientific Verifier:**
   - Trained strictly on official SciFact `train` with connected claim–doc component grouping.
   - Joint claim–evidence model outperforms both `claim_only` and `evidence_only` shortcut baselines.
   - Evaluated on official `dev` and once on the untouched frozen 60-case benchmark without threshold tuning.
   - Hybrid deterministic-first override verified (cannot override numerical or integrity failures).
3. **Rollback:** `ModelRegistryStore.rollback_to_fallback(component)` demotes promoted entries and restores `deterministic_fallback` immediately.
