# Testing and Coverage Report (WP1.16 / WP1.17)

All checks below were executed **locally** inside the isolated `uv` `.venv`. GitHub Actions CI (`.github/workflows/ci.yml`) is **configured only** — it has not been executed because no remote repository or push is authorized.

## Quality Gate Results
| Command | Result |
|---|---|
| `uv run ruff check .` | `All checks passed!` (exit `0`) |
| `uv run ruff format --check .` | `67 files already formatted` (exit `0`) |
| `uv run mypy src` | `Success: no issues found in 19 source files` (exit `0`) |
| `uv run pytest` | **`27 passed, 1 skipped` in `8.07s`** (exit `0`) |
| Branch + Line Coverage | **`89.98%`** (threshold `>= 85.0%` passed) |

*Skipped test:* `tests/security/test_security.py::test_symlink_escape_rejected` — skipped because unprivileged symlink creation is denied by Windows on this host.

## Module Coverage Summary
| Module | Cover |
|---|---|
| `core/__init__.py`, `contracts.py`, `errors.py`, `workflow.py` | `100%` |
| `core/models.py` | `99%` |
| `security/redaction.py` | `96%` |
| `core/config.py`, `core/provenance.py` | `94%` |
| `core/events.py` | `93%` |
| `storage/artifacts.py` | `92%` |
| `storage/schema.py` | `100%` |
| `storage/database.py` | `88%` |
| `security/paths.py` | `86%` |
| `core/logging.py` | `85%` |
| `cli/main.py` | `71%` (human-formatted table/error branches less exercised than `--json` paths) |
| **TOTAL** | **`90%` (`89.98%`)** |
