# ResearchForge AI — Software Requirements Specification (WP0.2)

## 1. Document Conventions

- **Requirement ID Format:** `RF-<CAT>-<NNN>`
- **Priority:** `P0` (Critical / MVP blocker), `P1` (High / Core platform), `P2` (Medium / Advanced capability), `P3` (Low / Future extension)
- **Scope Tier:** `MVP` vs. `ADV` (Advanced)
- **Validation Method:** `Unit`, `Integration`, `Contract`, `E2E`, `Security`, `Benchmark`, `Manual`

## 2. Functional Requirements

### 2.1 Core Foundation & CLI (`CORE`, `CLI`)

| ID | Description | Priority | Scope | Deps | Measurable Acceptance Criteria | Validation | Phase |
|---|---|---|---|---|---|---|---|
| `RF-CORE-001` | Provide typed Pydantic v2 domain models for ResearchObjective, WorkflowState, Hypothesis, ExperimentPlan, ExperimentRun, MetricRecord, Artifact, Citation, Claim, VerificationResult, TrainingRecord. | P0 | MVP | — | 100% of models pass JSON round-trip serialization + strict schema validation tests. | Unit | P1 |
| `RF-CORE-002` | Load hierarchical configuration from defaults, YAML/TOML file, env vars (`RF_*`), and CLI flags, including `RF_DATA_DIR` outside OneDrive. | P0 | MVP | — | Precedence order verified across all 4 layers; invalid config fails fast with actionable message. | Unit | P1 |
| `RF-CORE-003` | Emit structured JSON logs and typed internal domain events with `workflow_id`, `run_id`, `trace_id`, timestamp, and secret redaction. | P0 | MVP | `RF-CORE-001` | 100% of core lifecycle events captured; regex-tested redaction strips mock API keys/tokens. | Unit, Security | P1 |
| `RF-CLI-001` | Provide Typer+Rich CLI supporting `init`, `config`, `status`, `run`, `literature`, `experiment`, `report`, and `verify` commands. | P0 | MVP | `RF-CORE-001..003` | All commands return exit code 0 on success, non-zero on error, and support `--json` output mode. | Integration, E2E | P1–P4 |

### 2.2 Literature Intelligence, Citations & Knowledge Graph (`LIT`, `CIT`, `KG`)

| ID | Description | Priority | Scope | Deps | Measurable Acceptance Criteria | Validation | Phase |
|---|---|---|---|---|---|---|---|
| `RF-LIT-001` | Retrieve scholarly papers from OpenAlex and arXiv APIs with rate limiting, retries, caching, and source provenance. | P0 | MVP | `RF-CORE-002` | Queries return normalized `PaperRecord` objects cached locally; respects rate limits under mocked 429 responses. | Integration | P2 |
| `RF-LIT-002` | Parse retrieved abstracts and optional local PDFs into structured chunks retaining section/page provenance. | P1 | ADV | `RF-LIT-001` | 100% of chunks map back to `paper_id`, page/section index, and source SHA-256. | Unit, Integration | P2 |
| `RF-LIT-003` | Index literature chunks for semantic search using local embeddings and Qdrant local mode (with TF-IDF/BM25 deterministic fallback). | P1 | ADV | `RF-LIT-002` | Retrieval benchmark reports Precision@K, Recall@K, MRR, nDCG; fallback works without neural deps. | Benchmark | P2 |
| `RF-CIT-001` | Resolve and verify citations against Crossref/OpenAlex/arXiv metadata and assign status (`VERIFIED`, `METADATA_ONLY`, `MISMATCH`, `UNRESOLVED`). | P0 | MVP | `RF-LIT-001` | 100% detection of deliberately corrupted DOIs/titles/years in test fixture set. | Unit, Integration | P2 |
| `RF-KG-001` | Maintain a local NetworkX knowledge graph linking papers, authors, concepts, datasets, methods, hypotheses, and experiments. | P2 | ADV | `RF-LIT-001` | Graph persists to disk and supports neighbor/path queries across ≥1,000 nodes in <1 s on CPU. | Integration | P2 |

### 2.3 Agentic Workflow & Orchestration (`AGT`, `LLM`, `TOOL`)

