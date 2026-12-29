# Phase 10.2.1 Completion Report — Trained Model Evaluation, Reconciliation & Hardening

## 1. Executive Summary
Phase 10.2.1 audited all actual Phase 10 training outputs, reconciled dry-run vs execution discrepancies, inspected dataset integrity and split leakage, hardened model artifact verification and typed inference/fallback interfaces, and produced all required manifests and model cards. **No additional model fitting, retraining, final refitting, or unapproved downloads were performed.**

## 2. Independent Model Classification

| Model | Classification | Rationale |
|---|---|---|
| **Experiment Predictor — `macro_f1` (`et_100`)** | `CROSS-VALIDATION COMPLETED` / `FINAL FITTING REQUIRED` / `INDEPENDENT EVALUATION PENDING` / **NOT REGISTERED** / **NOT PROMOTED** | `mean_mae=0.051576`, `mean_rmse=0.084475`, `mean_r2=0.796417` across 4 exploratory LODO folds (`204` records). No serialized model artifact or OOF predictions exist yet. |
| **Experiment Predictor — `train_seconds` (`gb_100`)** | `CROSS-VALIDATION COMPLETED` / `FINAL FITTING REQUIRED` / `INDEPENDENT EVALUATION PENDING` / **NOT REGISTERED** / **NOT PROMOTED** | `mean_mae=0.037810s`, `mean_rmse=0.064399s`, `mean_r2=0.554839` across 4 exploratory LODO folds (`241` records, including 10 Phase 6 60%-train-split runs). No serialized model artifact or OOF predictions exist yet. |
| **Scientific Verifier (`tfidf_logreg_c1`)** | `CROSS-VALIDATION COMPLETED` / **`LEAKAGE RISK FOUND`** / `INDEPENDENT EVALUATION PENDING` / **DO NOT PROMOTE** | `mean_accuracy=0.758611`, `mean_macro_f1=0.715341` on 1,189 records — **mixed official SciFact `train` (868) + `dev` (321)**, with **47 multi-doc claims** able to split across `doc_id`-grouped folds and 2 cross-split duplicate texts. Frozen 60-case benchmark remains untouched. |

## 3. Root Causes Resolved in Code
1. **Single source of truth for dry-run & execution:** Added `resolve_predictor_candidates`, `filter_predictor_eligible_records`, and `resolve_verifier_candidates` in `src/researchforge/training/{predictor,verifier}.py` and wired both manual scripts to them.
2. **Hash-bound training approvals:** Both manual scripts now create and verify `TrainingApproval` bound to `ModelTrainingConfig` and dataset SHA-256, saving `approval_*.json`.
3. **Model artifact security (`src/researchforge/training/artifacts.py`):** Enforces format allowlist (`joblib_local_verified`, `json_params`, `onnx`), allowed-root confinement, symlink rejection, SHA-256 check, and registry hash matching.
4. **Typed inference & OOD/fallback safety:** Added `check_predictor_ood`, `predictor_infer`, and hybrid `verifier_infer` (deterministic-first override precedence; learned models disabled by default until promoted).

## 4. Key Deliverables
- JSON/CSV audits: [training_execution_reconciliation.json](training_execution_reconciliation.json), [predictor_dataset_eligibility_audit.json](predictor_dataset_eligibility_audit.json), [predictor_candidate_comparison.csv](predictor_candidate_comparison.csv), [predictor_fold_metrics.csv](predictor_fold_metrics.csv), [verifier_dataset_integrity_audit.json](verifier_dataset_integrity_audit.json), [verifier_candidate_comparison.csv](verifier_candidate_comparison.csv), [verifier_fold_metrics.csv](verifier_fold_metrics.csv), [model_artifact_inventory.json](model_artifact_inventory.json), [model_registry_status.json](model_registry_status.json).
- Reports & proposals: [predictor_evaluation_report.md](predictor_evaluation_report.md), [verifier_evaluation_report.md](verifier_evaluation_report.md), [predictor_model_card.md](predictor_model_card.md), [verifier_model_card.md](verifier_model_card.md), [model_promotion_proposals.md](model_promotion_proposals.md), [transformer_training_proposal.md](transformer_training_proposal.md), [remaining_dataset_acquisition_status.md](remaining_dataset_acquisition_status.md), [manual_training_commands.md](manual_training_commands.md).
- Runtime mirror: `%LOCALAPPDATA%\ResearchForgeAI\phase10_2_1\`.

## 5. Git & Restrictions Status
- Latest commit remains `e74d285` (uncommitted Phase 9.1, 9.2, 10.0–10.2, and 10.2.1 changes remain in the working tree; no commit or push made).
- Live SQLite DB remains at schema `9.0.0` (`0` rows in `model_registry_entries`).
- Active runtime path for both components remains `deterministic_fallback` / `v0_deterministic_lexical`.
