# Phase 3 Implementation Plan (WP3.1)

Implemented clean modular packages without adding heavy dependencies:
- `src/researchforge/llm/` — contracts, mock, OpenAI-compatible/Ollama adapters (`httpx`), registry (no silent external fallback), structured output + bounded repair, token/cost accounting.
- `src/researchforge/tools/` — contracts, permission/approval-enforcing registry (blocks `CODE_EXECUTION` & `MODEL_TRAINING`), deterministic & local literature tools.
- `src/researchforge/agents/` — contracts, versioned prompts with `<untrusted_data>` delimiting, objective interpreter, `PaperAnalysisAgent`, `GapHypothesisAgent`, `ExperimentPlannerAgent`, deterministic plan validator.
- `src/researchforge/orchestration/` — `ResearchStage`, SQLite `2.0.0 -> 3.0.0` non-destructive migration, SHA-256 checkpoints, hash-bound HITL approvals, `ResearchOrchestrator`, future Router/SFT training contracts.
- CLI extensions: `llm`, `tool`, `research`.
