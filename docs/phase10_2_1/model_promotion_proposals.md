# Model Promotion Proposals — Phase 10.2.1

## Decision Summary: **0 Models Promoted** (All Remain on Deterministic Fallback)

| Component | Candidate | Recommendation | Blocking Requirements Before Promotion |
|---|---|---|---|
| `EXPERIMENT_PREDICTOR` (`macro_f1`) | `et_100` | **HOLD (`FINAL_FITTING_REQUIRED`)** | (1) Persist OOF predictions & missing baselines (`global_median`, `model_family_median`), (2) Add hyperparameter features (`C`, `n_estimators`, `max_depth`, `kernel`), (3) Final refit & SHA-256 verification, (4) Register in SQLite `v10.0.0`. |
| `EXPERIMENT_PREDICTOR` (`train_seconds`) | `gb_100` | **HOLD (`FINAL_FITTING_REQUIRED`)** | Same as above + note 60%-vs-80% split-size difference for the 10 Phase 6 records. |
| `SCIENTIFIC_VERIFIER` | `tfidf_logreg_c1` | **REJECT FOR PROMOTION (`LEAKAGE_RISK_FOUND`)** | (1) Retrain strictly on official SciFact `train` (868 records) grouped by `claim_id`, (2) Evaluate on untouched official `dev` (321 records), (3) Run claim-only & evidence-only shortcut diagnostics, (4) Evaluate frozen 60-case benchmark once locked, (5) Calibrate probabilities. |
