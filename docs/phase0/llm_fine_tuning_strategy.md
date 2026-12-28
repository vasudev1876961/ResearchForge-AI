# ResearchForge AI — Scientific LLM Fine-Tuning Strategy (WP0.4 / Section 6.5)

## 1. Scope & Honest Feasibility Assessment

- **Training a foundation model from scratch is explicitly out of scope.**
- **Local fine-tuning on the inspected laptop (`i5-1240P`, 15.73 GB RAM, no NVIDIA GPU/CUDA) is NOT practically feasible** for 1B–8B language models, and `bitsandbytes` QLoRA requires CUDA.
- Therefore, Phase 11 will execute fine-tuning on an **optional remote/cloud NVIDIA GPU worker** (minimum 16–24 GB VRAM recommended), while data preparation, formatting, validation, and prompt evaluation run locally on CPU.

## 2. Target Scientific Capabilities

A fine-tuned small open-weight model (`ResearchForge Scientific LLM`) should specialize in **structured, schema-grounded tasks** rather than open-ended knowledge memorization:
1. Extracting structured paper summaries (methods, datasets, metrics, limitations).
2. Formulating testable, falsifiable hypotheses grounded in provided gap summaries.
3. Producing valid `ExperimentPlan` JSON adhering strictly to Pydantic schemas.
4. Interpreting structured metric/statistics bundles accurately without inventing numbers.
5. Drafting concise, citation-tagged scientific report sections constrained to verified facts.

## 3. Candidate Model Selection Criteria

Do **not** pick a base model solely by parameter count or hype. Evaluate candidates (e.g., 1.5B–8B instruction-tuned open-weight families available at Phase 11 start) against:
- **License:** Permissive open-weight license compatible with open-source project goals (check commercial/redistribution clauses).
- **Context Length:** ≥ 8k–32k tokens to hold literature chunks + structured experiment configs.
- **VRAM Fit:** Fits in 16–24 GB VRAM under QLoRA/LoRA with gradient checkpointing.
- **Quantized Inference Fit:** Exportable to GGUF Q4 for optional local CPU inference via Ollama/llama.cpp after fine-tuning.
- **Zero-Shot Baseline Score:** Strong starting performance on ResearchForge's structured task benchmark before investing compute.

## 4. Training Methodology Progression

1. **Stage A — Supervised Fine-Tuning (SFT) with LoRA / QLoRA:**
   - Primary method using `transformers` + `peft` + `accelerate` (and `trl` / `bitsandbytes` on CUDA worker).
   - Train only on curated, **verified** structured input/output pairs (`HUMAN_VERIFIED` or `EXECUTION_VERIFIED`).
   - Preserve exact prompt templates, tokenizer version, dataset SHA-256, and random seed.
2. **Stage B — Preference Optimization (DPO/ORPO) — Conditional:**
   - Attempt **only** if sufficient high-quality human preference pairs (chosen vs. rejected) are collected during real usage (Phase 9+). Do not manufacture synthetic preference pairs as ground truth.
3. **Stage C — Quantized Inference Export (Optional):**
   - Merge LoRA adapter (if justified), evaluate accuracy drop after 4-bit/8-bit quantization, and verify local CPU inference speed/RAM before recommending local use.

## 5. Evaluation & Acceptance Protocol

Compare fine-tuned model against **both**:
1. Untuned base open-weight model (same prompt template).
2. Larger pretrained API/local baseline (reference ceiling).
3. Deterministic templates where applicable.

**Metrics:** JSON schema-validity rate, citation-preservation rate, numeric fidelity (zero hallucinated metrics), task-specific rubric score (blind human eval on held-out prompts), token efficiency, and inference latency.

**Acceptance Gate:** Must show statistically meaningful improvement over the untuned base model on quarantined scientific workflow tasks without increasing unsupported/hallucinated claims.
