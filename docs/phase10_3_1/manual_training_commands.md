# Phase 10.3.1 — Manual Verification & Handover Commands

Per [`manual_training_policy.md`](../policies/manual_training_policy.md), no model training is run automatically. Local host hardware has no NVIDIA GPU (`i5-1240P`, `15.73 GB` RAM, Intel Iris Xe), so transformer fine-tuning must be executed manually on Google Colab or Kaggle.

## Verify the Portable Training Package Locally (PowerShell)

```powershell
Get-FileHash "$env:LOCALAPPDATA\ResearchForgeAI\exports\ResearchForge_SciBERT_Training.zip" -Algorithm SHA256
# Expected: A6E05071EEC3F0446DC6298D5A5917D5F6AB4C2D90FD657111D21F07F5172B12
```

## Run Local Quality Checks (Optional)

```powershell
uv run ruff format --check src tests
uv run ruff check src tests
uv run mypy src
uv run pytest --tb=short
```

## External GPU Execution

Follow:
- [`google_colab_execution_guide.md`](google_colab_execution_guide.md)
- [`kaggle_execution_guide.md`](kaggle_execution_guide.md)

After downloading external run outputs into `%LOCALAPPDATA%\ResearchForgeAI\phase10_3_1\external_runs\`, share the actual `metrics.json`, `oof_predictions.jsonl`, and checkpoint SHA-256 to proceed with post-training audit and comparison against the `0.6015` TF-IDF baseline.
