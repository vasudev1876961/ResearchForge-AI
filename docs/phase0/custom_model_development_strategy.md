# ResearchForge AI — Custom Model Development Strategy (WP0.4)

## 1. Guiding Principle: Baseline-First, Progressive Specialization

ResearchForge AI **must not** require custom models before the platform functions end-to-end. Every model below starts behind a clean Protocol interface backed by a **deterministic/rule-based or pretrained baseline**. A custom model is promoted only when it beats its baseline on a quarantined test set and passes human approval.

## 2. Custom Model Portfolio

### 2.1 ResearchForge Router
- **Problem Formulation:** Multi-class/ranking + contextual selection of `(agent, tool_strategy, llm_provider, execution_tier)` for a given research subtask.
- **Inputs (`RoutingFeatures`):** task category, workflow state, text length/complexity features, hardware profile (`has_cuda`, `free_ram_gb`), latency/cost budget, historical success rates.
- **Outputs (`RoutingDecision`):** selected agent/provider/strategy, confidence score, fallback route.
- **Candidate Architectures:** Phase 10a: regularized logistic regression / LightGBM classifier or learning-to-rank. Phase 10b: contextual bandit (only offline logged-data evaluation initially; no unsafe online updates).
- **Data Requirements:** Minimum ~500–2,000 provenance-tagged historical task traces from normal platform runs + verified outcomes.
- **Baselines:** Deterministic rule table; pretrained LLM routing prompt.
- **Metrics:** Top-1 routing accuracy, downstream task success rate, cost/token savings, latency, ECE (calibration).
- **Local Hardware Feasibility:** **High (CPU)** — trains in seconds–minutes via scikit-learn/LightGBM.
- **Acceptance Criteria:** Higher or equal task completion rate at meaningfully lower cost/latency than LLM-router baseline, and beats deterministic rule table on held-out workflows.

### 2.2 ResearchForge Verifier
- **Problem Formulation:** 3-way scientific claim verification (`SUPPORTED`, `CONTRADICTED`, `INSUFFICIENT_EVIDENCE`) given a claim + retrieved evidence excerpts.
- **Inputs:** claim text, evidence snippet(s), source metadata, optional numeric context.
- **Outputs:** label, class probabilities, confidence, linked evidence spans.
- **Candidate Architectures:** Lightweight encoder fine-tuning (e.g., DeBERTa-v3-small/base or SciBERT-class encoder).
- **Candidate Public Datasets (to verify licensing & availability in Phase 10 before downloading):**
  - SciFact / SciFact-Open (check exact dataset license & terms prior to use).
  - Internal `HUMAN_VERIFIED` claim/evidence records collected during Phases 7–9.
- **Baselines:** Deterministic exact-number/citation rules; pretrained NLI model; pretrained LLM zero-shot prompt.
- **Metrics:** Macro-F1, per-class Precision/Recall (especially `CONTRADICTED` recall), AUROC, ECE/Brier score.
- **Local Hardware Feasibility:** **Low–Medium (CPU)** for small subset probes; **GPU strongly recommended** for full encoder fine-tuning.
- **Acceptance Criteria:** Beats pretrained zero-shot NLI and matches or exceeds LLM baseline on quarantined scientific claim test set with lower latency/cost.

### 2.3 ResearchForge Experiment Predictor
- **Problem Formulation:** Multi-target tabular regression + uncertainty estimation predicting training duration, peak RAM/VRAM, failure probability, and expected metric range **prior to execution**.
- **Inputs:** architecture family, parameter count, dataset rows/features/classes, optimizer, batch size, epochs, hardware specs, historical run stats.
- **Outputs:** `duration_s` (quantiles q10/q50/q90), `peak_ram_mb` (q50/q90), `peak_vram_mb`, `failure_prob`, `expected_metric_range`, `epistemic_status="PREDICTED"`.
- **Candidate Architectures:** Quantile LightGBM/XGBoost, Random Forest quantile regression, small PyTorch MLP with heteroscedastic/ensemble uncertainty.
- **Data Requirements:** Internal verified experiment logs (`metrics.parquet` + `ResourceSnapshot` history); minimum ~200–1,000 diverse runs before meaningful generalization.
- **Baselines:** Heuristic scaling formulas / historical group median.
- **Metrics:** MAE, RMSE, Pinball loss (quantiles), 80%/90% interval coverage (calibration), AUROC/Brier for failure probability.
- **Local Hardware Feasibility:** **High (CPU)**.
- **Acceptance Criteria:** Lower MAE/Pinball loss than heuristic baseline and calibrated prediction intervals on unseen experiment configs; **never displayed as observed outcomes**.

