# Phase 0 Consistency Audit (WP1.1)

## 1. Scope of Audit
Reviewed Phase 0 documents including `project_vision.md`, `environment_inspection.md`, `software_requirements_specification.md`, `requirements_traceability_matrix.csv`, `system_architecture.md`, `module_contracts.md`, `data_architecture.md`, `security_threat_model.md`, `research_integrity_policy.md`, `mvp_definition.md`, `testing_strategy.md`, `implementation_roadmap.md`, and ADR-001 through ADR-012.

## 2. Findings

| ID | Category | Finding | Resolution for Phase 1 |
|---|---|---|---|
| `AUD-01` | Resolved Decision | ADR-012 left open-source license selection open. | Resolved: **Apache-2.0** approved by user. Copyright owner placeholder clearly marked until confirmed. |
| `AUD-02` | Workflow States Alignment | Phase 0 `system_architecture.md` showed domain-specific research pipeline states (`LITERATURE_RETRIEVAL`, `CITATION_VERIFICATION`, etc.), while Phase 1 WP1.7 specifies foundational lifecycle states (`CREATED`, `PLANNING`, `READY`, `AWAITING_APPROVAL`, `RUNNING`, `PAUSED`, `COMPLETED`, `FAILED`, `CANCELLED`, `BUDGET_EXCEEDED`). | Phase 1 implements the **foundational lifecycle state machine** (`WorkflowState`), which Phase 3+ will compose with domain step/stage metadata rather than hardcoding future phases into the core kernel. |
| `AUD-03` | Runtime Directory Vars | Phase 0 specified `RF_DATA_DIR`; Phase 1 expands runtime separation into `RF_DATA_DIR`, `RF_CACHE_DIR`, `RF_LOG_DIR`, `RF_ARTIFACT_DIR`, and `RF_CONFIG_DIR`. | All five variables are implemented in `config.py` using `platformdirs` defaults outside OneDrive (`%LOCALAPPDATA%\ResearchForgeAI` on Windows). |
| `AUD-04` | Provenance Eligibility | Phase 0 stated `SYNTHETIC_DRAFT` must not become gold training labels automatically, but did not define an explicit multi-condition eligibility predicate. | Phase 1 implements `evaluate_training_eligibility()` checking provenance, verification status, sensitivity, and human/execution evidence—never granting eligibility from provenance enum alone. |
| `AUD-05` | Missing Dependency Clarification | Phase 0 listed `structlog` or JSON `loguru` as options. | Phase 1 uses **stdlib `logging` with a structured JSON formatter** to avoid unnecessary runtime dependencies and keep the core footprint minimal. |
| `AUD-06` | Storage Path Safety | Phase 0 described `RF_DATA_DIR` for DB and artifacts, without distinguishing Windows drive-relative/UNC/junction attack vectors. | Phase 1 implements canonical path validation with explicit tests for relative traversal, absolute escapes, mixed separators, Windows drive-relative paths, UNC paths, and symlink/junction checks where supported. |
| `AUD-07` | Memory Constraint | Revalidated host free RAM dropped from `2.13 GB` (Phase 0) to **`1.35 GB`** (Phase 1). | Keeping Phase 1 dependencies lightweight (no PyTorch/Transformers/LangGraph/MLflow/Docker) is essential. |
| `AUD-08` | OneDrive Path | Workspace remains inside `OneDrive\Desktop\ResearchForge AI\ResearchForge-AI`. | Do not relocate automatically. Default runtime dirs (`db`, `artifacts`, `logs`, `cache`, `config`) point to `%LOCALAPPDATA%\ResearchForgeAI` outside OneDrive. Relocation instructions are documented. |

## 3. Approved Architecture Preservation Check
No approved ADR-001 through ADR-011 decisions were altered or contradicted. No out-of-scope modules (literature, agents, training, fine-tuning, frontend, untrusted code execution) are introduced in Phase 1.
