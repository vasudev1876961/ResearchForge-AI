# ResearchForge AI — Technology Feasibility & Stack Evaluation (WP0.7)

Each candidate technology is evaluated against the actual inspected environment (Windows 11 Home, i5-1240P, 15.73 GB RAM, no CUDA, `uv`/Python 3.12, Node 20, WSL2 Ubuntu).

**Status Classification:**
- **Mandatory (MVP):** Required for Phase 1–4 MVP workflow.
- **Optional (Phase 5–13):** Added only when its phase begins or user enables the capability.
- **Deferred:** Not justified initially; revisit only when measured limits are hit.

## 1. Core Engineering

| Technology | Status | Justification | Alternatives | License | Env Fit / Resource Notes |
|---|---|---|---|---|---|
| **Python 3.12** | Mandatory (MVP) | Installed (`3.12.8`), wide ecosystem support, strong typing | Python 3.11 (fallback if a wheel lags) | PSF | Native; use clean `uv` venv (avoid global site-packages mismatches) |
| **`uv`** | Mandatory (MVP) | Already installed (`0.11.31`), fast lockfiles & reproducible installs | Poetry (installed `2.2.1`), pip | MIT/Apache-2.0 | Low overhead, deterministic `uv.lock` |
| **Pydantic v2** | Mandatory (MVP) | Schema validation for agents, configs, records, and API contracts | dataclasses + marshmallow | MIT | Lightweight |
| **SQLAlchemy 2.x** | Mandatory (MVP) | Clean ORM/Core abstraction enabling SQLite → PostgreSQL later | raw sqlite3, SQLModel | MIT | Low overhead |
| **Typer + Rich** | Mandatory (MVP) | Ergonomic CLI + readable terminal progress/tables | Click, argparse | MIT | Minimal footprint |
| **FastAPI + Uvicorn** | Optional (Phase 13) | Async REST/SSE API for Web UI & external clients | Flask, Litestar | MIT | Low RAM (<150 MB idle) |
| **Structured logging (`structlog` or JSON `loguru`)** | Mandatory (MVP) | Machine-parseable audit/event logs | stdlib `logging` + JSON formatter | MIT/Apache-2.0 | Minimal overhead |

## 2. Agentic AI and LLMs

| Technology | Status | Justification | Alternatives | License | Env Fit / Resource Notes |
|---|---|---|---|---|---|
| **LangGraph** | Optional (Phase 3) | Explicit stateful graphs, checkpoints, bounded loops, human-in-the-loop interrupts | Custom state machine, CrewAI, AutoGen | MIT | Evaluate lightweight custom state machine first in Phase 1/3; adopt LangGraph where checkpointing/HITL clearly pays off |
| **Provider-Independent LLM Adapter** | Mandatory (MVP) | Prevents vendor lock-in; enables deterministic mock, Ollama, and cloud APIs | LiteLLM | Internal / MIT | Zero overhead; critical for testing & cost control |
| **Ollama** | Optional (Phase 3+) | Easy local quantized LLM serving | llama.cpp server, vLLM (CUDA only) | MIT | **Not installed yet.** CPU-only; limit to 1B–3B Q4 models on 15.73 GB RAM |
| **Hugging Face `transformers`** | Optional (Phase 10) | Standard interface for encoder models (Verifier/embeddings) & fine-tuning | ONNX Runtime | Apache-2.0 | CPU inference okay for small encoders; pin clean version in venv |
| **Cloud LLM APIs (configurable)** | Optional (MVP optional) | Enables high-quality reasoning without local GPU | Local-only small LLMs | Provider TOS | Budget-gated; never required for unit tests |
| **MCP (Model Context Protocol)** | Deferred | Useful for external tool interop once core Tool Registry stabilizes | Native Python Tool Registry | MIT | Defer until Phase 12/15 |

## 3. Literature and Knowledge Systems

