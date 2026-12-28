# ResearchForge AI — System Architecture (WP0.3)

## 1. Architectural Style: Modular Monolith First

ResearchForge AI adopts a **local-first modular monolith** packaged as a single Python distribution (`researchforge`) with strict internal subpackage boundaries, Protocol/ABC contracts, and an internal typed event bus.

### Why NOT Microservices Initially?
- Single-developer/small-team laptop environment (`15.73 GB RAM`, no Docker installed).
- Eliminates network serialization overhead, service discovery, distributed tracing complexity, and container RAM overhead during early iteration.
- Preserves clean module seams so high-isolation or compute-heavy subsystems can be extracted later without rewriting business logic.

### Conditions Triggering Service Extraction
1. **Execution Sandbox:** Extracted to Docker/WSL2 container runner (Phase 4) because untrusted code cannot safely share host OS privileges.
2. **Remote GPU Trainer:** Extracted to an optional remote worker (Phase 5/11) for ConvNeXt/transformer/LoRA workloads requiring CUDA.
3. **Database:** Migrate SQLite → PostgreSQL only if concurrent multi-user writes exceed SQLite WAL contention.
4. **Vector / Graph DB:** Migrate Qdrant local → Qdrant server or NetworkX → Neo4j only when corpora exceed ~500k chunks or millions of edges.

## 2. Layered Module Map

All 30 conceptual modules map cleanly into 7 architectural layers with **strict downward dependency direction** (higher layers may import contracts from lower layers; circular imports are forbidden and enforced via lint/tests).

| Layer | Modules | Responsibility |
|---|---|---|
| **L6: Presentation & Interfaces** | `cli`, `api` (Phase 13), `web` (Phase 13) | User interaction, Typer CLI, FastAPI REST/SSE, React+TS+Vite dashboard |
| **L5: Workflow & Agent Orchestration** | `orchestration`, `agents`, `reporting` | Bounded workflow state machine, specialized agent runners, evidence-backed report builder |
| **L4: Scientific & Learning Engines** | `research_intelligence`, `citation_engine`, `knowledge_graph`, `hypothesis_engine`, `experiment_planner`, `evaluation`, `verification`, `debugging`, `optimization`, `learning_engine` | Domain logic for literature, claims, experiments, statistics, repair, HPO, adaptive routing |
| **L3: Execution, Code & Training** | `code_generation`, `code_validation`, `execution`, `resource_manager`, `experiment_manager`, `model_training`, `model_registry`, `training_data` | Template/code gen, static analysis, sandboxed execution, resource caps, ML/DL training, registry |
| **L2: Infrastructure Adapters** | `llm_providers`, `tool_registry`, `research_memory`, `reproducibility`, `storage`, `security` | Mock/Ollama/cloud LLM adapters, tool permissions, memory, manifests, SQLite/Parquet/CAS, audit/redaction |
| **L1: Core Kernel** | `core` | Pydantic v2 domain models, config loader (`RF_*`), event bus, exceptions, structured logging, shared Protocols |

## 3. System Boundaries

- **Trusted Core Boundary:** `core`, `security`, `storage`, `citation_engine`, `evaluation`, `verification`, `reproducibility`. Pure Python / deterministic libraries; no arbitrary code execution.
- **External Network Boundary:** Literature APIs (OpenAlex, arXiv, Crossref, Semantic Scholar) and optional cloud LLM APIs. Disabled in offline test mode; rate-limited and logged when enabled.
- **Untrusted Input Boundary:** Downloaded PDFs/abstracts (prompt-injection risk), LLM-generated code, third-party datasets, and external model weights. Must pass validation/sanitization before use.
- **Execution Isolation Boundary:** Generated experiment scripts run exclusively via `ExecutionBackend` with resource caps, filesystem scoping, and approval gates.

## 4. Research Workflow State Machine

```text
CREATED
  -> LITERATURE_RETRIEVAL
  -> CITATION_VERIFICATION
  -> HYPOTHESIS_FORMULATION
  -> EXPERIMENT_PLANNING
  -> CODE_PREPARATION
  -> CODE_VALIDATION
  -> AWAITING_EXECUTION_APPROVAL   [HITL Gate]
  -> EXECUTING                     (retry/repair bounded -> DEBUGGING -> CODE_VALIDATION)
  -> EVALUATION_AND_STATS
  -> CLAIM_VERIFICATION
  -> REPORT_GENERATION
  -> REPRO_PACKAGING
  -> COMPLETED

Any state -> CANCELLED | BUDGET_EXCEEDED | FAILED (terminal, state & artifacts preserved)
```

Every transition validates preconditions, emits a typed `WorkflowEvent`, persists checkpoint state to SQLite, and checks step/time/token budgets.

## 5. Event Architecture

An internal synchronous (optionally async-bridged) typed `EventBus` carries immutable events:
- `WorkflowStateChanged`, `AgentStepCompleted`, `ToolCallExecuted`, `ToolCallDenied`
- `ApprovalRequested`, `ApprovalGranted`, `ApprovalDenied`
- `ExperimentStarted`, `ExperimentMetricLogged`, `ExperimentCompleted`, `ExperimentFailed`
- `ResourceLimitWarning`, `ResourceLimitExceeded`
- `VerificationCompleted`, `ArtifactStored`, `ModelPromoted`, `ModelRolledBack`

Subscribers include: structured JSON audit logger, SQLite event sink, Resource Manager, Research Memory collector, and SSE stream broadcaster (Phase 13).

## 6. Key Diagrams

See [diagrams/](file:///c:/Users/vasud/OneDrive/Desktop/ResearchForge%20AI/ResearchForge-AI/docs/phase0/diagrams/):
1. `01_high_level_architecture.mmd`
2. `02_component_relationships.mmd`
3. `03_research_workflow.mmd`
4. `04_multi_agent_orchestration.mmd`
5. `05_experiment_execution_lifecycle.mmd`
6. `06_custom_model_training_lifecycle.mmd`
7. `07_llm_fine_tuning_workflow.mmd`
8. `08_training_data_pipeline.mmd`
9. `09_model_registry_deployment.mmd`
10. `10_evidence_verification.mmd`
11. `11_data_flow.mmd`
12. `12_security_boundaries.mmd`