| ID | Description | Priority | Scope | Deps | Measurable Acceptance Criteria | Validation | Phase |
|---|---|---|---|---|---|---|---|
| `RF-LLM-001` | Provide a provider-independent `LLMProvider` interface supporting `mock`, `ollama` (optional), and configurable cloud adapters with budget tracking. | P0 | MVP | `RF-CORE-002` | All agent tests pass using `mock` provider with zero network calls; budget limit halts excess requests. | Contract, Unit | P3 |
| `RF-TOOL-001` | Implement a declarative Tool Registry with typed input/output schemas, permission scopes, risk tiers, and audit logging. | P0 | MVP | `RF-CORE-003` | Unauthorized tool invocation is denied and logged; schema mismatch raises validation error prior to call. | Unit, Security | P3 |
| `RF-AGT-001` | Execute research workflows via a bounded state machine with explicit transitions, retry policies, step/token/time budgets, and termination conditions. | P0 | MVP | `RF-LLM-001`, `RF-TOOL-001` | Loop-injection test terminates strictly at `max_steps` or `max_budget` without hanging. | Unit, Integration | P3 |
| `RF-AGT-002` | Support structured agent contracts (schemas, allowed tools, HITL gates) for Research Planning, Literature Analysis, Code Gen/Review, Execution, Debugging, Verification, and Reporting. | P1 | ADV | `RF-AGT-001` | 100% of registered agents pass contract schema validation tests. | Contract | P3 |
| `RF-AGT-003` | Enforce Human-in-the-Loop (HITL) approval gates prior to untrusted execution, expensive runs, dependency installs, external transfers, and model promotion. | P0 | MVP | `RF-AGT-001` | Automated tests verify workflow pauses at gate and resumes only on signed approval event. | Integration, Security | P3–P4 |

### 2.4 Code Generation, Validation & Execution (`CODE`, `EXEC`, `RES`)

| ID | Description | Priority | Scope | Deps | Measurable Acceptance Criteria | Validation | Phase |
|---|---|---|---|---|---|---|---|
| `RF-CODE-001` | Select validated experiment templates (MVP) or generate structured Python experiment scripts with declared dependencies and config interfaces. | P0 | MVP | `RF-AGT-001` | Generated/templated script conforms to standard runner entrypoint and emits structured metrics JSON. | Unit, Integration | P4 |
| `RF-CODE-002` | Perform static validation (AST syntax check, import allowlist, secret scan, ruff/mypy optional, smoke test) before any execution. | P0 | MVP | `RF-CODE-001` | Malicious test fixtures (`os.system`, `subprocess`, env exfil) are flagged and blocked pre-execution. | Security, Unit | P4 |
| `RF-EXEC-001` | Execute approved experiment code via pluggable `ExecutionBackend` (Docker/WSL2 isolated backend for untrusted code; restricted dev runner for vetted templates only). | P0 | MVP | `RF-CODE-002`, `RF-AGT-003` | Enforces timeout, working-dir isolation, stdout/stderr capture, exit code, and cancellation. | Integration, Security | P4 |
| `RF-RES-001` | Monitor CPU, RAM, disk (and GPU/VRAM when present) during execution and enforce configured soft/hard resource limits. | P0 | MVP | `RF-EXEC-001` | Run exceeding memory/time limit is cleanly terminated and marked `RESOURCE_LIMIT_EXCEEDED`. | Integration | P4 |
| `RF-EXEC-002` | Support remote/GPU execution backend adapter for heavy deep learning and LLM fine-tuning jobs. | P2 | ADV | `RF-EXEC-001` | Contract tests pass against mock remote worker interface. | Contract | P5/P11 |

### 2.5 Experimentation, Debugging & Optimization (`EXP`, `DBG`, `OPT`)

| ID | Description | Priority | Scope | Deps | Measurable Acceptance Criteria | Validation | Phase |
|---|---|---|---|---|---|---|---|
| `RF-EXP-001` | Track experiments, runs, configs, random seeds, hyperparameters, raw metrics (Parquet), artifacts (SHA-256), and status (including failed/aborted runs). | P0 | MVP | `RF-CORE-001` | All run records persist across restarts; failed runs remain queryable and cannot be silently purged. | Integration | P5 |
| `RF-EXP-002` | Support multi-seed experimentation, cross-validation, and baseline-vs-treatment comparison tables. | P0 | MVP | `RF-EXP-001` | Runs execute across `n >= 3` seeds with deterministic seed assignment and aggregated stats. | E2E | P5 |
| `RF-DBG-001` | Capture failure logs/tracebacks, classify failure categories deterministically (rule-based baseline), and propose bounded repair patches subject to re-validation. | P1 | ADV | `RF-EXEC-001`, `RF-CODE-002` | Synthetic syntax/import/OOM/shape errors classified accurately; repairs capped at `max_repair_attempts`. | Unit, Integration | P6 |
| `RF-OPT-001` | Integrate hyperparameter optimization (e.g., Optuna with SQLite storage) respecting trial/time/compute budgets. | P2 | ADV | `RF-EXP-001`, `RF-RES-001` | HPO study respects `n_trials` and wall-clock budget and logs all trials including pruned ones. | Integration | P6 |

