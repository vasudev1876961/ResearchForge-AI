# Manual Training Commands — Phase 10.1 & 10.2

Under the **Mandatory Manual Training and Live Monitoring Policy**, **no model training was executed automatically**. Run these commands manually in PowerShell when ready.

Both scripts execute strictly inside the hardened WSL2 Docker sandbox (`researchforge-sandbox:phase4.1`, `1` CPU, `512 MiB` RAM, no network, `USER 65534:65534`, zero new host dependencies).

### 1. Set Working Directory & Dry-Run Both Plans (Zero Fitting)
```powershell
Set-Location "c:\Users\vasud\OneDrive\Desktop\ResearchForge AI\ResearchForge-AI"
uv run python scripts/train_experiment_predictor.py --dry-run
uv run python scripts/train_scientific_verifier.py --dry-run
```

### 2. Manually Train ResearchForge Experiment Predictor (Phase 10.1)
- **Dataset:** `241` verified Docker observations (`breast_cancer`, `wine`, `digits`, `iris`)
- **Protocol:** Leave-one-dataset-out (4 folds) × 4 models (`ridge_1.0`, `rf_100`, `gb_100`, `et_100`)
- **Output:** `%LOCALAPPDATA%\ResearchForgeAI\phase10\predictor\output\predictor_<target>_eval.json`
```powershell
uv run python scripts/train_experiment_predictor.py --approved-by "vasud" --target macro_f1
uv run python scripts/train_experiment_predictor.py --approved-by "vasud" --target train_seconds
```

### 3. Manually Train ResearchForge Scientific Verifier (Phase 10.2)
- **Dataset:** `1,189` normalized `SciFact v1.0` claim–evidence records (`CC-BY-4.0`, frozen 60-case benchmark held out)
- **Protocol:** Group-isolated 5-fold CV by `doc_id` × 5 candidates (`dummy_majority`, `tfidf_logreg_c1`, `tfidf_logreg_c10`, `tfidf_linsvm_c1`, `tfidf_sgd_log`)
- **Output:** `%LOCALAPPDATA%\ResearchForgeAI\phase10\verifier\output\verifier_cv_eval.json`
```powershell
uv run python scripts/train_scientific_verifier.py --approved-by "vasud"
```

After running, share the terminal outputs and I will register the evaluated models and update the Phase 10 completion report.
