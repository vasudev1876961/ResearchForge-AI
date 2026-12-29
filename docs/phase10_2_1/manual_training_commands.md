# Manual Training & Verification Commands — Phase 10.2.1 (Gate 15)

All commands below use **verified, existing scripts and CLI flags**. Under the Mandatory Manual Training and Live Monitoring Policy, **no fitting is launched automatically**.

### 1. Dry-Run Consistency Checks (Zero Fitting — Already Safe)
```powershell
Set-Location "c:\Users\vasud\OneDrive\Desktop\ResearchForge AI\ResearchForge-AI"
uv run python scripts/train_experiment_predictor.py --dry-run --candidate-set phase10_1 --target macro_f1
uv run python scripts/train_experiment_predictor.py --dry-run --candidate-set phase10_1 --target train_seconds
uv run python scripts/train_experiment_predictor.py --dry-run --candidate-set full --target macro_f1
uv run python scripts/train_scientific_verifier.py --dry-run --candidate-set phase10_2
uv run python scripts/train_scientific_verifier.py --dry-run --candidate-set full
```

### 2. Run Experiment Predictor with Hash-Bound Approval (Docker Sandbox, Manual)
- Executes inside `researchforge-sandbox:phase4.1` (`1` CPU, `512 MiB` RAM, no network, `USER 65534:65534`).
- Saves `approval_<target>_<mode>.json` bound to config & dataset SHA-256.
```powershell
uv run python scripts/train_experiment_predictor.py --approved-by "vasud" --candidate-set phase10_1 --target macro_f1 --mode cv
uv run python scripts/train_experiment_predictor.py --approved-by "vasud" --candidate-set phase10_1 --target train_seconds --mode cv
```

### 3. Run Scientific Verifier with Hash-Bound Approval (Docker Sandbox, Manual)
```powershell
uv run python scripts/train_scientific_verifier.py --approved-by "vasud" --candidate-set phase10_2 --mode cv
```

### 4. Inspect Sandbox Readiness & Persisted Phase 10 Artifacts (Read-Only)
```powershell
uv run researchforge sandbox status
Get-ChildItem "$env:LOCALAPPDATA\ResearchForgeAI\phase10" -Recurse | Select-Object FullName, Length
```

*Note: Final model artifact serialization (`joblib_local_verified`), OOF prediction persistence, SciFact `train`-only claim-grouped splitting, shortcut-learning (`claim_only` / `evidence_only`) runs, and frozen 60-case benchmark evaluation require the next sandbox runner update before manual execution.*
