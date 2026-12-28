# Contributing to ResearchForge AI

## Architecture Boundaries

Maintain strict downward imports (enforced by `tests/unit/test_import_boundaries.py`):

- `core` may import only `core` and `security`.
- `security` may import only `core` and `security`.
- `storage` may import `core`, `security`, and `storage`.
- `cli` is a thin presentation/composition layer.

## Development Workflow

1. Use `uv sync --dev` inside an isolated virtual environment (do not install into global Python).
2. Keep PRs small, typed (`mypy --strict`), and formatted with `ruff`.
3. Add deterministic unit/integration/security tests requiring zero network, GPU, or paid APIs.
4. Run all local checks before committing:
   ```bash
   uv run ruff check .
   uv run ruff format --check .
   uv run mypy src
   uv run pytest
   ```
5. Never commit secrets, `.env` files, or local runtime SQLite/artifact data.
6. Contributions are accepted under the Apache-2.0 license.
