# ResearchForge AI — Research Integrity Policy

## 1. Purpose

Scientific integrity is a non-negotiable architectural constraint of ResearchForge AI. This policy establishes enforceable rules for provenance, epistemic labeling, citation verification, statistical rigor, and anti-fabrication guarantees across all modules, agents, models, and generated reports.

## 2. Epistemic Classification Taxonomy

Every substantive statement stored in Research Memory, emitted by an agent, or included in a Scientific Report **must** carry an explicit epistemic status tag:

| Status Tag | Definition | Allowed Sources | Display Requirement |
|---|---|---|---|
| `OBSERVED` | Directly measured output from an executed experiment or verified artifact | Immutable experiment artifact + checksum | Must link to `run_id`, `artifact_id`, and metric definition |
| `LITERATURE_VERIFIED` | Claim supported by a resolved, retrieved, and verified primary source | Verified citation + exact excerpt/location | Must include DOI/arXiv/OpenAlex ID + verification status |
| `PREDICTED` | Output of a forecasting model (e.g., Experiment Predictor) | Registered predictor model + uncertainty band | Must be visibly marked as a prediction, never an actual result |
| `HYPOTHESIS` | Testable proposition formulated for experimental evaluation | Hypothesis Engine / researcher | Must state falsification criteria and variables |
| `SUGGESTION` | Model-generated recommendation or diagnostic idea | LLM or agent output | Treated as advisory until validated by execution or human review |
| `VERIFIED_CONCLUSION` | Conclusion synthesized from `OBSERVED` and/or `LITERATURE_VERIFIED` evidence passing Verification Engine checks | Verification Engine output | Must list supporting and contradicting evidence |
| `UNVERIFIED` | Claim lacking verified evidence or awaiting human/source check | Any unverified source | Must be flagged with warning banner; excluded from final verified conclusions |
| `CONTRADICTED` | Claim directly refuted by verified literature or observed experimental evidence | Verification Engine output | Must link to refuting evidence |

## 3. Anti-Fabrication Rules

1. **No Fabricated Citations:** Agents and reporting components may never cite a paper by memory or LLM generation alone. Every citation must be resolved via at least one authoritative external metadata source (e.g., Crossref, Semantic Scholar, OpenAlex, arXiv) or a verified local document hash, and stored in the Citation Engine.
2. **No Fabricated Metrics or Results:** Every number in a report table, chart, or prose claim describing an experiment must be programmatically injected from the Experiment Manager's persisted metric store—never free-typed by an LLM.
3. **No Fabricated Statistical Significance:** p-values, confidence intervals, effect sizes, and hypothesis test outcomes must be computed exclusively by deterministic statistical libraries (e.g., SciPy, Statsmodels) from raw logged run arrays.
4. **No Silent Failures or Cherry-Picking:** Failed, aborted, timed-out, or negative experimental runs must be preserved in the Experiment Manager and disclosed in report appendices. Filtering runs requires a logged justification.
5. **No Unverified Novelty Claims:** The platform must never claim a method, finding, or hypothesis is "novel" or "first of its kind" without a documented, dated literature search query, corpus scope, and explicit caveat about search completeness.
6. **Strict Separation of Predicted vs. Observed Data:** Outputs from ResearchForge Experiment Predictor must reside in a separate schema namespace and database table (`predictions`) from actual experiment metrics (`experiment_metrics`).

## 4. Provenance and Reproducibility Requirements

Every verified experiment run must capture a **Reproducibility Manifest** (`repro_manifest.json`) containing:

- `run_id` and parent `workflow_id`
- UTC start/end timestamps and duration
- Code Git commit SHA, branch, and dirty-state diff hash (if applicable)
- Exact Python version, OS, CPU/RAM/GPU/VRAM metadata
- Frozen dependency lockfile hash (`uv.lock` / `pip freeze` SHA-256)
- Dataset identifier, version, source URL/path, license metadata, and content SHA-256
- Complete experiment configuration (hyperparameters, architecture, optimizer, transforms)
- Random seeds (Python, NumPy, PyTorch CPU/CUDA, data loader workers)
- Artifact inventory with SHA-256 checksums for checkpoints, logs, metrics, and plots
- Verification status and approver identity (automated gate + human reviewer when required)

## 5. Statistical Rigor Standards

1. **Multi-Seed Reporting:** When evaluating stochastic algorithms (e.g., neural network training), report mean, standard deviation, median/IQR where skewed, and sample size `n` (number of seeds). Single-seed comparisons must be explicitly labeled `SINGLE_SEED_EXPLORATORY`.
2. **Appropriate Hypothesis Testing:** Match tests to assumptions (e.g., paired t-test or Wilcoxon signed-rank for matched seeds; bootstrap confidence intervals for non-normal metrics; multiple-testing correction such as Holm–Bonferroni when performing multiple comparisons).
3. **Effect Sizes & Uncertainty:** Always report effect sizes and 95% confidence intervals alongside p-values. Never treat `p < 0.05` alone as scientific proof.
4. **Data Leakage Prevention:** Enforced split isolation for train/validation/test sets; checksum verification ensuring test sets are never used for hyperparameter tuning, early stopping, or model selection.
5. **Negative and Null Results:** Inconclusive or null findings are valid scientific outputs and must be reported with identical rigor to positive results.

## 6. Model and Training Data Integrity

1. **No LLM Outputs as Automatic Ground Truth:** Unverified LLM-generated text, code, labels, or scores may **not** be automatically promoted to ground-truth training labels.
2. **Provenance Labels on Training Data:** Every training record must specify its origin (`HUMAN_VERIFIED`, `EXECUTION_VERIFIED`, `AUTHORITATIVE_SOURCE`, or `SYNTHETIC_DRAFT`).
3. **Evaluation Set Quarantine:** Benchmark evaluation datasets must be versioned, hashed, and strictly quarantined from training pipelines with automated leakage checks.
4. **Distinguish Model Lineage:** Pretrained, fine-tuned, and custom-trained model versions must carry distinct identifiers, lineage metadata, and training dataset hashes in the Model Registry.

## 7. Citation Verification Lifecycle

1. **Extract** candidate claim + inline reference from agent output or document.
2. **Resolve** identifier (DOI, arXiv ID, S2 ID, OpenAlex ID) against metadata API or local PDF hash.
3. **Match** author list, title, year, and venue; flag mismatches.
4. **Ground** specific claim against retrieved abstract/full-text excerpt using deterministic checks and/or Verifier model.
5. **Assign** citation status: `VERIFIED`, `METADATA_ONLY` (resolved but claim not yet excerpt-grounded), `MISMATCH`, or `UNRESOLVED`.
6. **Enforce** report gate: final verified reports reject `UNRESOLVED` or `MISMATCH` citations unless explicitly moved to a labeled "Unverified Notes" appendix.

## 8. Enforcement and Auditability

- **Programmatic Gates:** The Reporting Engine and Verification Engine must enforce epistemic tags and artifact references in code before exporting a verified report.
- **Immutable Audit Logs:** Append-only structured logs record who/what approved runs, modified datasets, overrode verification warnings, or promoted models.
- **Human Override Protocol:** Humans may override a warning only with a written rationale recorded in the audit log; overrides do not erase the underlying flag.