| Technology | Status | Justification | Alternatives | License | Env Fit / Resource Notes |
|---|---|---|---|---|---|
| **arXiv API** | Mandatory (MVP) | Free, stable preprint metadata + PDFs | Local PDFs only | arXiv TOS | Rate-limited HTTP; low local cost |
| **OpenAlex API** | Mandatory (MVP) | Free, rich scholarly graph, citations, open licenses | Semantic Scholar | CC0 (metadata) | Excellent primary metadata source |
| **Crossref API** | Mandatory (MVP) | Authoritative DOI resolution & citation verification | DataCite | Open metadata | Use polite pool header (`mailto`) |
| **Semantic Scholar API** | Optional (Phase 2) | Strong CS/ML citation context & abstracts | OpenAlex | API TOS | Rate-limited without key |
| **PDF Parsing (`pypdf` / `pymupdf` / `docling`)** | Optional (Phase 2) | Extract text/tables from downloaded papers | GROBID (heavy Java service) | Varied (check AGPL for PyMuPDF) | Prefer permissive parser first; inspect licensing before bundling |
| **Sentence Transformers** | Optional (Phase 2) | Strong pretrained scientific embeddings (`bge-small` / MiniLM) | FastEmbed / ONNX | Apache-2.0 | CPU inference feasible; watch global venv mismatch |
| **Qdrant (local embedded mode)** | Optional (Phase 2) | No Docker daemon required; persistent local vector index | Chroma, FAISS, SQLite-vec | Apache-2.0 | Low footprint for <100k chunks |
| **NetworkX** | Optional (Phase 2) | In-memory graph analytics, citation paths, concepts | Neo4j | BSD-3 | Very lightweight; sufficient for initial KG |
| **Neo4j** | Deferred | Heavy JVM server; unnecessary until graph exceeds millions of edges | NetworkX + SQLite adjacency | GPLv3/Commercial | Defer |

## 4. Machine Learning, Deep Learning, and Experimentation

| Technology | Status | Justification | Alternatives | License | Env Fit / Resource Notes |
|---|---|---|---|---|---|
| **NumPy / Pandas / SciPy / Statsmodels** | Mandatory (MVP) | Core numeric, tabular, and statistical testing stack | Polars (optional fast tabular) | BSD-3 | Fast on 12-core CPU |
| **scikit-learn** | Mandatory (MVP) | Baselines, Router, Predictor, CV, calibration, metrics | — | BSD-3 | Ideal for CPU-first MVP |
| **XGBoost / LightGBM** | Optional (Phase 10) | Strong tabular models for Experiment Predictor & Router | CatBoost | Apache-2.0 / MIT | Fast on CPU |
| **PyTorch** | Optional (Phase 5) | Standard DL framework for neural experiments & custom models | JAX | BSD-3 | Install CPU wheel locally; CUDA wheel only on GPU hosts |
| **Optuna** | Optional (Phase 6) | Mature HPO with pruning & SQLite storage | Ray Tune (heavy) | MIT | Lightweight; integrates with SQLite |
| **MLflow (local file/SQLite)** | Optional (Phase 5) | Experiment tracking UI/registry; compare against internal Experiment Manager | Internal SQLite store, Weights & Biases | Apache-2.0 | Evaluate whether internal Experiment Manager suffices for MVP before adding MLflow |
| **HF `datasets` / `peft` / `accelerate` / `trl`** | Optional (Phase 10–11) | Standard PEFT/LoRA fine-tuning stack | Axolotl, Unsloth | Apache-2.0 | Local CPU only for smoke tests; real training on GPU host |
| **`bitsandbytes`** | Deferred (GPU-only) | NF4 QLoRA quantization | llama.cpp GGUF quantization | MIT | Requires CUDA; do not add to core local dependency group |

## 5. Storage & Infrastructure