### 2.6 Evaluation, Verification & Reporting (`EVAL`, `VER`, `REP`, `REPRO`)

| ID | Description | Priority | Scope | Deps | Measurable Acceptance Criteria | Validation | Phase |
|---|---|---|---|---|---|---|---|
| `RF-EVAL-001` | Compute deterministic statistical comparisons (paired t-test / Wilcoxon, bootstrap 95% CI, effect size, Holm–Bonferroni correction, calibration metrics e.g. ECE/Brier). | P0 | MVP | `RF-EXP-002` | Matches reference SciPy/Statsmodels values within `1e-6` on known synthetic fixtures. | Unit | P7 |
| `RF-VER-001` | Verify claims against experiment metrics and verified citations, assigning epistemic status tags (`OBSERVED`, `LITERATURE_VERIFIED`, `VERIFIED_CONCLUSION`, `UNVERIFIED`, `CONTRADICTED`). | P0 | MVP | `RF-CIT-001`, `RF-EVAL-001` | Deliberately falsified metric/citation claims are rejected or flagged `CONTRADICTED`/`UNVERIFIED`. | Unit, Integration | P7 |
| `RF-REP-001` | Generate Markdown/JSON scientific reports with programmatically injected tables, plots, citations, epistemic tags, and failed-run appendix. | P0 | MVP | `RF-VER-001` | Zero discrepancy between report table numbers and raw Parquet experiment metrics (automated diff = 0). | E2E | P7 |
| `RF-REPRO-001` | Emit `repro_manifest.json` containing Git SHA, Python/OS/hardware metadata, lockfile hash, dataset hashes, seeds, configs, and artifact SHA-256 checksums. | P0 | MVP | `RF-EXP-001` | Automated `verify` command detects single-bit corruption in any tracked artifact checksum. | Integration | P8 |

### 2.7 Research Memory, Training Data & Custom Models (`MEM`, `DATA`, `ML`, `REG`, `LEARN`)

| ID | Description | Priority | Scope | Deps | Measurable Acceptance Criteria | Validation | Phase |
|---|---|---|---|---|---|---|---|
| `RF-MEM-001` | Store operational research history and reusable context separately from supervised training datasets. | P1 | ADV | `RF-EXP-001` | Separate DB schemas/paths verified; memory records cannot enter training export without promotion gate. | Integration | P8 |
| `RF-DATA-001` | Collect provenance-tagged, secret-redacted training records into versioned Parquet datasets with deduplication, split quarantine, and leakage detection. | P1 | ADV | `RF-MEM-001` | Automated leakage detector flags 100% of injected train/test overlaps; `SYNTHETIC_DRAFT` excluded from gold labels. | Unit, Security | P9 |
| `RF-ML-001` | Support offline training, evaluation, and baseline comparison for Router, Verifier, Experiment Predictor, Debugger, and Scientific Embeddings. | P2 | ADV | `RF-DATA-001` | Each trainer runs smoke test on CPU and emits standardized evaluation JSON vs. baseline. | Benchmark, Unit | P10 |
| `RF-ML-002` | Support parameter-efficient fine-tuning (LoRA/QLoRA) of small open-weight scientific LLMs on GPU-capable backends with full dataset/config lineage. | P2 | ADV | `RF-DATA-001`, `RF-EXEC-002` | Config & data pipeline validated locally; training executes on GPU backend with reproducible manifest. | Integration | P11 |
| `RF-REG-001` | Maintain a Model Registry tracking model lineage (`PRETRAINED`, `CUSTOM_TRAINED`, `FINE_TUNED`), checksums, eval metrics, approval status, and rollback pointers. | P1 | ADV | `RF-ML-001` | Promotion blocked if baseline gate fails or human approval missing; rollback restores prior version in <1 s. | Unit, Integration | P10–P12 |
| `RF-LEARN-001` | Integrate promoted custom models behind feature flags with fallback to deterministic/pretrained baseline and shadow-mode monitoring. | P2 | ADV | `RF-REG-001` | Forced model failure cleanly falls back to baseline with warning event logged. | Integration | P12 |

### 2.8 API & Web Application (`API`, `WEB`)

| ID | Description | Priority | Scope | Deps | Measurable Acceptance Criteria | Validation | Phase |
|---|---|---|---|---|---|---|---|
| `RF-API-001` | Expose FastAPI REST + SSE endpoints for workflows, literature, experiments, artifacts, registry, verification, and approvals. | P2 | ADV | `RF-EXP-001`, `RF-AGT-001` | OpenAPI spec generated cleanly; all endpoints pass auth/validation contract tests. | Contract, Integration | P13 |
| `RF-WEB-001` | Build React + TypeScript + Vite dashboard (not Streamlit) visualizing workflows, literature, metrics, reports, approvals, and model registry. | P2 | ADV | `RF-API-001` | Builds cleanly with zero TS errors; critical user journeys pass Playwright E2E tests. | E2E | P13 |

