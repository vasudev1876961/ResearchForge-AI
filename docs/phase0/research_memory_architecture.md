# ResearchForge AI — Research Memory Architecture (WP0.5)

## 1. Purpose

Research Memory gives ResearchForge AI persistent **operational context** across sessions—previous objectives, explored papers, failed approaches, verified findings, and hardware run characteristics—without polluting supervised training datasets.

## 2. Strict Separation: Research Memory vs. Training Data

| Dimension | Research Memory (`memory/`) | Training Data Engine (`training_data/`) |
|---|---|---|
| **Purpose** | Contextual retrieval during planning & research | Offline supervised/preference model training |
| **Trust Level** | Mixed (must carry epistemic tags) | Curated, verified, leakage-checked |
| **Includes Unverified Hypotheses / Suggestions?** | Yes (labeled `HYPOTHESIS`/`SUGGESTION`) | **No** (excluded from gold labels) |
| **Write Path** | Automatic event capture (secret-redacted) | Explicit curation & promotion pipeline |
| **Evaluation Quarantine** | N/A | Strict train/val/test isolation |

## 3. Memory Tiers

1. **Episodic Workflow Memory:** Chronological record of past workflows, decisions, errors, and outcomes (stored in SQLite).
2. **Semantic Literature & Concept Memory:** Indexed paper chunks, verified citations, and entity relations (Qdrant local + NetworkX KG).
3. **Procedural Experiment Memory:** Validated experiment templates, successful hyperparameter regions, and known failure workarounds.

## 4. Retrieval & Epistemic Hygiene

- Every retrieved memory snippet injected into an agent prompt **preserves its epistemic tag** (`OBSERVED`, `LITERATURE_VERIFIED`, `HYPOTHESIS`, `UNVERIFIED`, `FAILED`).
- Memory retrieval never bypasses Citation Engine or Verification Engine checks for new claims.
- Users can inspect, pin, expire, or delete memory entries without altering immutable experiment provenance records or audit logs.
