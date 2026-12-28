# ResearchForge AI — Evaluation & Benchmarking Strategy (WP0.8)

> [!NOTE]
> Zero benchmark results are fabricated or reported in Phase 0. All metrics and thresholds below define the **evaluation protocol** to be executed in Phases 2–14.

## 1. Subsystem Evaluation Metrics

| Subsystem | Metrics | Protocol / Fixtures |
|---|---|---|
| **Agents & Orchestration** | Task completion rate, schema-validity rate, tool selection accuracy, retry frequency, failure recovery rate, token usage, latency p50/p95, cost/workflow | Curated objective suite run under deterministic mock + optional live LLM provider |
| **Literature Intelligence** | Precision@K, Recall@K, MRR, nDCG@10, citation validity rate, excerpt grounding rate | Labeled query–paper relevance set; compare BM25/TF-IDF vs. frozen embeddings vs. fine-tuned embeddings |
| **Code Generation & Validation** | Syntax validity, static-policy pass rate, unit test pass rate, execution success rate, security violation rate, repair success rate | Fixed benchmark of experiment specs + adversarial security fixtures |
| **Experiments & Reproducibility** | Completion rate, metric delta on re-run (`<= 1e-6` deterministic CPU), resource utilization efficiency, statistical correctness, artifact SHA-256 completeness | Multi-seed (`n >= 5`) MVP tabular benchmark + tampered-artifact negative test |
| **Scientific Reports** | Citation correctness (target 100%), claim support rate, numeric consistency (diff = 0 vs. Parquet), unsupported claim rate (target 0), repro completeness | Automated diff checks + human audit rubric on generated reports |

## 2. Custom Model Evaluation Metrics

| Model | Primary Metrics | Calibration / Uncertainty |
|---|---|---|
| **ResearchForge Router** | Top-1 accuracy, downstream completion rate, token/cost reduction | ECE, Brier score |
| **ResearchForge Verifier** | Macro-F1, per-class P/R (`CONTRADICTED` recall critical), AUROC | ECE, Brier score |
| **Experiment Predictor** | MAE, RMSE, Pinball loss (q10/q50/q90), failure AUROC | 80%/90% empirical interval coverage |
| **ResearchForge Debugger** | Macro-F1, Top-3 action recall, downstream repair rate | Confidence calibration |
| **Scientific Embeddings** | nDCG@10, Recall@K, MRR | Variance across query subsets |
| **Scientific LLM (Phase 11)** | Schema-validity, numeric fidelity, citation preservation, blind human rubric | Unsupported claim rate |

## 3. Five-Tier Comparative System Evaluation

To prove empirically whether complexity and custom training help, evaluate all 5 tiers on identical frozen benchmark tasks:

1. **Tier 1 — Deterministic Baseline:** Rule-based retrieval (BM25), fixed templates, exact rule checks, no LLM.
2. **Tier 2 — Pretrained Single-LLM Baseline:** One pretrained LLM executing simplified prompts with deterministic tools.
3. **Tier 3 — Multi-Agent System:** Full 7-agent state machine with bounded retries and verification gates.
4. **Tier 4 — Custom-Model-Enhanced:** Tier 3 augmented with validated Router, Verifier, Predictor, Debugger, and/or fine-tuned embeddings.
5. **Tier 5 — Scientific LLM-Enhanced:** Tier 4 incorporating the fine-tuned open-weight Scientific LLM (Phase 11+).

## 4. Statistical Protocol & Ablations

- Run stochastic evaluations across multiple seeds (`n >= 3`–`5`).
- Report mean, std, median/IQR, effect size, and 95% bootstrap confidence intervals.
- Use paired tests (paired t-test or Wilcoxon signed-rank) with Holm–Bonferroni correction for multi-model comparisons.
- Require ablations before promoting major changes (e.g., removing Verification Engine, disabling rule classifier fallback, comparing untuned vs. fine-tuned weights).
- Quarantined test sets are hashed and never used for prompt tuning, hyperparameter search, or training.