| Technology | Status | Justification | Alternatives | License | Env Fit / Resource Notes |
|---|---|---|---|---|---|
| **SQLite** | Mandatory (MVP) | Zero-daemon, ACID, single-file metadata DB | DuckDB (analytics) | Public Domain | Keep DB file **outside OneDrive** |
| **Parquet (`pyarrow`)** | Mandatory (MVP) | Compact columnar storage for metrics, datasets, training records | CSV, JSONL | Apache-2.0 | Fast, typed, low disk usage |
| **Local Artifact Store** | Mandatory (MVP) | Content-addressed directory layout with SHA-256 verification | MinIO / S3 | Internal | Zero overhead |
| **PostgreSQL** | Deferred | Only needed for multi-user concurrent writes | SQLite | PostgreSQL | Defer |
| **Docker / WSL2 Engine** | Mandatory before Phase 4 | Primary process/filesystem/network isolation layer | Subprocess-only (insufficient for untrusted code) | Apache-2.0 | Not yet installed; prefer WSL2 Docker Engine |
| **GitHub Actions** | Optional (Phase 1+) | Automated lint, typecheck, unit tests | Local pre-commit only | Free for public repos | Add workflow YAML in Phase 1 |

## 6. Frontend

| Technology | Status | Justification | Alternatives | License | Env Fit / Resource Notes |
|---|---|---|---|---|---|
| **React + TypeScript + Vite** | Optional (Phase 13) | Rich interactive dashboard; avoids Streamlit limitations | Next.js (unnecessary SSR overhead) | MIT | Node 20 + npm 10 already installed |
| **SSE / WebSockets** | Optional (Phase 13) | Live experiment log & metric streaming | Polling | Standard | FastAPI supports SSE natively with lower complexity than WS |
| **Charting & Graph UI (e.g., ECharts/Recharts + React Flow/Cytoscape)** | Optional (Phase 13) | Scientific plots, workflow DAGs, knowledge graphs | Plotly.js | MIT/Apache-2.0 | Select final libraries in Phase 13 ADR |

## 7. Testing, Quality, and Docs

| Technology | Status | Justification | Alternatives | License | Env Fit / Resource Notes |
|---|---|---|---|---|---|
| **Pytest + pytest-mock** | Mandatory (MVP) | Industry standard; already installed | unittest | MIT | Fast deterministic mock suites |
| **Ruff** | Mandatory (MVP) | Fast lint + format; already installed | flake8 + black + isort | MIT | Single tool |
| **mypy** | Mandatory (MVP) | Static type safety across module contracts | pyright | MIT | Already installed (`2.1.0`) |
| **Security scanning (`bandit`, `pip-audit`)** | Optional (Phase 1/4) | Static security checks & CVE audits | Safety, Semgrep | Apache-2.0 | Lightweight CLI checks |
| **Playwright** | Optional (Phase 13) | End-to-end Web UI testing | Cypress | Apache-2.0 | Defer until Web UI exists |
| **MkDocs** | Optional (Phase 16) | Clean static docs site from Markdown | Sphinx | BSD-2 | Defer until Phase 16 |

## 8. Key Compatibility Risks Identified

1. **Global Python site-packages mismatch** (`torchaudio 2.11.0` vs. `torch 2.2.2`; `sentence-transformers 5.1.2` vs. `transformers 4.38.2`) — **Mitigation:** Always isolate via `uv` virtual environment and lockfile.
2. **PyTorch CUDA vs. CPU wheel size** — **Mitigation:** Use optional dependency groups (`[project.optional-dependencies]` for `ml`, `dl`, `llm`, `finetune`, `web`).
3. **OneDrive file locking** — **Mitigation:** Enforce configurable `RF_DATA_DIR` outside OneDrive for SQLite, Qdrant, artifacts, and datasets.
4. **Licensing vigilance** — Check copyleft/restrictive licenses (e.g., PyMuPDF AGPL vs. permissive alternatives, Neo4j GPLv3, specific dataset/model licenses) before committing dependencies.
