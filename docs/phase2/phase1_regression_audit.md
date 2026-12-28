# Phase 1 Regression Audit (WP2.1)

## 1. Reproduced Environment & Resources
- **RAM:** `15.73 GB` total, **`4.50 GB` free** at Phase 2 start (improved from `1.35 GB` in Phase 1, still constrained for transformer/LLM inference).
- **Disk (`C:`):** `474.72 GB` total, `118.58 GB` free.
- **SQLite:** `3.45.3` with **`FTS5: AVAILABLE`** verified directly via Python `sqlite3`.
- **Git status:** Untracked Phase 0/1 files on local branch `main` (no remote configured, no commits fabricated).

## 2. Reproduced Phase 1 Baseline Checks
| Command | Result |
|---|---|
| `uv run ruff check .` | `All checks passed!` (exit `0`) |
| `uv run ruff format --check .` | `71 files already formatted` (exit `0`) |
| `uv run mypy src` | `Success: no issues found in 19 source files` (exit `0`) |
| `uv run pytest` | `27 passed, 1 skipped` in `4.26s` (exit `0`), **89.98% total coverage** |

The single skipped test remains `tests/security/test_security.py::test_symlink_escape_rejected` due to unprivileged symlink creation restrictions on Windows.

## 3. Corrective Actions Applied (WP2.2)
- **`LICENSE`:** Replaced abbreviated header with the full verbatim official Apache License, Version 2.0 text (`11,403` bytes from `apache.org`), retaining an explicit unresolved copyright-holder placeholder rather than inventing ownership.
- **Runtime Isolation:** Repo kept inside OneDrive (no unapproved relocation). All new literature caches, PDFs, SQLite tables, search indexes, and graph exports default to `%LOCALAPPDATA%\ResearchForgeAI` outside OneDrive.
- **Resource Limits:** Added `LiteratureResourceLimits` config defaults (HTTP timeout, concurrency, max PDF download size, max pages, chunk batch size, cache limits).
