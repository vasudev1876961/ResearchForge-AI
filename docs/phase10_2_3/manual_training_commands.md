# Manual Training Commands — Phase 10.2.3

Only **one** refit is currently recommended before rebuilding the Verifier dataset with non-empty distractor evidence. Do **not** execute automatically.

### 1. Recommended: Refit `train_seconds` Winner (`rf_100`) on Clean `v2.1.0` Schema (Zero `[9, 10]` Warning)
- **Dataset:** `241` verified records, `1` fit, `~0.2s` CPU, `~512 MiB` RAM, `<1 MB` disk.
```powershell
Set-Location "c:\Users\vasud\OneDrive\Desktop\ResearchForge AI\ResearchForge-AI"
uv run python scripts/train_experiment_predictor.py --approved-by "vasud" --target train_seconds --feature-set v2_full --candidate-set full --mode final --selected-candidate rf_100 --cv-metrics-json "$env:LOCALAPPDATA\ResearchForgeAI\phase10_2_2\predictor\output\predictor_train_seconds_lodo_fold_metrics.json"
```

### 2. Optional: Refresh `macro_f1` `et_100` on Clean `v2.1.0` Schema (Zero `[9, 10]` Warning)
```powershell
uv run python scripts/train_experiment_predictor.py --approved-by "vasud" --target macro_f1 --feature-set v2_full --candidate-set full --mode final --selected-candidate et_100 --cv-metrics-json "$env:LOCALAPPDATA\ResearchForgeAI\phase10_2_2\predictor\output\predictor_macro_f1_grouped_fold_metrics.json"
```

*Do NOT refit the TF-IDF Verifier until `INSUFFICIENT_EVIDENCE` rows contain non-empty retrieved distractor abstracts.*
