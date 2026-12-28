# ResearchForge AI — Project Vision

## 1. Identity

| Attribute | Value |
|---|---|
| **Project Name** | ResearchForge AI |
| **Full Title** | ResearchForge AI — A Learning-Enhanced Autonomous Scientific Research and Experimentation Platform |
| **Repository Name** | `ResearchForge-AI` |
| **License Direction** | Open-source (final OSI-approved license, e.g., Apache-2.0 or MIT, pending Phase 1 decision; see ADR-012) |
| **Architecture Style** | Local-first, modular monolith with strict internal boundaries |
| **Current Phase** | Phase 0 — Project Initialization, Requirements Engineering and Architecture Planning |

## 2. Purpose and Problem Statement

Modern computational research requires researchers to coordinate fragmented activities: literature retrieval, critical reading, citation verification, gap analysis, hypothesis formulation, experimental design, code implementation, debugging, resource-aware execution, statistical analysis, claim verification, and reproducible reporting.

Existing AI-assisted research tools typically fall into one of two failure modes:

1. **Superficial LLM wrappers and chatbots:** They synthesize plausible-sounding prose without executing real experiments, without enforcing provenance, and without verifying whether claims follow from actual evidence.
2. **Brittle single-purpose pipelines:** They automate one narrow workflow (e.g., hyperparameter tuning or paper summarization) and cannot generalize across research domains, recover from execution failures, or accumulate verified operational knowledge.

**ResearchForge AI** addresses this gap by building a modular, extensible, local-first autonomous scientific research platform that converts natural-language research objectives into structured workflows, executable experiments, verified results, and evidence-backed scientific reports—while progressively learning from verified historical outcomes.

## 3. Core Vision

ResearchForge AI combines ten foundational pillars into a unified engineering platform:

1. **Pretrained local and cloud LLMs** accessed through a provider-independent adapter layer.
2. **Specialized AI agents** with strict schemas, tool permissions, budgets, and termination conditions.
3. **Deterministic algorithms** preferred wherever LLM reasoning is unnecessary or unreliable.
4. **Custom-trained ML and DL models** (Router, Verifier, Experiment Predictor, Debugger, Scientific Embeddings) introduced only after outperforming baselines.
5. **Fine-tuned open-weight scientific language models** developed via parameter-efficient fine-tuning (LoRA/QLoRA) where hardware permits.
6. **Isolated computational execution environments** with explicit resource, filesystem, and network controls.
7. **Persistent research memory and knowledge graphs** separated cleanly from trusted supervised training data.
8. **Evidence-backed verification mechanisms** distinguishing observed results, predictions, hypotheses, and unverified claims.
9. **Human-in-the-loop supervision** with mandatory approval gates for consequential, expensive, or elevated-risk actions.
10. **Reproducible scientific experimentation** with provenance tracking, environment capture, random seeds, checksums, and audit trails.

## 4. Domain Generality

While an illustrative end-to-end objective is:

> *"Investigate whether SOAP provides better convergence, generalization and calibration than AdamW and Muon when training ConvNeXt on facial emotion recognition datasets."*

ResearchForge AI is **not** designed around facial emotion recognition, computer vision, or any single optimizer benchmark. The platform is architected to support diverse computational research domains via pluggable domain adapters, dataset connectors, evaluation suites, and execution backends:

- Machine learning and deep learning
- Computer vision and natural language processing
- Optimization and numerical algorithms
- Data science and tabular modeling
- Scientific simulations and computational modeling

Domain-specific logic must live in replaceable plugins/adapters, never hardcoded into the core orchestration, memory, verification, or reporting engines.

## 5. Non-Goals

To preserve engineering discipline and avoid scope creep, the following are explicitly **outside** the initial project scope:

- Training a large foundation model from scratch.
- Acting as an unrestricted autonomous code-execution daemon without human approval gates.
- Deploying a complex distributed microservices cluster before modular monolith boundaries are stressed.
- Automatically updating production models online without offline evaluation, validation gates, and human approval.
- Fabricating, extrapolating, or presenting simulated/predicted metrics as actual experimental outcomes.
- Replacing human scientific judgment on high-impact publication, ethics, or safety decisions.

## 6. Long-Term Learning Philosophy

ResearchForge AI follows a **Baseline-First, Evidence-Gated Learning** strategy:

1. **Bootstrap:** Operate end-to-end using deterministic algorithms, rules, and pretrained LLMs.
2. **Observe:** Record structured, provenance-tagged execution traces, failures, verified outcomes, and human feedback into a permission-controlled data pipeline.
3. **Curate:** Separate research memory from supervised training data; redact secrets, deduplicate, prevent leakage, and require verification before labeling.
4. **Train & Compare:** Train specialized lightweight models offline and evaluate them against deterministic and pretrained baselines under strict, uncontaminated protocols.
5. **Promote with Gates:** Replace or augment a component only when measurable improvement is demonstrated, with versioning and instant rollback.

## 7. Design Principles

| Principle | Operational Meaning |
|---|---|
| **Local-First & Resource-Aware** | Default to local storage, SQLite, and lightweight execution; cloud APIs and GPU offload are optional, budgeted, and explicit. |
| **Deterministic Where Possible** | Never use an LLM for hashing, arithmetic, schema validation, statistical tests, or static analysis. |
| **Evidence Over Fluency** | A well-written claim without traceable source or artifact evidence is treated as unverified. |
| **Fail Closed & Bounded** | Explicit budgets, timeouts, retries, and human approval gates prevent infinite loops and runaway costs. |
| **Reproducibility by Construction** | Configs, seeds, dependencies, Git commits, hardware metadata, and artifact checksums are captured automatically. |
| **Modular Monolith First** | Enforce clean Python package boundaries and contracts before considering distributed services. |
| **Honest Reporting** | Clearly label estimates, limitations, unverified assumptions, and failed runs. |

## 8. Success Criteria (Long-Term)

1. A researcher can execute a complete, reproducible computational study from natural-language objective to evidence-backed report with full artifact traceability.
2. Every reported metric links to an immutable experiment artifact; every literature claim links to a verified source.
3. At least one learning-enhanced component (e.g., Router, Verifier, Predictor, or Debugger) demonstrates statistically significant improvement over both deterministic and pretrained baselines on held-out evaluation sets.
4. The platform operates safely on consumer hardware (CPU-first with optional GPU offload) without compromising security boundaries or scientific integrity.
