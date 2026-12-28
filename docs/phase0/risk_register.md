# ResearchForge AI — Risk Register

| ID | Risk | Likelihood | Impact | Severity | Mitigation Strategy | Owner / Phase |
|---|---|---|---|---|---|---|
| `R-01` | **No local GPU / CUDA** blocks DL & LLM fine-tuning | Certain | High | **High** | CPU-first architecture & tabular MVP benchmark; pluggable remote GPU worker for Phase 11 & ConvNeXt-scale tasks | P1, P5, P11 |
| `R-02` | **Low free RAM snapshot (2.13 / 15.73 GB)** causes OOM | High | High | **High** | Lightweight modular monolith; 2 GB default job cap; close background apps; avoid heavy daemons (Neo4j/Postgres/Docker Desktop idle) | P1–P4 |
| `R-03` | **OneDrive workspace path** locks SQLite / slows venv | High | Medium | **High** | Enforce `RF_DATA_DIR` outside OneDrive; recommend moving repo out of OneDrive before Phase 1 | P1 |
| `R-04` | **Global Python version mismatches** (`torchaudio 2.11` vs `torch 2.2.2`; `sentence-transformers 5.1.2` vs `transformers 4.38.2`) | Certain | Medium | **Medium** | Strict isolated `uv` virtual environment + `uv.lock`; never use global site-packages | P1 |
| `R-05` | **Docker absent on host** blocks autonomous code sandboxing | Certain | High | **High** | Block autonomous arbitrary code exec until Docker Engine is installed inside WSL2 Ubuntu (Phase 4); MVP uses vetted templates + HITL | P4 |
| `R-06` | **Hallucinated citations or metrics** undermine credibility | High | Critical | **Critical** | External citation resolution, programmatic number injection, SciPy stats, Verification Engine gate | P2, P7 |
| `R-07` | **Prompt injection in untrusted PDFs/abstracts** | Medium | High | **High** | Delimiter isolation, read-only literature tool scopes, zero shell access from paper agents | P2–P3 |
| `R-08` | **Training data contamination / self-reinforcing errors** | Medium | High | **High** | Separate Research Memory from Training Data; provenance tags; exclude `SYNTHETIC_DRAFT` from gold; leakage detector | P8–P9 |
| `R-09` | **Cold-start scarcity for custom models** | High | Medium | **Medium** | Platform works end-to-end with deterministic/pretrained baselines; train custom models only after sufficient verified records | P10 |
| `R-10` | **Copyleft / license incompatibility** in deps/models/datasets | Medium | Medium | **Medium** | License check before adding deps (e.g., avoid bundling AGPL/GPL into core); record licenses in Dataset/Model Cards | P1, P10, P16 |
| `R-11` | **Scope creep across 30 modules & 17 phases** | High | High | **High** | Enforce narrow CPU-first MVP vertical slice (P1–P7) before Web UI, custom models, or fine-tuning | All |
| `R-12` | **Unbounded LLM API cost or infinite loops** | Medium | Medium | **Medium** | State machine `max_steps`, `max_tokens`, `max_cost_usd`, no-progress detector, deterministic mock CI | P3 |
