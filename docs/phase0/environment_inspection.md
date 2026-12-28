# ResearchForge AI — Environment Inspection Report (WP0.1)

**Inspection Timestamp:** 2026-12-27 (local inspection via Windows PowerShell 5.1)  
**Inspection Mode:** Read-only (no software installed, no settings modified, no credentials accessed, no models downloaded)

## 1. Executive Summary

The development host is a **CPU-first, Windows 11 laptop** with a 12th Gen Intel Core i5-1240P (12 cores / 16 threads), 15.73 GB RAM (only 2.13 GB free at inspection time), 120.51 GB free NVMe/SSD space on `C:`, and **no discrete GPU or CUDA** (integrated Intel Iris Xe Graphics only). Python 3.12.8, `uv`, `Poetry`, `git`, Node.js 20, WSL2 (Ubuntu), and standard code quality tools (`ruff`, `mypy`, `pytest`) are already installed. However, **Docker, Ollama, LM Studio, and CUDA tooling are not installed**, and there are **global Python package version mismatches** (`torchaudio 2.11.0` vs. `torch 2.2.2`, and `transformers 4.38.2` vs. `sentence-transformers 5.1.2`). Additionally, the workspace resides inside **OneDrive**, which creates sync/locking risks for virtual environments, SQLite databases, and ML artifacts.

## 2. Workspace Status

| Check | Result |
|---|---|
| Active Workspace Path | `c:\Users\vasud\OneDrive\Desktop\ResearchForge AI` |
| Initial Contents | Empty directory (0 files/folders prior to Phase 0 documentation creation) |
| Git Repository Initialized | **No** (`git status` returned `fatal: not a git repository`) |
| Cloud Sync Path Warning | **Yes — path is inside `OneDrive\Desktop`** |

> [!WARNING]
> **OneDrive Path Risk:** Storing `.venv`, `node_modules`, SQLite WAL databases, Git objects, or multi-GB datasets/checkpoints inside a OneDrive-synced folder frequently causes file locking errors, corruption of database WAL files, slow I/O, and excessive bandwidth usage. Before Phase 1 development, relocate the active repository (or configure excluded build/data roots via environment variables such as `RF_DATA_DIR` outside OneDrive).

## 3. Operating System and Hardware Specifications

| Component | Measured Value | Notes |
|---|---|---|
| **OS Caption** | Microsoft Windows 11 Home Single Language | Home edition lacks Hyper-V management console / Windows Sandbox |
| **OS Version / Build** | `10.0.22621` (Build `22621`), 64-bit | Windows 11 22H2 |
| **CPU Model** | `12th Gen Intel(R) Core(TM) i5-1240P` | Hybrid P-core/E-core mobile processor |
| **Cores / Logical Processors** | `12` cores / `16` logical processors | Max reported base clock: `1700 MHz` |
| **Total System RAM** | `15.73 GB` | Typical laptop configuration |
| **Free System RAM (at snapshot)** | **`2.13 GB`** | High background memory utilization during inspection |
| **System Drive (`C:`)** | `474.72 GB` total, **`120.51 GB` free** (NTFS) | Sufficient for code + small datasets; tight for large LLM weights |
| **GPU** | `Intel(R) Iris(R) Xe Graphics` | Integrated GPU (no dedicated VRAM) |
| **GPU Driver Version** | `32.0.101.6874` | Intel driver |
| **Reported VRAM (`AdapterRAM`)** | `2048 MB` (CIM reported) | Shared system memory, not discrete HBM/GDDR VRAM |
| **NVIDIA `nvidia-smi`** | **NOT FOUND** | No NVIDIA GPU driver present |
| **CUDA `nvcc`** | **NOT FOUND** | No CUDA toolkit installed |

## 4. Python Installations and Tooling

### 4.1 Python Runtimes

| Version | Path | Default |
|---|---|---|
| **Python 3.12.8** | `C:\Users\vasud\AppData\Local\Programs\Python\Python312\python.exe` | Yes (`py -0p` default `*`) |
| **Python 3.11** | `C:\Users\vasud\AppData\Local\Programs\Python\Python311\python.exe` | No |
| **Python 3.9** | `C:\Program Files\WindowsApps\PythonSoftwareFoundation.Python.3.9_3.9.3568.0_x64__qbz5n2kfra8p0\python3.9.exe` | No |

### 4.2 Environment & Quality Tools

| Tool | Status | Path / Version |
|---|---|---|
| `uv` | Installed | `0.11.31` (`C:\Users\vasud\.local\bin\uv.exe`) |
| `poetry` | Installed | `2.2.1` |
| `pip` | Installed | Python 3.12 Scripts |
| `ruff` | Installed | `0.14.3` |
| `mypy` | Installed | `2.1.0` (compiled: yes) |
| `pytest` | Installed | `9.0.3` |
| `conda` / `mamba` / `pipx` | **NOT FOUND** | Not installed |

### 4.3 Relevant Packages in Global Python 3.12

Only read-only inspection via `python -m pip list` (filtered to project-relevant packages) was performed. No packages were imported or upgraded.

