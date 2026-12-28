# ResearchForge AI

**Full Title:** ResearchForge AI — A Learning-Enhanced Autonomous Scientific Research and Experimentation Platform  
**Status:** Phase 3 Complete (Core + Literature + LLM Layer, Tool Registry & Bounded Multi-Agent Orchestration) — *Pre-Alpha (`v0.1.0`)*  
**License:** Apache-2.0 (see [LICENSE](LICENSE))

---

## Implemented in Phase 1

- **Isolated `uv` package** (`src/researchforge/`) targeting Python 3.12 with zero heavy ML/LLM/container dependencies.
- **Configuration (`core/config.py`)**: Typed Pydantic Settings with precedence `defaults < TOML file < RF_* env vars < CLI overrides`, secret redaction, and OS-appropriate runtime directories outside OneDrive (`%LOCALAPPDATA%\ResearchForgeAI` on Windows).
- **Domain & Integrity Contracts (`core/contracts.py`, `core/models.py`)**: Immutable Pydantic v2 models with semver `schema_version`, UTC timestamps, epistemic status taxonomy (`OBSERVED`, `LITERATURE_VERIFIED`, `PREDICTED`, `HYPOTHESIS`, `SUGGESTION`, `VERIFIED_CONCLUSION`, `UNVERIFIED`, `CONTRADICTED`), approval contracts, and experiment/model reference contracts.
- **Workflow Lifecycle (`core/workflow.py`)**: Deterministic state machine enforcing legal transitions and immutable terminal states.
- **Event Infrastructure (`core/events.py`)**: Lightweight synchronous in-process `EventBus` with correlation/causation IDs and explicit subscriber error reporting. *(Not durable or distributed.)*
- **Operational Storage (`storage/database.py`, `storage/schema.py`)**: SQLAlchemy 2.x SQLite database with foreign keys enabled, WAL mode, schema version tracking, and rollback handling.
- **Content-Addressed Artifacts (`storage/artifacts.py`)**: Streaming SHA-256 ingestion, atomic temp-file replacement, deduplication, and integrity verification.
- **Training Provenance Foundation (`core/provenance.py`)**: Explicit eligibility evaluation; `SYNTHETIC_DRAFT` records can never become gold supervised training labels.
- **Security & Audit (`security/`, `core/logging.py`)**: Canonical path traversal guards, secret/token redaction, rotating structured JSON logs, and separate append-only redacted JSONL audit logs.
- **CLI (`researchforge`)**: Idempotent `init`, `status`, `verify-env`, `config show`, `project create/list/show`, and `artifact add/list/verify`.

## Not Yet Implemented (Planned in Later Phases)

- Literature retrieval, citation resolution, PDF parsing, Qdrant, knowledge graph (Phase 2).
- LLM providers, tool registry, multi-agent orchestration (Phase 3).
- Code generation, static validation, Docker/WSL2 sandboxed execution (Phase 4).
- Experiment execution, metrics tracking, debugging, Optuna HPO (Phases 5–6).
- Statistical evaluation, claim verification, scientific reporting, reproducibility manifests (Phases 7–8).
- Training data pipeline, custom model training, LLM fine-tuning, Model Registry promotion (Phases 9–12).
- FastAPI gateway & React/TypeScript/Vite web dashboard (Phase 13).

## Security Limitations

- Application-level path validation is defense-in-depth, **not** an OS sandbox.
- Local JSONL audit logs are append-only and redacted, **not** cryptographically tamper-proof.
- Arbitrary generated-code execution is disabled and blocked by configuration (`allow_untrusted_execution=false`).

## Quickstart

```bash
uv sync --dev
uv run researchforge --help
uv run researchforge init
uv run researchforge verify-env
uv run researchforge status
uv run researchforge config show
```

### Runtime Directory Environment Variables

- `RF_DATA_DIR` — SQLite DB and core data root (default: OS user data dir outside OneDrive)
- `RF_CACHE_DIR` — cache root
- `RF_LOG_DIR` — structured JSON and audit log root
- `RF_ARTIFACT_DIR` — SHA-256 content-addressed artifact root (defaults to `$RF_DATA_DIR/artifacts`)
- `RF_CONFIG_DIR` — user configuration root

## Development & Quality Checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
```
