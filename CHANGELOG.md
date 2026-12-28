# Changelog

All notable changes to ResearchForge AI are documented in this file.

## [0.1.0] — Phase 5 (2026-12-28)

### Added
- Scientific experiment management subsystem (`src/researchforge/experiments/`): built-in dataset registry (`breast_cancer`, `wine`, `digits`, `iris`), scientific algorithm registry (`logistic_regression`, `random_forest`, `svm`, `decision_tree`, `dummy`), hyperparameter validation, canonical SHA-256 config hashing, 3x3x3 deterministic matrix expansion, `ExperimentStatus` lifecycle, trusted deterministic `scikit-learn` template, pure-Python independent metric recomputation, multi-seed aggregation preserving failed runs, and non-destructive SQLite `4.0.0 → 5.0.0` migration.
- CLI extensions: `dataset {list,inspect}`, `model {list,inspect,validate-config}`, `benchmark {list,prepare,inspect}`.
- Benchmark execution proposal (`docs/phase5/benchmark_execution_proposal.md`) prepared and awaiting explicit approval.

## [0.1.0] — Phase 4.1 (2026-12-28)

### Added
- Installed official Docker Engine CE `29.10.2` (`containerd v2.4.3`, `runc 1.5.3`, cgroups v2, seccomp) in WSL2 `Ubuntu 24.04.1 LTS`.
- Pinned `docker/Dockerfile.sandbox` to `python@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76` and built `researchforge-sandbox:phase4.1` (`652,481,375` B, `USER 65534:65534`, single-thread BLAS).
- Added `src/researchforge/execution/wsl.py` (`WslDockerRunner`, `windows_path_to_wsl`, `truncate_utf8_bytes`) and `src/researchforge/execution/readiness.py` (`ExecutionReadinessRecord`).
- Verified real container isolation, deterministic NumPy math, and 2-run bitwise-reproducible `scikit-learn` breast cancer experiment (`accuracy=0.982456`, `roc_auc=0.99537`).

## [0.1.0] — Phase 4 (2026-12-28)

### Added
- Structured code generation, review, AST static validation, dependency allowlist, and bounded revision workflow (`src/researchforge/codegen/`).
- Execution backend abstraction, non-executing `MockExecutionBackend`, hardened `DockerExecutionBackend` argv builder (fails closed while Docker is absent), strict `ExecutionStatus` lifecycle, hash-bound `verify_execution_approval()`, `ExecutionManifest`, and non-destructive SQLite `3.0.0 → 4.0.0` migration (`src/researchforge/execution/`).
- Proposed `docker/Dockerfile.sandbox` (not built/pulled) and `docs/phase4/sandbox_installation_proposal.md` (awaiting approval).
- CLI extensions: `sandbox {status,capabilities}`, `code validate`, `execution status`.
- ADR-014 recorded (Docker Engine in WSL2 Ubuntu preferred over Docker Desktop).

## [0.1.0] — Phase 3 (2026-12-28)

### Added
- Domain-aware literature query builder (`query_builder.py`), IR evaluation metrics (`evaluation.py`), IPv4-mapped IPv6 SSRF guard, and `trust_env=False` default in `SafeHttpClient`.
- Provider-independent LLM layer (`src/researchforge/llm/`): contracts, `MockLLMProvider`, `OpenAICompatibleProvider` + optional `Ollama` adapter (`httpx`), `ProviderRegistry` (no silent external fallback), structured output repair, `BudgetTracker`.
- Intelligent permissioned Tool Registry (`src/researchforge/tools/`): explicit registration, prohibited Phase 3 permissions blocked (`CODE_EXECUTION`/`MODEL_TRAINING`), arg-hash-bound expiring approval grants, default deterministic & local literature tools.
- Production agents (`src/researchforge/agents/`): versioned prompts with `<untrusted_data>` fencing, deterministic objective interpreter, `PaperAnalysisAgent`, `GapHypothesisAgent`, `ExperimentPlannerAgent`, and deterministic plan validator.
- Multi-agent orchestration (`src/researchforge/orchestration/`): ADR-013 lightweight orchestrator, SQLite v2.0.0→v3.0.0 migration, SHA-256 checkpoints, hash-bound HITL approvals, future Router/SFT training contracts.
- CLI extensions: `llm {providers,test}`, `tool {list,show}`, `research {create,status,inspect,approve,reject,cancel,export}`.

## [0.1.0] — Phase 2 (2026-12-28)

### Added
- Scientific literature intelligence package (`src/researchforge/literature/`): domain contracts, SSRF-safe retrying `SafeHttpClient`, canonical metadata normalization, deterministic-first deduplication, `arXiv`/`OpenAlex`/`Crossref` provider adapters, citation resolution & BibTeX/JSON/text export.
- Controlled PDF acquisition (`acquisition.py`), `pypdf`-based page/section parsing (`parsing.py`), and source-linked chunking (`chunking.py`).
- Non-destructive SQLite schema migration (`1.0.0` → `2.0.0`), SQLite FTS5 + BM25 lexical retrieval with query sanitization, research collections, NetworkX provenance-backed knowledge graph with JSON/GraphML export.
- Pluggable semantic embedding interface (`DeterministicTestEmbeddingProvider` for CI only) and hybrid RRF/weighted fusion with honest lexical fallback.
- Training data foundation contracts (`training_contracts.py`) and extended CLI (`literature`, `citation`, `collection`, `graph`).
- Replaced `LICENSE` with verbatim official Apache License, Version 2.0 text (copyright holder placeholder retained pending confirmation).

## [0.1.0] — Phase 1 (2026-12-27)

### Added
- Repository initialization (Apache-2.0 notice, `pyproject.toml`, `uv.lock`, `.gitignore`, `.env.example`, `configs/default.toml`, GitHub Actions CI workflow).
- Core package (`core/`): Pydantic v2 domain models, epistemic status taxonomy, deterministic workflow lifecycle state machine, synchronous typed `EventBus`, hierarchical configuration loader (`RF_*` env vars), structured JSON logger with rotation, and separate redacted audit log writer.
- Security package (`security/`): canonical path validation (traversal, absolute, mixed separator, drive-relative, UNC, symlink/junction guards) and secret/token redaction.
- Storage package (`storage/`): SQLAlchemy 2.x SQLite metadata database (WAL mode, foreign keys ON, schema versioning) and streaming SHA-256 content-addressed artifact store.
- Training provenance foundation (`core/provenance.py`) with explicit eligibility evaluation and `SYNTHETIC_DRAFT` exclusion from gold labels.
- Functional Typer + Rich CLI (`researchforge`) covering `init`, `status`, `verify-env`, `config show`, `project create/list/show`, and `artifact add/list/verify`.
- Automated unit, integration, security, CLI, and import-boundary test suite.
- Phase 1 documentation and validation reports under `docs/phase1/`.
