# Repository Structure (Phase 1)

```text
ResearchForge-AI/
├── .github/workflows/ci.yml
├── configs/default.toml
├── docs/
│   ├── phase0/                  # Preserved Phase 0 deliverables (26 docs + 12 diagrams)
│   └── phase1/                  # Phase 1 audit, plans, references, validation reports
├── src/researchforge/
│   ├── __init__.py
│   ├── core/                    # Config, contracts, errors, events, logging, models, provenance, workflow
│   ├── security/                # Canonical path validation and secret redaction
│   ├── storage/                 # SQLAlchemy SQLite metadata store and SHA-256 CAS store
│   └── cli/                     # Typer + Rich CLI (`researchforge`)
├── tests/
│   ├── unit/                    # Core unit tests + import-boundary test
│   ├── integration/             # SQLite, CAS, E2E persistence, and CLI tests
│   └── security/                # Path traversal, redaction, and provenance tests
├── .env.example
├── .gitignore
├── CHANGELOG.md
├── CONTRIBUTING.md
├── LICENSE
├── README.md
├── ROADMAP.md
├── SECURITY.md
├── pyproject.toml
└── uv.lock
```

No empty placeholder packages were created for future phases.
