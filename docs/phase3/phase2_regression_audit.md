# Phase 2 Regression Audit (WP3.1)

Reproduced prior to Phase 3 implementation:
- **Resources:** `15.73 GB` RAM (**`3.31 GB` free**), `117.77 GB` free disk, no GPU/CUDA, no Docker, no Ollama.
- **Checks:** `ruff check .` (`0`), `ruff format --check .` (`0`, 120 files), `mypy src` (`0`, 38 files), `pytest` (**`53 passed, 1 skipped` in `6.47s`**).
- **Corrective Actions:** Added domain-aware `StructuredLiteratureQuery` (`query_builder.py`) to disambiguate terms like `muon`/`soap`/`transformer`; added IPv4-mapped IPv6 SSRF guard & `trust_env=False` default in `SafeHttpClient`; added deterministic IR evaluation metrics (`evaluation.py`).
