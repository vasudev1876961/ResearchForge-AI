# ResearchForge AI — Testing & Quality Assurance Strategy (WP0.11)

## 1. Test Pyramid & Coverage Scope

| Layer | Scope | Dependencies | CI Trigger |
|---|---|---|---|
| **Unit Tests** | Domain DTOs, config precedence, redaction, AST checks, stats math, hashing, state machine transitions | Zero network, zero GPU, zero paid APIs | Every commit / PR |
| **Contract Tests** | All `Protocol` interfaces (`LLMProvider`, `ExecutionBackend`, `LiteratureConnector`, `ModelRegistry`, etc.) | Deterministic mocks & fixtures | Every commit / PR |
| **Integration Tests** | SQLite/CAS persistence, Parquet metrics, OpenAlex/arXiv mocked HTTP (429/retry), bounded workflow runs, approval gates | Local temp dir (`tmp_path`), mocked HTTP | Every commit / PR |
| **Security & Sandbox Tests** | Path traversal, banned AST imports, env secret leakage, redaction, tamper detection, untrusted `pickle` rejection | Static & subprocess fixtures (Docker suite once Phase 4 Docker ready) | Every PR |
| **Model Smoke & Validation Tests** | Trainer pipeline shapes, baseline comparison JSON, leakage detector, rollback pointer | Tiny synthetic fixtures on CPU (< 10 s) | PR touching ML/data |
| **End-to-End (E2E) Tests** | Full 10-step MVP CLI workflow using offline mock LLM + cached literature fixture; Playwright Web UI tests (Phase 13) | Local CPU (< 2 min) | Main branch / release |
| **Performance Benchmarks** | CLI startup, SQLite query latency, retrieval speed, memory ceiling | Local host / dedicated runner | Periodic / release |

## 2. Testing Nondeterministic LLM Behavior Without Paid APIs

1. **Recorded / Deterministic `MockLLMProvider`:** Every unit, contract, and CI E2E test runs against seeded JSON responses matching real Pydantic schemas.
2. **Schema-Contract Fuzzing:** Feed malformed, truncated, and extra-field JSON responses to verify retry, schema rejection, and safe terminal fallback.
3. **Optional Live Smoke Suite (`@pytest.mark.live_llm`):** Excluded from default CI; run manually when validating Ollama or cloud provider adapters under strict token budgets.
4. **Statistical Assertions on Numeric Pipelines:** Test SciPy/Statsmodels wrappers and report number injection deterministically with exact reference arrays (`abs(diff) <= 1e-6`).

## 3. Code Quality & CI Gates (GitHub Actions in Phase 1+)

Every PR targeting `main` must pass:
1. `ruff check .` and `ruff format --check .`
2. `mypy src/` (strict typing on `core` and contracts)
3. `pytest -m "not live_llm and not gpu and not docker"` with ≥80% coverage target on `core`
4. Dependency & security check (`pip-audit` / `bandit` once added in Phase 1/4)
5. Import-boundary test verifying forbidden cross-layer imports do not exist.

## 4. Failure Injection Testing

Explicitly test:
- API HTTP 429 / 503 / timeout handling and backoff.
- Infinite agent loop detection (`max_steps`, repeated `(state, error_hash)`).
- Mid-run process kill and partial artifact preservation.
- Corrupted byte in artifact triggering `repro_manifest.json` verification failure.
- Injected train/test duplicate triggering leakage detector error.
