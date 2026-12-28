# ResearchForge AI — Phased Implementation Roadmap (WP0.10)

## 1. Phase Ordering Evaluation (Recommended Adjustment)

The proposed 17-phase structure (Phase 0–16) is sound, with **one key refinement**: deliver the **first working end-to-end vertical slice (MVP)** as soon as Phase 4/7 foundations land—before building heavy multi-agent complexity, full PDF/Qdrant/KG extras, or the React Web UI. Specifically, Phase 5/7 minimal tabular metrics + deterministic stats + Markdown report are pulled into the **MVP Milestone**, while full DL/GPU workers and advanced features follow incrementally.

## 2. Phase Overview Table

| Phase | Name | Key Work Packages / Deliverables | Dependencies | Primary Gate / Human Approval | Est. Effort* |
|---|---|---|---|---|---|
| **P0** | Requirements & Architecture | Inspection, SRS, architecture, 12 diagrams, model/data/security/test plans | None | **User approval to start P1** | Done |
| **P1** | Core Foundation & CLI | Git init (outside OneDrive recommended), `uv` lockfile, `core` DTOs, config (`RF_DATA_DIR`), event bus, redaction, SQLite+CAS storage, Typer CLI, CI YAML | P0 + license choice (ADR-012) | `ruff`/`mypy`/`pytest` green; CLI responsive; zero OneDrive DB locking | 1–2 wks |
| **P2** | Literature Intelligence | OpenAlex/arXiv connectors, caching, Crossref citation verification, optional chunking/BM25/Qdrant/NetworkX KG | P1 | Citation fixtures 100% verified; rate-limit tests pass | 1–2 wks |
| **P3** | Agent Orchestration & Tooling | `LLMProvider` (`mock`, optional `ollama`/cloud), budget guard, Tool Registry, bounded state machine, HITL approval gate | P1–P2 | Loop-cap & unauthorized-tool tests pass; offline CI mode works | 2 wks |
| **P4** | Code Gen, Validation & Execution | Vetted templates, static AST/import/secret checks, `VettedLocalSubprocessBackend`, `ResourceMonitor`, **WSL2 Docker Engine setup** for untrusted code | P3 | Malicious fixtures blocked; timeout/RAM cap kills cleanly; **approval before Docker install** | 2–3 wks |
| **P5** | Experiment Management | Multi-seed runner, Parquet metrics/predictions, failure preservation, artifact SHA-256, remote GPU worker contract | P4 | MVP tabular benchmark executes across 5 seeds with reproducible hashes | 1–2 wks |
| **P6** | Debugging & Optimization | Deterministic failure classifier, bounded `DebugRepairAgent` (<=2 retries), budgeted Optuna HPO | P4–P5 | Synthetic error classification & HPO trial-cap tests pass | 1–2 wks |
| **P7** | Evaluation, Verification & Reporting | SciPy/Statsmodels comparisons, ECE/Brier calibration, Claim Verification, Markdown/JSON report with programmatic number injection | P5 | **MVP Milestone Gate:** zero metric diff vs. Parquet; zero unverified citations | 1–2 wks |
| **P8** | Research Memory & Reproducibility | Separated Research Memory store, `repro_manifest.json`, `researchforge verify` tamper detection | P5, P7 | Single-bit tamper test fails verification loudly | 1 wk |
| **P9** | Training Data Infrastructure | Provenance-tagged records, redaction, dedup, human review queue, grouped splits, leakage detector, versioned Parquet datasets | P8 | Leakage detector 100% catch rate; `SYNTHETIC_DRAFT` excluded from gold | 2 wks |
| **P10** | Specialized Custom Models | Offline training & eval for Router, Experiment Predictor, Debugger (CPU), plus Verifier & Embeddings (GPU recommended) | P9 | Each model must beat deterministic/pretrained baseline + **human promotion approval** | 3–4 wks |
| **P11** | Scientific LLM Fine-Tuning | SFT dataset prep (local), LoRA/QLoRA fine-tuning (external CUDA GPU), eval vs. base model, optional quantized export | P9–P10 + GPU budget | **Approval for GPU spend/data transfer**; beats untuned base on schema/fidelity | 2–4 wks |
| **P12** | Learning-Enhanced Orchestration | Feature-flagged Router/Verifier/Predictor/Debugger integration, shadow evaluation, drift monitoring, instant rollback | P10–P11 | Forced failure falls back cleanly to baseline | 1–2 wks |
| **P13** | Full-Stack Web Application | FastAPI REST+SSE gateway + React/TS/Vite dashboard (workflows, literature, experiments, approvals, registry, reports) | P7–P8 (can start earlier after P7) | Zero TS errors; Playwright E2E green; API contract tests pass | 3–4 wks |
| **P14** | Integration, Security & Benchmarking | Full 5-tier comparative benchmark, ablations, security audit, resource/repro validation | P12–P13 | Zero critical security findings; benchmark report reproducible | 2–3 wks |
| **P15** | Advanced Autonomous Research | Multi-domain adapters, uncertainty-aware experiment prioritization, active learning queues | P14 | Demonstrated on ≥2 distinct research domains | Ongoing |
| **P16** | Documentation & Release | MkDocs user/dev docs, license audit, reproducibility guide, versioned v1.0 release | P14 | Clean install from lockfile + release checklist signed | 1–2 wks |

*\*Effort estimates assume focused solo/small-team part-time engineering; actual calendar duration depends on scope and GPU access.*

## 3. Detailed Phase 1 Implementation Plan (Next Pending Approval)

Phase 1 begins **only after explicit user approval** and covers:
1. **Decisions & Setup:** Confirm repository root (recommend moving active working repo outside OneDrive, or setting `RF_DATA_DIR=%LOCALAPPDATA%\ResearchForgeAI\data`) and license (ADR-012: Apache-2.0 recommended).
2. **Project Scaffolding:** `git init`, `pyproject.toml` with optional extras (`ml`, `dl`, `llm`, `web`, `dev`), clean `uv` virtual environment + `uv.lock` (isolated from conflicting global Python packages).
3. **Core Package (`src/researchforge/core/`):** Pydantic v2 DTOs (`contracts.py`, `models.py`), `EpistemicStatus` enum, hierarchical config loader, typed `EventBus`, structured JSON logger with secret redaction, custom exceptions.
4. **Storage & Security (`storage/`, `security/`):** SQLite engine (WAL, foreign keys), initial schema migration, content-addressed artifact store (`sha256`), append-only audit log writer, canonical path guard.
5. **CLI (`cli/`):** Typer + Rich commands (`init`, `config show`, `status`, `verify-env`) with `--json` mode.
6. **Tests & CI:** Pytest suite covering DTO round-trips, config precedence, redaction, CAS tamper detection, SQLite persistence, CLI exit codes; import-boundary check; GitHub Actions workflow (`ruff`, `mypy`, `pytest`).

**Phase 1 Exit Criteria:** `uv run ruff check .`, `uv run mypy src/`, and `uv run pytest` all pass cleanly on local Python 3.12 with zero network calls and zero conflicts with global site-packages.