## 3. Non-Functional Requirements

| ID | Category | Description | Priority | Scope | Measurable Acceptance Criteria | Phase |
|---|---|---|---|---|---|---|
| `RF-NFR-001` | **Performance (CPU)** | Core CLI startup and local metadata queries remain responsive on i5-1240P CPU. | P0 | MVP | CLI `--help` < 1.5 s; SQLite query (<10k rows) < 200 ms p95. | P1 |
| `RF-NFR-002` | **Resource Safety** | Local core platform (excluding optional LLM/DL runtimes) fits comfortably inside low RAM environments. | P0 | MVP | Idle memory footprint < 300 MB; Resource Manager enforces configurable RAM/disk caps. | P1–P4 |
| `RF-NFR-003` | **Security** | Least-privilege execution, secret redaction, no silent host execution of untrusted code, safe serialization (`safetensors`/JSON/Parquet over untrusted `pickle`). | P0 | MVP | Static scan (`bandit`/AST) + security test suite report zero critical unresolved findings. | P1–P4 |
| `RF-NFR-004` | **Privacy & Local-First** | No telemetry or research data leaves the host unless an external API/cloud provider is explicitly enabled and approved. | P0 | MVP | Offline test mode performs zero outbound network requests. | P1–P3 |
| `RF-NFR-005` | **Cost Control** | Enforce hard token/dollar/time budgets on optional cloud LLM APIs and remote GPU jobs. | P1 | MVP | Budget exhaustion halts further billable calls cleanly with partial state preserved. | P3 |
| `RF-NFR-006` | **Reproducibility** | Re-running a deterministic MVP experiment with identical seed/config reproduces metrics within tolerance. | P0 | MVP | Absolute metric delta ≤ `1e-6` (CPU deterministic ops) on repeated runs. | P5–P8 |
| `RF-NFR-007` | **Maintainability & Typing** | Clean modular monolith boundaries, strict typing (`mypy`), lint (`ruff`), ≥80% unit coverage on core engine. | P0 | MVP | CI passes `ruff`, `mypy`, `pytest` with zero errors. | P1+ |
| `RF-NFR-008` | **Extensibility** | Adding a new LLM provider, execution backend, or literature connector requires no edits to core workflow engine. | P1 | ADV | Demonstrated via plugin/adapter registration tests. | P2–P5 |
| `RF-NFR-009` | **Reliability / Error Handling** | Transient API/network failures retry with exponential backoff; corrupt/partial runs transition to explicit terminal failure states with diagnostics. | P0 | MVP | Fault-injection tests leave DB consistent with no orphaned locks. | P1–P4 |
| `RF-NFR-010` | **Data Integrity** | Content-addressed artifact storage verifies SHA-256 on read/verify; SQLite runs with foreign keys and WAL mode enabled (outside OneDrive). | P0 | MVP | Tamper test reliably fails checksum validation. | P1–P8 |
| `RF-NFR-011` | **Licensing Compliance** | All bundled dependencies, datasets, and pretrained models record license identifiers compatible with open-source distribution. | P1 | MVP | License inventory audit completed prior to release; zero unreviewed AGPL/proprietary core deps. | P1, P16 |
| `RF-NFR-012` | **Usability / Transparency** | Every report and CLI summary visually distinguishes `OBSERVED`, `PREDICTED`, `HYPOTHESIS`, and `UNVERIFIED` items. | P0 | MVP | Verified via snapshot/assertion tests on generated reports. | P7 |

## 4. MVP vs. Advanced Boundary Summary

- **MVP (`P0`):** CLI, isolated `uv` env, core schemas/config/logging/storage, OpenAlex/arXiv retrieval + citation verification, mock/optional LLM adapter, Tool Registry, bounded workflow runner with HITL gate, vetted template + static-validated execution with timeouts/limits, SQLite/Parquet experiment tracking, deterministic multi-seed statistical evaluation, claim verification, Markdown report with injected numbers, and `repro_manifest.json` verification.
- **Advanced (`P1–P3`):** Full PDF parsing + Qdrant semantic search + NetworkX KG, full multi-agent orchestration with Docker/WSL2 hardened sandbox, automated debugging/repair loops, Optuna HPO, Research Memory + Training Data Engine, Custom ML/DL model training (Router, Verifier, Predictor, Debugger, Embeddings), GPU-offloaded LLM fine-tuning, Model Registry promotion/shadow mode, FastAPI + React/TS web dashboard.
