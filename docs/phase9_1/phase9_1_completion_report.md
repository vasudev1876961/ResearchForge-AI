# ResearchForge AI — Phase 9.1 Completion Report

**Date:** 2026-12-29
**Status:** Independent engineering complete; external dataset downloads & manual observation execution await approval
**New External Dependencies:** `0`

## 1. Key Findings & Router Discrepancy Resolution
- **Router inventory discrepancy:** In Phase 6, `2` `RouterTrainingRecord` entries were written to `optimization_store`'s `router_training_records` table (SQLite v6). `scripts/run_phase9_inventory.py` ingested JSON exports from Phases 5–7 (`predictor_training_records.json`, `phase6_predictor_observations.json`, `debugger_training_records.json`, `verifier_training_records.json`) but did not query `router_training_records` directly. Those 2 records remain intact in SQLite and represent `manual_benchmark` pilot selections (NOT optimal comparative routing labels).
- **Host resources verified:** `3.68 GB` free / `15.73 GB` total RAM, `115.21 GB` free on `C:`.

## 2. Implemented Phase 9.1 Modules
- `src/researchforge/training_data/acquisition.py` — `sha256_file`, `safe_extract_archive` (rejects zip/tar path traversal, symlinks, hardlinks, file-count & byte bombs), and `ingest_approved_local_file` (HTTPS/size/expiry/hash/replay checks, idempotent copy).
- `src/researchforge/training_data/adapters.py` — Verified schema adapters for all 5 public candidates: `adapt_scifact_record`, `adapt_qasper_record`, `adapt_scidocs_pair`, `adapt_openml_run_record`, and `adapt_bugsinpy_metadata` (metadata-only, never executes patches).
- `scripts/run_predictor_observation_study.py` — Manual, checkpoint/resume-capable CPU-only study runner for `204` unique deduplicated configs (`4 datasets × 17 model/hyperparameter configs × 3 seeds`) with live terminal progress & ETA.
- `tests/unit/test_phase9_1_acquisition_adapters.py` — Tests covering archive safety, replay protection, SHA-256 verification, and all 5 adapters.

## 3. Proposals & Manual Commands (Nothing Executed / Downloaded)
- [dataset_acquisition_proposals.md](dataset_acquisition_proposals.md) — Exact sources, licenses, sizes (`~256 MB` total), and security controls.
- [manual_execution_commands.md](manual_execution_commands.md) — Ready-to-paste PowerShell commands for the 204-run observation study (`--dry-run` verified; `--limit 3` smoke + `--resume` full run).

## 4. Per-Component Training Readiness
| Component | Status | Notes |
|---|---|---|
| `ROUTER` | **ACQUISITION_PENDING** | 2 historical pilot records in DB are not optimal comparative labels |
| `VERIFIER` | **INSUFFICIENT_TRAINING_DATA** | 5 verified claims; `SciFact` proposal ready |
| `EXPERIMENT_PREDICTOR` | **INSUFFICIENT_TRAINING_DATA** | 37 observed; 204-run manual script ready (`241` total once executed) |
| `DEBUGGER` | **ACQUISITION_PENDING** | 12 synthetic fixtures only; `BugsInPy` metadata proposal ready |
| `EMBEDDING` | **ACQUISITION_PENDING** | `SciDocs` proposal ready |
| `SCIENTIFIC_LLM` | **ACQUISITION_PENDING** | `QASPER` proposal ready |

Phase 10 has **not** been started.
