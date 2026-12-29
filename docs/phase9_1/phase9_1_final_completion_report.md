# ResearchForge AI — Phase 9.1 Final Completion Report

**Date:** 2026-12-29
**Local Git Checkpoint:** `e74d285` (`feat: implement Phase 8 research memory architecture and Phase 9 training data ingestion pipeline`) — **no push to GitHub**
**Total Downloaded:** `3,135,948` bytes (~`2.99 MiB` / `512 MiB` budget — `0.58%`)
**Sandbox Readiness:** `ready: true` (`sha256:839eca84b3be8ddef21d799967a87541d2cb63da8666ca38a6a75eea2fa114a1`)

## 1. Public Dataset Acquisition Results (Outside OneDrive)

| Source | Status | License | Bytes | SHA-256 (prefix) | Records | Split Overlap |
|---|---|---|---:|---|---:|---:|
| **SciFact v1.0** | **ACQUIRED_AND_NORMALIZED** | `CC-BY-4.0` | `3,115,079` | `11c621288d41...` | `1,189` claim–evidence | `0` |
| **OpenML-CC18 runs (task 3)** | **ACQUIRED_METADATA_ONLY** | `CC-BY-4.0` | `9,054` | `effb96cb0a81...` | `50` run metadata | n/a |
| **BugsInPy projects index** | **ACQUIRED_PROJECT_INDEX_ONLY** | `MIT` | `11,815` | `5a7b67430983...` | `17` projects | n/a |

- **SciDocs** and **QASPER** remain pending follow-on acquisition (direct plain-JSONL URLs not fetched yet in this run).
- Zero model weights downloaded. Zero BugsInPy repos cloned or patches executed. Zero unsafe `.pkl`/`.joblib` artifacts accepted.
- Exports persisted under `%LOCALAPPDATA%\ResearchForgeAI\phase9_1\final\`: `dataset_acquisition_manifest.json`, `verifier_dataset_manifest.json`, `scifact_verifier_records.jsonl`, `openml_run_metadata.jsonl`, `bugsinpy_projects_metadata.jsonl`, `training_readiness_report.json`.

## 2. Actual Per-Component Training Readiness (SQLite v9 Total: `1,243` Records)

| Component | Status | Notes |
|---|---|---|
| **`VERIFIER`** | **`PILOT_TRAINING_DATA_READY`** | `1,189` real `SciFact` claim–evidence records + `5` deterministically verified claims (`0` group-split overlap, `0` contamination findings) |
| **`EXPERIMENT_PREDICTOR`** | **`INSUFFICIENT_TRAINING_DATA`** | `37` observed records; **manual 204-run study ready** (`matrix_sha256: 9d815921...`, will bring total to `241`) |
| `ROUTER` | `ACQUISITION_PENDING` | 2 historical pilot records in DB are not optimal comparative labels |
| `DEBUGGER` | `ACQUISITION_PENDING` | 12 synthetic fixtures + 17 BugsInPy project index entries (metadata-only) |
| `EMBEDDING` | `ACQUISITION_PENDING` | Pending `SciDocs` download |
| `SCIENTIFIC_LLM` | `ACQUISITION_PENDING` | Pending `QASPER` download |

## 3. Manual 204-Run Observation Study (Waiting for User Execution)
Under the **Mandatory Manual Training and Live Monitoring Policy**, the 204-run study was **not** executed automatically. Ready-to-paste PowerShell commands are in [manual_execution_commands.md](manual_execution_commands.md).

Phase 10 has **not** been started.
