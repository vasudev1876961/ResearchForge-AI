# ResearchForge AI — Minimum Viable Product (MVP) Definition (WP0.9)

## 1. MVP Objective

Deliver the **smallest complete, honest, end-to-end research workflow** that runs reliably on the inspected CPU-only laptop (`i5-1240P`, 15.73 GB RAM, no CUDA, no Docker yet) and proves the core ResearchForge AI contracts before scaling to heavy DL, custom model training, or the React web dashboard.

## 2. MVP End-to-End Workflow (10 Steps)

1. Accept a natural-language research objective via the CLI (`researchforge run "..."`).
2. Retrieve relevant scientific papers from **OpenAlex and arXiv** and verify citations via Crossref/OpenAlex.
3. Produce a structured, schema-validated `ExperimentPlan` JSON (variables, datasets, metrics, seeds, statistical test, resource budget).
4. Select a vetted, deterministic Python experiment template (or generate a structured draft) matching the plan.
5. Validate the script statically (AST check, import allowlist, secret scan, dry-run syntax check) and pause at a **human approval gate**.
6. Execute the approved experiment in an isolated working directory with timeout, CPU/RAM/disk monitoring, and stdout/stderr capture.
7. Collect real multi-seed experimental metrics into **Parquet** and metadata/artifacts into **SQLite** + content-addressed storage.
8. Run deterministic **statistical analysis** (paired test / Wilcoxon, bootstrap 95% CI, effect size, calibration metrics) and verify numerical claims.
9. Generate an **evidence-backed Markdown report** with programmatically injected numbers, verified citations, epistemic status tags, and a failed-run appendix.
10. Emit and verify **`repro_manifest.json`** containing Git SHA, environment snapshot, lockfile hash, dataset hash, seeds, configs, and artifact SHA-256 checksums.

## 3. Selected MVP Benchmark Research Problem

Because the host has **no discrete GPU/CUDA**, running ConvNeXt across facial emotion recognition datasets is **not** feasible for the MVP. Instead, select a lightweight, domain-general, CPU-executable scientific study:

> **MVP Benchmark Objective:**  
> *"Compare logistic regression, random forest, gradient boosting (LightGBM/XGBoost), and a small calibrated MLP on tabular classification benchmarks across generalization (ROC-AUC / macro-F1), probability calibration (Brier score / ECE), and training runtime over 5 random seeds with post-hoc calibration (Platt vs. isotonic)."*

**Why this benchmark fits:**
- Runs end-to-end on the `i5-1240P` CPU in **< 2–5 minutes** across 5 seeds using standard public scikit-learn/OpenML tabular datasets (e.g., compact benchmark datasets selected and license-verified in Phase 2/5).
- Directly tests the exact same scientific primitives as the flagship ConvNeXt/SOAP/AdamW/Muon objective: controlled comparison, multi-seed statistical testing, calibration evaluation, resource monitoring, and evidence-backed reporting.
- Requires zero GPU, zero paid APIs, and < 500 MB RAM/disk.

## 4. Explicitly Out of Scope for MVP

- Training a large foundation model or any custom ResearchForge ML models (`Router`, `Verifier`, `Predictor`, `Debugger`, `Embeddings`, `Scientific LLM`).
- Executing untrusted arbitrary LLM-generated code without Docker/WSL2 container isolation (Docker installation is deferred to Phase 4 hardening; MVP supports vetted templates with explicit human approval).
- Full PDF table extraction, Qdrant distributed clusters, or Neo4j graph databases.
- Multi-service distributed deployment or cloud Kubernetes infrastructure.
- Production React/TypeScript web application (CLI-first for MVP; Web UI is Phase 13).
- Automatic online learning or self-modifying agents.

## 5. Measurable MVP Acceptance Criteria

| Criterion | Pass Threshold |
|---|---|
| End-to-end CLI execution | `researchforge run` completes all 10 steps cleanly with exit code 0 on the MVP benchmark (CPU-only, offline mock LLM mode + online literature fixture/live mode) |
| Citation integrity | 100% of citations in the final report carry verified status from Crossref/OpenAlex/arXiv; 0 fabricated citations |
| Approval gate enforcement | Execution does not start without explicit approval event (or explicit `--approve` flag recorded in audit log) |
| Real metric traceability | 100% of numerical values in report tables match raw Parquet metric artifacts (automated diff = 0) |
| Statistical rigor | Multi-seed (`n = 5`) mean, std, 95% bootstrap CI, effect size, and p-value computed deterministically by SciPy/Statsmodels |
| Reproducibility verification | `researchforge verify <run_id>` passes on clean run and **fails** when any artifact byte is altered |
| Resource safety | Execution stays within configured RAM/time budget; killed cleanly when simulated limit is exceeded |
| Quality gates | `ruff`, `mypy`, `pytest` pass with 0 errors and zero paid API calls required in CI |
