# Transformer Model Comparison & Training Proposal — Phase 10.2.4

## Verified Local Hardware (`hardware_capability_report.json`)
- **CPU:** `12th Gen Intel(R) Core(TM) i5-1240P` (`12` cores / `16` logical)
- **RAM:** `15.73 GB` total (**`1.66 GB` free** at inspection)
- **GPU:** `Intel(R) Iris(R) Xe Graphics` (integrated, **no NVIDIA/CUDA**)
- **Disk:** `114.16 GB` free on `C:`
- **Verdict:** **Local transformer fine-tuning is NOT feasible** with `1.66 GB` free RAM and no CUDA GPU. Use an approved external GPU environment (e.g. cloud/Colab).

| Candidate | Hub ID | License | Params | Est. VRAM | Proposed Hyperparameters |
|---|---|---|---:|---:|---|
| **SciBERT (Recommended)** | `allenai/scibert_scivocab_uncased` | Apache-2.0 | 110M | ≥6 GB | `epochs=3`, `lr=2e-5`, `max_len=256`, `bs=16`, `wd=0.01` |
| **DeBERTa-v3-small** | `microsoft/deberta-v3-small` | MIT | 44M backbone | ≥4 GB | `epochs=3`, `lr=2e-5`, `max_len=256`, `bs=16`, `wd=0.01` |
| **DistilBERT** | `distilbert/distilbert-base-uncased` | Apache-2.0 | 66M | ≥4 GB | `epochs=3`, `lr=3e-5`, `max_len=256`, `bs=16`, `wd=0.01` |
| **MiniLM** | `microsoft/MiniLM-L12-H384-uncased` | MIT | 33M | ≥3 GB | `epochs=4`, `lr=3e-5`, `max_len=256`, `bs=32`, `wd=0.01` |

*No model weights downloaded. No PyTorch/transformers/CUDA packages installed.*