### 2.4 ResearchForge Debugger
- **Problem Formulation:** Multi-class failure diagnosis + ranked diagnostic action recommendation.
- **Inputs:** sanitized error log, normalized traceback, environment snapshot, code AST summary, dependency list.
- **Outputs:** `failure_category` (e.g., `SYNTAX`, `IMPORT_MISSING`, `SHAPE_MISMATCH`, `OOM`, `NAN_LOSS`, `TIMEOUT`, `PERMISSION_DENIED`), probable root cause, recommended action, confidence.
- **Candidate Architectures:** TF-IDF + linear/LightGBM classifier; small encoder fine-tune once corpus grows.
- **Data Requirements:** Historical verified failures paired with **confirmed resolutions** (`EXECUTION_VERIFIED` or `HUMAN_VERIFIED`).
- **Baselines:** Regex/rule-based traceback classifier; pretrained LLM diagnosis prompt.
- **Metrics:** Macro-F1, Top-3 action recall, downstream repair success rate (when paired with `DebugRepairAgent`).
- **Local Hardware Feasibility:** **High (CPU)** for TF-IDF/GBDT.
- **Acceptance Criteria:** Outperforms rule-based baseline on ambiguous/unseen failure logs and reduces wasted LLM repair retries.

### 2.5 ResearchForge Scientific LLM
See dedicated document: [llm_fine_tuning_strategy.md](file:///c:/Users/vasud/OneDrive/Desktop/ResearchForge%20AI/ResearchForge-AI/docs/phase0/llm_fine_tuning_strategy.md).
- **Local Hardware Feasibility:** **Not feasible for local training** (no CUDA/VRAM); requires external GPU backend in Phase 11.

### 2.6 Scientific Embedding Model
- **Problem Formulation:** Bi-encoder contrastive fine-tuning for scientific literature/evidence retrieval and citation matching.
- **Candidate Base:** Compact open-weight sentence encoder (e.g., 22M–110M params) checked for license compatibility in Phase 10.
- **Baselines:** BM25/TF-IDF; frozen pretrained embedding model (e.g., `bge-small` / MiniLM class).
- **Metrics:** Recall@K, Precision@K, MRR, nDCG@10 on controlled retrieval benchmarks.
- **Local Hardware Feasibility:** **Medium (CPU)** for tiny contrastive sets; **GPU preferred**.
- **Acceptance Criteria:** Statistically significant nDCG@10 / Recall@10 gain over frozen pretrained baseline on held-out scientific queries.

## 3. Versioning, Ablations & Rollback

Every model experiment must record:
- Base model/architecture, hyperparameter config, random seed, dataset version hash, code Git SHA.
- At least one **ablation** (e.g., feature drop, data filtering, or baseline comparison) demonstrating why the model improves over simpler alternatives.
- Safe serialization (`safetensors`, JSON, or restricted internal loader for trusted scikit-learn/LightGBM artifacts with SHA-256 verification).
- Instant rollback to deterministic/pretrained fallback via the Model Registry pointer.

## 4. Key Risks

- **Cold-start data scarcity:** Mitigated by keeping deterministic/pretrained baselines fully operational through Phase 9.
- **Self-reinforcing errors:** Mitigated by excluding unverified `SYNTHETIC_DRAFT` LLM outputs from gold training labels.
- **Overfitting to small internal datasets:** Mitigated by grouped/temporal train-val-test splits and multi-seed uncertainty reporting.
