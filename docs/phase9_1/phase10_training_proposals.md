# Phase 10 Proposed Training Plans (NOT Executed — Manual Policy Applies)

Under the **Mandatory Manual Training and Live Monitoring Policy**, none of these trainings may start automatically.

## 1. ResearchForge Verifier (`PILOT_TRAINING_DATA_READY`)
- **Dataset:** `scifact-1.0` (`1,189` normalized claim–evidence records, group-isolated by `doc_id`, `0` overlap) + frozen 60-case ResearchForge evaluation benchmark (strictly held out).
- **CPU Baseline:** TF-IDF + Logistic Regression / LinearSVC (`scikit-learn`, `< 30s` on CPU, `< 100 MB` RAM, `< 10 MB` checkpoint).
- **Advanced Candidate (GPU/remote recommended):** `microsoft/deberta-v3-small` or `allenai/scibert_scivocab_uncased` (requires explicit approval to download weights & PyTorch/Transformers).

## 2. ResearchForge Experiment Predictor (`INSUFFICIENT_TRAINING_DATA` until 204-run manual study completes)
- **Dataset:** `37` existing + up to `204` new manual Docker observations (`241` total).
- **CPU Baseline:** Ridge / Random Forest tabular regressor (`accuracy`, `macro_f1`, `log_loss(train_seconds)`), group-split by dataset & config family (`< 10s` on CPU, `< 50 MB` RAM).

## 3. Remaining Components (`ROUTER`, `DEBUGGER`, `EMBEDDING`, `SCIENTIFIC_LLM`)
Deferred pending additional approved data acquisition (`SciDocs`, `QASPER`, OpenML per-run eval scores, and natural routing/failure logs).
