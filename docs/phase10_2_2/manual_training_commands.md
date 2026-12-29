# Manual Training Execution Commands — Phase 10.2.2

All commands use **verified, existing CLI flags**. No training is launched automatically.

## Stage A — Environment, Sandbox & Migration Check (Read-Only)
```powershell
Set-Location "c:\Users\vasud\OneDrive\Desktop\ResearchForge AI\ResearchForge-AI"
uv run researchforge sandbox status
uv run python scripts/train_experiment_predictor.py --dry-run --target macro_f1 --feature-set v2_full --protocol lodo --candidate-set full
uv run python scripts/train_scientific_verifier.py --dry-run --candidate-set full --text-mode joint
```

## Stage B — Corrected Experiment Predictor Training (Docker Sandbox, Manual)
- Saves `*_fold_metrics.json`, `*_oof_predictions.jsonl`, `approval_*.json`, and (in `--mode final`) `*.joblib` + `*_manifest.json`.
```powershell
# Full 9-candidate CV with v2 features & median baselines (LODO + Grouped)
uv run python scripts/train_experiment_predictor.py --approved-by "vasud" --target macro_f1 --feature-set v2_full --protocol lodo --candidate-set full --mode cv
uv run python scripts/train_experiment_predictor.py --approved-by "vasud" --target macro_f1 --feature-set v2_full --protocol grouped --candidate-set full --mode cv
uv run python scripts/train_experiment_predictor.py --approved-by "vasud" --target train_seconds --feature-set v2_full --protocol lodo --candidate-set full --mode cv

# Feature ablation comparison (optional)
uv run python scripts/train_experiment_predictor.py --approved-by "vasud" --target macro_f1 --feature-set v1_four_features --protocol lodo --candidate-set phase10_1 --mode cv
uv run python scripts/train_experiment_predictor.py --approved-by "vasud" --target macro_f1 --feature-set v2_with_hparams --protocol lodo --candidate-set phase10_1 --mode cv

# Final deployable model refit (replace --selected-candidate if another model wins CV)
uv run python scripts/train_experiment_predictor.py --approved-by "vasud" --target macro_f1 --feature-set v2_full --candidate-set full --mode final --selected-candidate et_100
uv run python scripts/train_experiment_predictor.py --approved-by "vasud" --target train_seconds --feature-set v2_full --candidate-set full --mode final --selected-candidate gb_100
```

## Stage C — Corrected Scientific Verifier Training (Official SciFact Train Only, Manual)
```powershell
# Joint claim-evidence CV + shortcut diagnostics (6 candidates x 5 connected-component folds)
uv run python scripts/train_scientific_verifier.py --approved-by "vasud" --candidate-set full --text-mode joint --mode cv
uv run python scripts/train_scientific_verifier.py --approved-by "vasud" --candidate-set full --text-mode claim_only --mode cv
uv run python scripts/train_scientific_verifier.py --approved-by "vasud" --candidate-set full --text-mode evidence_only --mode cv

# Final deployable Verifier refit (replace --selected-candidate if another model wins CV)
uv run python scripts/train_scientific_verifier.py --approved-by "vasud" --candidate-set full --text-mode joint --mode final --selected-candidate tfidf_logreg_c1
```

## Stage D — Artifact Inspection (Read-Only)
```powershell
Get-ChildItem "$env:LOCALAPPDATA\ResearchForgeAI\phase10_2_2" -Recurse | Select-Object FullName, Length
```
