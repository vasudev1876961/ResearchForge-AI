# Corrective Actions Report (WP2.2)

- **Apache-2.0 `LICENSE`:** Replaced abbreviated header with the complete verbatim official Apache License, Version 2.0 text fetched from `https://www.apache.org/licenses/LICENSE-2.0.txt` (`11,403` bytes). Copyright holder remains explicitly marked `[UNRESOLVED — Confirm legal copyright holder before public release]`.
- **Runtime Storage Outside OneDrive:** Repository remains in place (no unauthorized relocation). All SQLite DBs, downloaded PDFs, caches, logs, and FTS5 indexes default to `%LOCALAPPDATA%\ResearchForgeAI` outside OneDrive.
- **Resource Constraints:** `LiteratureResourceLimits` enforces HTTP timeouts (`20s`), retries (`<=3`), max PDF bytes (`25 MiB`), max JSON bytes (`10 MiB`), max PDF pages (`150`), and minimum RAM guard config (`2048 MB`).
- **Windows Symlink Limitation:** Documented; Linux CI matrix job (`ubuntu-latest`) configured in `.github/workflows/ci.yml` (not yet remotely executed).
