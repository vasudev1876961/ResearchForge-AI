# Manual Execution Commands — Experiment Predictor Observation Study (Gates 6 & 7)

Under the **Mandatory Manual Training and Live Monitoring Policy**, this study was **not** executed automatically. When you are ready to run it manually in PowerShell:

### 1. Set Working Directory & Verify Environment
```powershell
Set-Location "c:\Users\vasud\OneDrive\Desktop\ResearchForge AI\ResearchForge-AI"
uv run python scripts/run_predictor_observation_study.py --dry-run
```

### 2. Optional Smoke Test (First 3 Runs Only)
```powershell
uv run python scripts/run_predictor_observation_study.py --approved-by "vasud" --limit 3
```

### 3. Run the Full 204-Run Matrix (Sequential, 1 Container at a Time)
```powershell
uv run python scripts/run_predictor_observation_study.py --approved-by "vasud" --resume
```

### 4. Resume After Interruption (Ctrl+C)
Re-run the exact same `--resume` command; already-recorded `config_sha256` entries in `%LOCALAPPDATA%\ResearchForgeAI\phase9_1\predictor_study\observations.jsonl` are automatically skipped.

### Live Terminal Output Includes
- `[idx/total]`, `dataset`, `model`, `seed`, `status`, `accuracy`, `train_s`, `wall_s`, `ok/fail`, `elapsed`, and `eta`.
- **Expected runtime:** ~`19.7 min` sequential (`204 × 5.8s` measured mean).
- **Worst-case timeout budget:** `3.40 h` (`60s` max timeout per run).
- **Expected artifact storage:** ~`11.2 MB` outside OneDrive.
