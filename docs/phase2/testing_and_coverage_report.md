# Testing and Coverage Report (WP2.30)

All checks executed locally inside the isolated `uv` `.venv`. GitHub Actions CI (`.github/workflows/ci.yml`) is configured only — not remotely executed.

| Check | Result |
|---|---|
| `uv run ruff check .` | `All checks passed!` (exit `0`) |
| `uv run ruff format --check .` | `97 files already formatted` (exit `0`) |
| `uv run mypy src` | `Success: no issues found in 38 source files` (exit `0`) |
| `uv run pytest` | **`53 passed, 1 skipped` in `19.22s`** (exit `0`) |
| Total Branch + Line Coverage | **`85.12%`** (meets `>= 85.0%` gate) |

Skipped test: `tests/security/test_security.py::test_symlink_escape_rejected` (unprivileged symlink creation denied on Windows).
