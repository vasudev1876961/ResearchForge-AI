# ResearchForge AI — Roadmap

- **Phase 0 (Complete):** Requirements, environment inspection, architecture, 12 diagrams, model/data/security/test plans.
- **Phase 1 (Complete — `v0.1.0`):** Core foundation, isolated `uv` environment, domain models, workflow lifecycle, event bus, SQLite metadata DB, SHA-256 CAS artifact store, provenance foundation, security guards, structured/audit logging, CLI, tests, and CI config.
- **Phase 2 (Complete — Verified Local):** Literature retrieval (`arXiv`, `OpenAlex`, `Crossref`), metadata normalization, deduplication, citation resolution/export, PDF acquisition/parsing/chunking, SQLite v2.0.0 migration, FTS5/BM25 lexical search, research collections, NetworkX knowledge graph, CLI extensions. *(Real pretrained neural embeddings & Semantic Scholar deferred.)*
- **Phase 3 (Complete — Offline Verified):** LLM provider abstraction (`mock`, `OpenAI-compatible`, optional `Ollama`), structured output repair, token/cost accounting, permissioned tool registry, 3 production agents (`PaperAnalysis`, `GapHypothesis`, `ExperimentPlanner`), deterministic plan validator, bounded `ResearchOrchestrator`, SHA-256 checkpoints, SQLite v3.0.0 migration, hash-bound HITL approvals, CLI (`llm`, `tool`, `research`). *(Live paid LLM inference & real neural embeddings deferred.)*
- **Phase 4 (Next — Pending Approval):** Code generation templates, static validation, WSL2/Docker sandboxed execution, resource monitoring.
- **Phase 5:** Multi-seed experiment management, Parquet metrics, MVP tabular benchmark execution.
- **Phase 6:** Rule-based & bounded debugging/repair, Optuna HPO.
- **Phase 7:** Deterministic statistical evaluation, claim verification, evidence-backed reporting.
- **Phase 8:** Separated research memory & reproducibility manifests.
- **Phase 9:** Training data infrastructure & leakage prevention.
- **Phase 10:** Custom ML/DL models (Router, Verifier, Predictor, Debugger, Embeddings).
- **Phase 11:** Remote GPU scientific LLM fine-tuning (LoRA/QLoRA).
- **Phase 12:** Learning-enhanced orchestration, shadow evaluation, rollback.
- **Phase 13:** FastAPI gateway & React/TypeScript/Vite web dashboard.
- **Phase 14–16:** Benchmarking, security validation, multi-domain expansion, v1.0 release.

See [docs/phase0/implementation_roadmap.md](docs/phase0/implementation_roadmap.md) for full details.
