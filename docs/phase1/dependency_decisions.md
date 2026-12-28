# Dependency Decisions (WP1.4)

All Phase 1 dependencies are isolated in a `uv`-managed `.venv` pinned via `uv.lock`. Global Python 3.12 site-packages were **not** modified.

## Runtime Dependencies
| Package | Constraint | Rationale |
|---|---|---|
| `pydantic` | `>=2.9.0,<3.0.0` | Strict domain model validation, JSON schema/round-trip |
| `pydantic-settings` | `>=2.6.0,<3.0.0` | Typed settings convention alongside Pydantic v2 |
| `sqlalchemy` | `>=2.0.35,<3.0.0` | Typed ORM/Core for SQLite now, PostgreSQL-compatible later |
| `typer` | `>=0.12.5,<1.0.0` | Ergonomic typed CLI |
| `rich` | `>=13.9.0,<15.0.0` | Readable CLI tables and status output |
| `platformdirs` | `>=4.3.0,<5.0.0` | OS-appropriate runtime directories outside OneDrive |

*Logging uses stdlib `logging` with a custom `JsonLogFormatter` to avoid unnecessary runtime dependencies.*

## Development Dependencies
- `pytest>=8.3.0,<10.0.0`
- `pytest-cov>=6.0.0,<8.0.0`
- `ruff>=0.8.0,<1.0.0`
- `mypy>=1.13.0,<3.0.0`

## Deliberately Excluded (Future Phases Only)
PyTorch, Transformers, LangGraph, Ollama, Qdrant, MLflow, Optuna, frontend Node deps, Docker, and CUDA/GPU packages.
