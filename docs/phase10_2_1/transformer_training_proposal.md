# Transformer Verifier Training Proposal — Phase 10.2.1 (Gate 16)

**Status:** Proposal only. **No model weights downloaded, no neural dependencies installed, no training started.**

## 1. Candidate Comparison

| Candidate | Hub Identifier | License | Params | Est. Download | CPU Feasibility (i5-1240P, ~16 GB RAM) | GPU / VRAM (If Used) | Est. 3-Epoch Runtime (868 train pairs) | Checkpoint Size |
|---|---|---|---:|---:|---|---|---|---:|
| **DistilBERT** | `distilbert/distilbert-base-uncased` | Apache-2.0 | 66M | ~268 MB | Feasible (slow) | ≥4 GB VRAM | ~12–20 min CPU / ~1–2 min GPU | ~260 MB |
| **BERT-base** | `google-bert/bert-base-uncased` | Apache-2.0 | 110M | ~440 MB | Marginal (RAM tight) | ≥6 GB VRAM | ~25–40 min CPU / ~2 min GPU | ~430 MB |
| **SciBERT** | `allenai/scibert_scivocab_uncased` | Apache-2.0 | 110M | ~440 MB | Marginal (RAM tight) | ≥6 GB VRAM | ~25–40 min CPU / ~2 min GPU | ~430 MB |
| **DeBERTa-v3-small** | `microsoft/deberta-v3-small` | MIT | 44M backbone (+ vocab) | ~280 MB | Feasible (slow) | ≥4 GB VRAM | ~20–35 min CPU / ~2 min GPU | ~280 MB |

*Note: Exact model revisions and SHA-256 digests must be pinned at download time under separate user authorization.*

## 2. Proposed Training & Calibration Protocol (Requires Separate Approval)
- **Dataset:** Official SciFact `train` only (`868` records), grouped by `claim_id`; official `dev` (`321`) held out for model selection & temperature scaling; frozen 60-case ResearchForge benchmark held out for final one-shot check.
- **Dependencies Required (Not Installed):** `torch`, `transformers`, `sentencepiece` (for DeBERTa-v3-small).
- **Proposed Hyperparameters:** `epochs=3`, `batch_size=8` (CPU) / `16` (GPU), `grad_accum=2`, `max_seq_len=256`, `lr=2e-5` (AdamW, linear warmup 10%, weight decay 0.01), early stopping on `dev` Macro F1 (patience 2).
- **Calibration Protocol:** Post-hoc temperature scaling fitted on held-out `dev` logits; report Brier score, ECE, selective risk, and AURC.
- **Recommended First Pilot:** `distilbert/distilbert-base-uncased` or `allenai/scibert_scivocab_uncased` (preferred scientific vocabulary if GPU/Colab available).
