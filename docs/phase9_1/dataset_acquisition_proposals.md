# Phase 9.1 Public Dataset Acquisition Proposals (Awaiting Approval)

**Status:** Zero external datasets downloaded. Each source requires explicit user approval before acquisition.

| Component | Dataset | Official Source | License | Approx. Records | Est. Download | Adapter Implemented |
|---|---|---|---|---:|---:|---|
| `VERIFIER` | **SciFact v1.0** | `https://github.com/allenai/scifact` | `CC-BY-4.0` | `1,409` claims | `~35 MB` | `adapt_scifact_record` |
| `EMBEDDING` | **SciDocs (BEIR)** | `https://github.com/allenai/scidocs` | `CC-BY-4.0` | `25,657` docs | `~136 MB` | `adapt_scidocs_pair` |
| `SCIENTIFIC_LLM` | **QASPER v0.3** | `https://allenai.org/data/qasper` | `CC-BY-4.0` | `5,049` QA | `~40 MB` | `adapt_qasper_record` |
| `EXPERIMENT_PREDICTOR` | **OpenML-CC18 runs** | `https://www.openml.org` | `CC-BY-4.0` | `72` tasks (+ run metadata) | `~20 MB` | `adapt_openml_run_record` |
| `DEBUGGER` | **BugsInPy metadata** | `https://github.com/soarsmu/BugsInPy` | `MIT` | `493` Python bugs | `~25 MB` | `adapt_bugsinpy_metadata` *(no patch execution)* |

**Total estimated download size:** `~256 MB` (well within `115.21 GB` free disk).
**Security controls:** HTTPS-only, approved URL check, expiry & replay protection, SHA-256 hash check, zip/tar path-traversal & symlink rejection, bounded extraction, and unsafe format blocking (`.pkl`, `.joblib`, `.exe`, `.sh`).
**Rollback:** All raw downloads land outside OneDrive under `%LOCALAPPDATA%\ResearchForgeAI\datasets\raw\` and can be deleted cleanly without touching source code or historical DBs.
