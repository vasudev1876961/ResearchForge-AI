# ResearchForge AI — Multi-Agent Architecture (WP0.3)

## 1. Design Principle: Do NOT Over-Agentize

Not every capability warrants an LLM-backed agent. **Deterministic tools** are strictly preferred for parsing, hashing, citation resolution, static analysis, execution, statistical tests, and checksum verification. LLM agents are reserved for synthesis, planning, judgment, and drafting.

## 2. Role Classification (Agent vs. Deterministic Service)

| Proposed Capability | Implementation Type | Rationale |
|---|---|---|
| Research Orchestrator | **Hybrid (State Machine + Optional LLM Router)** | Deterministic transitions guarantee boundedness; LLM/Router only classifies ambiguous subtasks |
| Literature Discovery | **Deterministic Service** | API queries, pagination, rate limiting, deduplication need zero LLM calls |
| Paper Analysis | **LLM Agent** | Extracts methods, findings, limitations, and datasets from unstructured text |
| Citation Verification | **Deterministic Service** | DOI/arXiv/OpenAlex matching is exact/rule-based |
| Knowledge Graph Builder | **Hybrid (Deterministic Graph + Optional LLM Extractor)** | Entity linking & NetworkX ops are deterministic; relation extraction may use LLM |
| Research Gap Analysis | **LLM Agent** | Synthesizes contradictions and missing evaluations across papers |
| Hypothesis Generation | **LLM Agent** | Formulates testable, falsifiable hypotheses grounded in gaps |
| Experiment Planning | **Hybrid (LLM Planner + Schema Validator)** | LLM drafts plan; deterministic validator enforces metrics/seeds/controls |
| Dataset Analysis | **Deterministic Tool** | Shape, missingness, class balance, leakage checks computed directly |
| Algorithm Selection | **Deterministic + Optional Router** | Rule/config matrix first; Router model later when historical data exists |
| Code Generation | **LLM Agent + Vetted Templates** | Templates for MVP; LLM drafting for custom experiments |
| Code Review | **Hybrid (Static Analyzer + Optional LLM Reviewer)** | AST/bandit/ruff/mypy first; LLM reviews scientific logic only |
| Execution | **Deterministic Service** | Running code must never rely on LLM improvisation |
| Debugging | **Hybrid (Rule Classifier → LLM Repair → Debugger Model)** | Deterministic traceback parsing first; bounded LLM patch attempts |
| Optimization | **Deterministic Service (Optuna)** | Bayesian/TPE search is strictly algorithmic |
| Statistical Analysis | **Deterministic Service (SciPy/Statsmodels)** | Exact math; zero LLM arithmetic |
| Evaluation | **Deterministic Service** | Metrics, calibration, confusion matrices computed from raw predictions |
| Evidence Verification | **Hybrid (Rule Checks → Verifier Model / LLM)** | Exact number checks deterministic; NLI claim entailment uses Verifier/LLM |
| Reproducibility | **Deterministic Service** | Hashing, git commit, lockfile, manifest generation |
| Scientific Reporting | **Hybrid (Template Engine + LLM Prose Drafting)** | **All numbers injected programmatically**; LLM drafts narrative constrained to verified tags |
| Model Training | **Deterministic Trainer Pipeline** | Controlled offline scripts with manifests and gates |

This consolidates 21 candidate concepts into **7 focused LLM-capable agents** plus **14 deterministic services**, dramatically reducing token cost, latency, and failure surface.

## 3. Focused Agent Specifications

| Agent | Input Schema | Output Schema | Allowed Tools (Read/Write) | Approval Gate | Budget Defaults (MVP) |
|---|---|---|---|---|---|
| `PaperAnalysisAgent` | `PaperRecord[]` | `PaperExtraction[]` | `read_paper_chunk` (R) | None | 4 calls / 12k tokens |
| `GapHypothesisAgent` | `PaperExtraction[]`, `Objective` | `GapReport`, `Hypothesis[]` | `query_kg` (R), `search_memory` (R) | Human review optional | 3 calls / 12k tokens |
| `ExperimentPlannerAgent` | `Hypothesis`, `HardwareProfile`, `DatasetMeta` | `ExperimentPlan` | `inspect_dataset` (R), `list_templates` (R) | Human approval before run | 3 calls / 10k tokens |
| `CodeDraftAgent` | `ExperimentPlan`, `TemplateSpec` | `CodeProposal` | `read_template` (R), `run_static_check` (R) | Static check + HITL before exec | 3 calls / 16k tokens |
| `CodeReviewAgent` | `CodeProposal`, `StaticReport` | `ReviewDecision` | `run_static_check` (R) | Blocks exec on critical issue | 2 calls / 8k tokens |
| `DebugRepairAgent` | `FailureDiagnosis`, `CodeProposal`, `Traceback` | `RepairPatch` | `read_log` (R), `run_static_check` (R) | Max 2 retries; HITL if new deps | 2 calls / 10k tokens |
| `ReportNarrativeAgent` | `VerifiedClaim[]`, `MetricTable[]`, `Citation[]` | `NarrativeDraft` | `lookup_citation` (R), `lookup_metric` (R) | Verification gate before export | 2 calls / 10k tokens |

## 4. Communication Protocol & Shared State

- Agents **never** invoke each other directly via free-form chat loops.
- All coordination flows through the **Workflow State Machine** using typed Pydantic messages stored in SQLite (`workflow_state`).
- Agents see a **read-only snapshot** of required context plus scoped tool access; outputs are validated strictly before state mutation.
- Every agent call is recorded with `agent_name`, `provider`, `model_id`, `prompt_hash`, `tokens_in/out`, `latency_ms`, `cost_usd`, and `schema_valid`.

## 5. Safeguards Against Infinite Loops & Runaway Cost

1. **Global Workflow Limits:** `max_steps` (default 25), `max_wall_seconds` (default 1800), `max_total_tokens`, `max_cost_usd`.
2. **Per-Agent Limits:** `max_retries` (default 2) with exponential backoff on transient errors only.
3. **Repair Loop Cap:** `max_repair_attempts = 2` per failing experiment; repeat identical traceback hash triggers immediate stop.
4. **No-Progress Detector:** Terminates workflow if the same `(state, error_hash)` repeats twice.
5. **Hard Cancellation:** CLI/API cancellation sets an atomic stop flag checked before every step and forwards kill signal to active subprocesses.

## 6. Agent Evaluation Metrics

- Task completion rate & schema-validity rate (first-try vs. after retry)
- Tool selection accuracy & unauthorized-call attempt rate (target: 0)
- Repair success rate (within retry cap)
- Token consumption, latency p50/p95, and cost per completed workflow
- Unsupported claim rate in `ReportNarrativeAgent` drafts (target: 0 surviving Verification Engine)
