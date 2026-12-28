# Phase 1 Implementation Plan (WP1.1)

## 1. Objectives
Deliver a tested, typed, linted, local-first core foundation and functional `researchforge` CLI without introducing heavy ML/LLM/container dependencies or out-of-scope features.

## 2. Package Layout (Implemented Modules Only)

```text
src/researchforge/
├── __init__.py          # Package version metadata
├── core/
│   ├── __init__.py
│   ├── config.py        # Typed Pydantic Settings + TOML/env/CLI precedence + redaction
│   ├── contracts.py     # Shared enums (EpistemicStatus, ProvenanceCategory, etc.) & Protocols
│   ├── errors.py        # Domain exception hierarchy
│   ├── events.py        # Synchronous typed EventBus + correlation/causation IDs
│   ├── logging.py       # Structured JSON app logger + separate redacted audit logger
│   ├── models.py        # Validated Pydantic v2 domain models
│   ├── provenance.py    # Training-data provenance & explicit eligibility checker
│   └── workflow.py      # Deterministic WorkflowState machine & transition history
├── security/
│   ├── __init__.py
│   ├── paths.py         # Canonical path validator & Windows/traversal/symlink guards
│   └── redaction.py     # Secret & token redaction utilities
├── storage/
│   ├── __init__.py
│   ├── artifacts.py     # Streaming SHA-256 content-addressed artifact store
│   ├── database.py      # SQLAlchemy 2.x SQLite engine (WAL, FK ON, migrations, repos)
│   └── schema.py        # ORM table definitions
└── cli/
    ├── __init__.py
    └── main.py          # Typer + Rich CLI (`researchforge`)
```

## 3. Execution Order
1. Gate 1: Audit (`phase0_consistency_audit.md`) and environment revalidation.
2. Gate 2: Initialize Git repo, Apache-2.0 `LICENSE`, `pyproject.toml`, `uv` venv + `uv.lock`, `core/`, `security/`, `storage/`.
3. Gate 3–4: Finalize SQLite, CAS, provenance, logging, audit, and `cli/main.py`.
4. Gate 5: Unit, integration, security, CLI, and import-boundary tests; run `ruff`, `format`, `mypy`, `pytest` with coverage; add GitHub Actions CI YAML.
5. Gate 6: `README.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`, `ROADMAP.md`, live CLI demonstration, and all 18 `docs/phase1/` reports.

## 4. Verification Targets
- Zero global Python modifications; isolated `.venv` managed by `uv` (`uv.lock` committed).
- `uv run ruff check .` → 0 errors.
- `uv run ruff format --check .` → 0 formatting issues.
- `uv run mypy src` → 0 errors.
- `uv run pytest` → 100% pass, ≥85% coverage of `src/researchforge`.
- Live CLI demo captured verbatim.