| Category | Installed Packages & Versions |
|---|---|
| Core / Web / CLI | `fastapi 0.120.2`, `uvicorn 0.38.0`, `pydantic 2.11.10`, `pydantic_core 2.33.2`, `SQLAlchemy 2.0.38`, `typer 0.20.0`, `rich 14.3.3`, `httpx 0.28.1`, `loguru 0.7.3`, `psutil 5.9.8` |
| Agentic / Graphs | `langgraph 1.2.14`, `langchain-core 1.6.9`, `langgraph-checkpoint 4.2.0`, `networkx 3.4.2` |
| Data / Classical ML / Stats | `numpy 1.26.4`, `pandas 2.2.3`, `polars 1.43.2`, `pyarrow 19.0.1`, `scikit-learn 1.6.1`, `scipy 1.14.1`, `statsmodels 0.14.5`, `xgboost 3.0.5`, `lightgbm 4.6.0` |
| Deep Learning / NLP | `torch 2.2.2`, `torchvision 0.17.2`, `torchaudio 2.11.0`, `transformers 4.38.2`, `accelerate 0.27.2`, `sentence-transformers 5.1.2` |
| Testing / QA | `pytest 9.0.3`, `pytest-mock 3.15.1`, `ruff 0.14.3`, `mypy 2.1.0` |
| **Not Found in Filter** | `peft`, `trl`, `bitsandbytes`, `optuna`, `mlflow`, `qdrant-client`, `structlog` |

> [!CAUTION]
> **Detected Global Dependency Conflicts (MUST use an isolated venv in Phase 1):**
> 1. `torchaudio 2.11.0` vs. `torch 2.2.2` / `torchvision 0.17.2` — major version mismatch.
> 2. `sentence-transformers 5.1.2` vs. `transformers 4.38.2` — potential API incompatibility.
> Phase 1 **must** create a clean, locked virtual environment using `uv` rather than relying on the global Python 3.12 site-packages.

## 5. Development, Containerization, and Local AI Infrastructure

| Tool | Status | Details |
|---|---|---|
| `git` | Installed | `2.56.1.windows.2` |
| `node` | Installed | `v20.11.1` |
| `npm` | Installed | `10.5.0` |
| `pnpm` / `yarn` | **NOT FOUND** | Use `npm` initially or add later if needed |
| `wsl` | Installed | **WSL2**, default distro: `Ubuntu` |
| `docker` | **NOT FOUND** | CLI missing; `C:\Program Files\Docker\Docker\Docker Desktop.exe` does not exist |
| `podman` | **NOT FOUND** | Not installed |
| `ollama` | **NOT FOUND** | CLI missing; `%LOCALAPPDATA%\Programs\Ollama\ollama.exe` does not exist |
| `LM Studio` | **NOT FOUND** | Executable not present at default path |
| `HF Cache` | Present | `~/.cache/huggingface` directory exists (contents not inspected) |
| `code` (VS Code) | Installed | `C:\Program Files\Microsoft VS Code\bin\code.cmd` |
| `java` | Installed | Microsoft JDK `17.0.20` |
| `gcc` | Installed | MinGW (`C:\MinGW\bin\gcc.exe`) |
| `gh`, `rustc`, `cargo`, `go`, `cmake`, `cl` | **NOT FOUND** | Not required for MVP |

## 6. Unverified / Incomplete Inspection Checks

The following items were **not** verified during Phase 0 because doing so would violate read-only/non-intrusive constraints or the tools are absent:

1. **WSL2 internal environment** (Linux kernel, disk usage, installed Python/Docker inside Ubuntu) — not probed to avoid booting a WSL VM unnecessarily.
2. **Hugging Face cache contents** — directory existence confirmed only; not listed to avoid inspecting user caches.
3. **Actual CPU thermal throttling / sustained memory bandwidth** — no benchmark executed during Phase 0.
4. **Intel Iris Xe OpenVINO / DirectML / IPEX acceleration** — drivers exist, but compute backends were not tested or installed.
5. **Network connectivity / API reachability** (arXiv, OpenAlex, Semantic Scholar, Crossref) — not probed in Phase 0.
6. **Hardware virtualization BIOS flag** — inferred likely enabled because WSL2 is configured as Default Version 2, but not independently verified via BIOS/hypervisor query.

## 7. High-Level Feasibility Implications

| Capability | Local Feasibility | Primary Constraint |
|---|---|---|
| Core Platform, API, CLI, Web Dev | **HIGH** | Clean isolated venv; move data/venv out of OneDrive |
| Classical ML & Statistical Modeling | **HIGH** | 12-core CPU is strong for scikit-learn/XGBoost/LightGBM on small–medium data |
| Small Neural Network / Transformer Fine-Tuning | **LOW–MEDIUM (CPU-only)** | Slow without CUDA; restricted to tiny models (e.g., DistilBERT/MiniLM/small tabular MLPs) |
| Local LLM Inference | **LOW–MEDIUM (small quantized only)** | Requires installing Ollama/llama.cpp; 1–4B Q4 models fit when free RAM is available |
| Local LLM Fine-Tuning (LoRA/QLoRA) | **NOT FEASIBLE LOCALLY (GPU required)** | No NVIDIA GPU/CUDA; `bitsandbytes` QLoRA requires CUDA; use optional cloud GPU for Phase 11 |
| Sandboxed Execution (Docker) | **BLOCKED until Docker installed** | Neither Docker nor Podman is currently installed; Windows Home lacks Windows Sandbox |
