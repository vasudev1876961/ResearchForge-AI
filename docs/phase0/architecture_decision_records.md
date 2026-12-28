# ResearchForge AI — Architecture Decision Records (ADRs)

## ADR-001: Modular Monolith Over Microservices for Initial Architecture
- **Status:** Accepted (Phase 0)
- **Context:** ResearchForge AI has 30 conceptual modules, but is a solo/small-team, local-first project running on a 15.73 GB RAM laptop without Docker installed.
- **Decision:** Build a single Python package (`researchforge`) structured as a **modular monolith** with strict subpackage boundaries, Protocol/ABC contracts, and an internal event bus.
- **Consequences:** Low operational overhead, fast local debugging, simpler transactions and refactoring.
- **Revisit / Service-Split Triggers:** Extract a component into a separate service only when: (a) untrusted execution requires process/container isolation, (b) heavy GPU training runs on a remote worker, (c) multi-user concurrent writes exceed SQLite limits, or (d) an independent team owns a component with distinct release cadence.

## ADR-002: Local-First Storage with SQLite + Parquet + Content-Addressed Artifacts
- **Status:** Accepted (Phase 0)
- **Context:** Running PostgreSQL, Redis, MinIO, and Neo4j locally consumes excessive RAM and setup complexity on developer laptops.
- **Decision:** Use SQLite (via SQLAlchemy 2.x) for metadata/state, Parquet for tabular datasets/metrics/training records, and a content-addressed local directory (`sha256` keys) for immutable artifacts.
- **Consequences:** Zero external database daemons required; simple backup and reproducibility snapshots. PostgreSQL remains an optional future adapter.

## ADR-003: Provider-Independent LLM Adapter with Deterministic Mock First
- **Status:** Accepted (Phase 0)
- **Context:** Tests must run deterministically without paid APIs, while production workflows may use local Ollama (small quantized models) or cloud APIs.
- **Decision:** Define a strict `LLMProvider` protocol supporting `mock`, `ollama`, and pluggable cloud adapters, with structured-output validation and token/cost budget tracking.
- **Consequences:** Zero API cost in CI; easy provider switching; clean baseline comparisons.

## ADR-004: Hybrid Deterministic-First + Agentic Architecture
- **Status:** Accepted (Phase 0)
- **Context:** Using LLMs for arithmetic, hashing, static analysis, statistical tests, or schema validation wastes tokens and introduces hallucinations.
- **Decision:** Reserve LLM-backed agents for reasoning, synthesis, planning, and code drafting. Use deterministic tools for retrieval parsing, citation matching, static checks, execution, statistics, checksums, and report number injection.
- **Consequences:** Higher reliability, lower latency/cost, and verifiable scientific outputs.

## ADR-005: Separate Research Memory from Supervised Training Data
- **Status:** Accepted (Phase 0)
- **Context:** Storing unverified LLM outputs in memory and feeding them straight back into model training causes model collapse, poisoning, and evaluation contamination.
- **Decision:** Enforce separate schemas, storage paths, and promotion gates between Research Memory (operational context) and the Training Data Engine (curated, provenance-tagged, deduplicated datasets).
- **Consequences:** Prevents self-reinforcing errors and protects held-out benchmarks.

## ADR-006: Offline Baseline-Gated Model Promotion (No Automatic Online Updates)
- **Status:** Accepted (Phase 0)
- **Context:** Custom models (Router, Verifier, Predictor, Debugger, Embeddings, Scientific LLM) may regress silently if auto-updated online.
- **Decision:** All custom models must be trained offline, evaluated against deterministic and pretrained baselines on quarantined test sets, registered with full lineage, and promoted only after passing explicit acceptance gates and human approval. Instant rollback must remain supported.
- **Consequences:** Slower adaptation, but dramatically higher scientific trust and stability.

## ADR-007: CPU-First Execution with Pluggable Remote/GPU Backends
- **Status:** Accepted (Phase 0)
- **Context:** Inspected host has Intel Core i5-1240P CPU, integrated Iris Xe graphics, and zero CUDA VRAM.
- **Decision:** Require all core workflows, unit tests, and the MVP benchmark to run on CPU. Abstract execution behind an `ExecutionBackend` interface supporting local restricted subprocess (trusted/dev only), Docker/WSL2 hardened containers (Phase 4), and future remote GPU workers (Phase 5/11).
- **Consequences:** Immediate productivity on local hardware without blocking future GPU-intensive CV/LLM experiments.

