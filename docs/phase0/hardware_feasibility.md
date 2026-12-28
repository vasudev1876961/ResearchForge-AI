# ResearchForge AI — Hardware Feasibility Assessment (WP0.7)

> [!NOTE]
> All compute times, memory footprints, and throughput figures below are **engineering estimates** based on inspected hardware specs (Intel Core i5-1240P, 15.73 GB RAM with 2.13 GB free at snapshot, no discrete GPU, 120.51 GB free disk). No runtime benchmarks were executed during Phase 0.

## 1. Hardware Profile Summary

- **CPU:** Intel Core i5-1240P (12 physical cores / 16 threads, mobile TDP)
- **RAM:** 15.73 GB total (snapshot free RAM: **2.13 GB** — target closing background apps before heavy workloads to reclaim ~8–10 GB)
- **GPU / VRAM:** Intel Iris Xe integrated graphics only; **0 GB dedicated VRAM**, **no CUDA**
- **Storage:** 120.51 GB free on `C:` (NTFS)
- **Virtualization:** WSL2 (Ubuntu) configured; Docker/Podman absent

## 2. Feasibility Matrix by Workload

| Workload | Feasibility | Execution Mode | Estimated Memory Need | Recommended Strategy |
|---|---|---|---|---|
| **Core Platform / FastAPI / CLI / Tests** | **High** | Local CPU | 0.2–0.8 GB RAM | Run directly on local Python 3.12 (`uv` venv) |
| **React + Vite Web Dashboard Dev** | **High** | Local CPU | 0.5–1.5 GB RAM | Node v20.11.1 is already available |
| **Local Vector DB (Qdrant local/embedded) & NetworkX** | **High** | Local CPU | 0.2–1.0 GB RAM | Use Qdrant on-disk local mode for <500k vectors; avoid running extra server daemons until needed |
| **Classical ML (scikit-learn, XGBoost, LightGBM, Optuna)** | **High** | Local CPU | 0.5–4.0 GB RAM | Primary engine for Router, Experiment Predictor, and MVP benchmark |
| **Statistical Analysis (SciPy, Statsmodels)** | **High** | Local CPU | <0.5 GB RAM | Fast and exact on local CPU |
| **Small PyTorch Training (tabular MLP, tiny CNN)** | **Medium** | Local CPU | 1–4 GB RAM | Viable for smoke tests and small datasets (e.g., MNIST/tabular/tiny synthetic) |
| **ConvNeXt on FER-class vision datasets** | **Low (CPU)** | Offload to GPU | 4–8+ GB VRAM | Too slow for multi-seed ConvNeXt studies on CPU-only; use remote/cloud GPU backend |
| **Small Transformer Fine-Tuning (e.g., DeBERTa-small / SciBERT)** | **Low–Medium** | CPU (tiny) / GPU (full) | 4–12 GB RAM (CPU) | Feasible for small subsets / LoRA probes on CPU, but **GPU strongly recommended** for full SciFact training |
| **Scientific Embedding Fine-Tuning (MiniLM / bge-small)** | **Medium** | CPU (small) / GPU (preferred) | 2–6 GB RAM | Contrastive fine-tuning on small pairs possible on CPU; batch sizes will be constrained |
| **Local Pretrained LLM Inference (1B–3B, 4-bit quantized)** | **Medium** | Local CPU (Ollama/llama.cpp) | 1.5–3.5 GB RAM | Viable **if** background RAM usage is reduced below ~6 GB |
| **Local Pretrained LLM Inference (7B–8B, 4-bit quantized)** | **Low** | Local CPU | 5–7 GB RAM | Tight on 15.73 GB RAM when OS + IDE are open; slow token generation (est. low single-digit tok/s) |
| **Local LLM Fine-Tuning (LoRA)** | **Not Practical** | Cloud/Remote GPU | 8–24+ GB VRAM | Prohibitively slow on CPU; defer to rented/free GPU (e.g., T4/L4/A100) when Phase 11 starts |
| **Local LLM Fine-Tuning (QLoRA + `bitsandbytes`)** | **Not Feasible** | Cloud/Remote GPU | CUDA required | Standard `bitsandbytes` NF4 QLoRA requires CUDA; unsupported on Intel Iris Xe |
| **Docker-based Sandboxed Execution** | **Blocked (Software)** | WSL2 + Docker (future) | ~1–3 GB RAM overhead | Install Docker Engine inside WSL2 Ubuntu (lighter than Docker Desktop) or Docker Desktop in Phase 4 |

## 3. Storage Budget Plan (120.51 GB Free)

To prevent disk exhaustion, ResearchForge AI should enforce a configurable `RF_DATA_DIR` outside OneDrive and track soft/hard quotas:

| Bucket | Recommended Soft Cap | Notes |
|---|---|---|
| Source code, `.venv`, `node_modules` | 5 GB | `uv` cache deduplication helps minimize bloat |
| Literature corpus & SQLite/Qdrant local storage | 10 GB | Metadata, parsed markdown, embeddings |
| Experiment datasets & artifacts | 25 GB | Enforced via Resource Manager disk guard |
| Local quantized LLM weights (optional, 1–3 models) | 10 GB | 1B–3B Q4 models (~1–2.5 GB each) |
| Safety buffer for OS/WSL2/paging | **≥ 50 GB** | Critical for Windows 11 stability and virtual memory |

## 4. CPU-Only Fallback Architecture Requirement

Because the primary development machine lacks CUDA:

1. **Every core module and test must run with zero GPU dependency.**
2. **Every PyTorch training script must expose `--device auto|cpu|cuda`** with explicit precision fallback (`fp32` on CPU, `bf16`/`fp16` on CUDA).
3. **LLM calls must be abstractable** so developers can use:
   - Deterministic mock providers in CI/tests,
   - Optional local Ollama (small quantized models) for offline demos,
   - Optional cloud LLM APIs (with strict token/cost budgets) for complex reasoning,
   - Remote GPU workers (future Phase 5/11 adapter) for heavy DL training and LLM fine-tuning.
4. **MVP Benchmark Selection** must be strictly CPU-feasible (minutes, not hours) — see `mvp_definition.md`.

## 5. Recommended Hardware Upgrade / Offload Triggers

- **Immediate (Free):** Close background apps to free RAM; relocate working repository/data directory outside OneDrive; install Docker Engine inside WSL2 before Phase 4 sandboxing.
- **For Phase 10 (SciFact / Embeddings) & Phase 11 (LLM Fine-Tuning):** Budget access to an on-demand NVIDIA GPU (16–24 GB VRAM, e.g., T4/L4/3090/4090 class) rather than forcing multi-hour CPU runs.
- **Optional Long-Term:** Upgrade RAM to 32 GB if running Docker + IDE + local 7B–8B quantized LLM + web stack simultaneously.
