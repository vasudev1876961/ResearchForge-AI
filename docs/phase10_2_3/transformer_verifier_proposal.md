# Compact Transformer Verifier Proposal — Phase 10.2.3

**Prerequisite:** Fix the `INSUFFICIENT_EVIDENCE` empty-evidence shortcut first by pairing `NO_INFO` claims with non-empty BM25/TF-IDF retrieved distractor abstracts from the SciFact corpus.

| Candidate | Hub ID | License | Params | Est. VRAM / RAM | Est. 3-Epoch Time (GPU / i5-1240P CPU) |
|---|---|---|---:|---|---|
| **DistilBERT** | `distilbert/distilbert-base-uncased` | Apache-2.0 | 66M | ≥4 GB VRAM / ~3 GB RAM | ~1–2 min / ~12–20 min |
| **SciBERT** | `allenai/scibert_scivocab_uncased` | Apache-2.0 | 110M | ≥6 GB VRAM / ~4.5 GB RAM | ~2 min / ~25–40 min |
| **DeBERTa-v3-small** | `microsoft/deberta-v3-small` | MIT | 44M backbone | ≥4 GB VRAM / ~3 GB RAM | ~2 min / ~20–35 min |

**Recommended:** `allenai/scibert_scivocab_uncased` cross-encoder (if GPU/Colab authorized) with `epochs=3`, `lr=2e-5`, `max_seq_len=256`, `batch_size=8` (CPU) / `16` (GPU), temperature scaling on held-out `dev`, and one-shot check on the untouched frozen 60-case benchmark. **No weights downloaded, no PyTorch installed.**