## ADR-008: Strict Untrusted Code Execution Policy (No Silent Host Execution)
- **Status:** Accepted (Phase 0)
- **Context:** Generated code is untrusted input capable of filesystem destruction, secret exfiltration, or resource exhaustion. Docker is not currently installed.
- **Decision:** Untrusted generated code **must not** execute directly on the host without explicit isolation or explicit human approval (with visible warning). Production autonomous execution requires hardened container isolation (non-root, read-only rootfs, dropped capabilities, network off by default, CPU/RAM/time limits).
- **Consequences:** Blocks autonomous execution of arbitrary LLM code until Docker/WSL2 isolation is provisioned in Phase 4, keeping the host safe.

## ADR-009: Epistemic Labeling & Programmatic Number Injection in Reports
- **Status:** Accepted (Phase 0)
- **Context:** LLMs hallucinate citations, p-values, and metrics when writing prose reports.
- **Decision:** Every claim in reports/memory carries an epistemic status tag (`OBSERVED`, `LITERATURE_VERIFIED`, `PREDICTED`, `HYPOTHESIS`, `SUGGESTION`, `VERIFIED_CONCLUSION`, `UNVERIFIED`, `CONTRADICTED`). Report numbers are injected programmatically from persisted artifacts via structured templates—never free-typed by LLMs.
- **Consequences:** Guarantees numerical consistency and auditability.

## ADR-010: Isolated `uv` Environment & External Data Root (OneDrive Avoidance)
- **Status:** Accepted (Phase 0)
- **Context:** Global Python 3.12 contains conflicting versions (`torchaudio 2.11.0` vs. `torch 2.2.2`; `sentence-transformers 5.1.2` vs. `transformers 4.38.2`), and the workspace sits inside OneDrive.
- **Decision:** Manage dependencies with `uv` + locked `uv.lock` using optional extras (`dl`, `llm`, `finetune`, `web`). Configure `RF_DATA_DIR` to point outside OneDrive by default for SQLite, Qdrant, datasets, and artifacts.
- **Consequences:** Eliminates version drift and OneDrive file-locking failures.

## ADR-011: Early End-to-End Vertical Slice (MVP) Before Full Feature Matrix
- **Status:** Accepted (Phase 0)
- **Context:** Waiting until Phase 13–14 to see the first end-to-end run increases integration risk.
- **Decision:** Reorder/prioritize a narrow, CPU-executable vertical slice (CLI → Literature → Plan → Validate → Execute → Metrics → Verify → Report → Repro Manifest) as the primary milestone across Phases 1–4/7 before scaling to full multi-agent orchestration, web UI, and custom model training.
- **Consequences:** Earlier validation of core contracts and faster feedback loops.

## ADR-012: Open-Source License Selection (Pending Human Approval)
- **Status:** Accepted (Apache-2.0 text installed in Phase 2; copyright holder placeholder pending confirmation)
- **Context:** Project is a long-term open-source platform; Apache-2.0 provides explicit patent grant protection alongside permissive use, whereas MIT is simpler.
- **Decision:** Adopt **Apache-2.0** (full official text installed in `LICENSE`).
- **Consequences:** Copyright holder name must be confirmed prior to public release.

## ADR-013: Custom Deterministic Orchestrator Over LangGraph for Phase 3
- **Status:** Accepted (Phase 3)
- **Context:** Phase 3 requires bounded multi-agent research planning, checkpointing, hash-bound human approvals, and strict zero-bloat local execution on a `3.31 GB` free RAM laptop.
- **Decision:** Implement a lightweight custom deterministic `ResearchOrchestrator` directly atop the existing Phase 1 `WorkflowState` and SQLite v3.0.0 checkpoint store instead of adding LangGraph.
- **Consequences:** Zero extra dependencies, zero incompatible second state machine, trivial deterministic offline testing, exact SHA-256 checkpoint tamper detection, and simple future replacement/wrapping if branching graph orchestration becomes necessary.

## ADR-014: Docker Engine in WSL2 Over Docker Desktop (Pending Approval)
- **Status:** Proposed (Phase 4)
- **Context:** Host is Windows 11 Home with `3.82 GB` free RAM, WSL2 Ubuntu stopped/installed, and neither Docker nor Podman installed.
- **Decision:** Target hardened **Docker Engine inside WSL2 Ubuntu** (not Docker Desktop) with `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, `--user=65534:65534`, `--network=none`, `--ipc=none`, `--pids-limit`, `--memory`/`--cpus`, and `noexec` tmpfs. Keep **real execution disabled** (`EXECUTION DISABLED - INFRASTRUCTURE PENDING`) until explicitly approved, installed, and smoke-tested.
- **Consequences:** Zero host-native fallback for untrusted generated code; full offline development continues via `MockExecutionBackend` and `DockerExecutionBackend.build_run_command()`.
