# Verifier Training Readiness & Next Manual Gate — Phase 10.2.4

- **Dataset v2 (`scifact-v2-bm25-full-abstract`):** **READY FOR HUMAN REVIEW** (`564` gold + `304` weak unreviewed negatives in train; `0` empty evidence).
- **Do NOT treat weak negatives as gold evaluation labels:** Review `annotation_review_queue.csv` before any gold 3-class evaluation or transformer fine-tuning.
- **Local Transformer Feasibility:** **NOT feasible on local host** (`i5-1240P`, `1.66 GB` free RAM, no NVIDIA/CUDA). Use an approved external GPU environment for `allenai/scibert_scivocab_uncased` cross-encoder training.
- **No model training or downloads executed.**
