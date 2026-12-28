# ResearchForge AI — Execution Architecture (WP0.3 / Section 8)

## 1. Execution Backend Abstraction

All experimental runs execute through `ExecutionBackend`, allowing safe progression across hardware capabilities:

| Backend | Target Phase | Isolation Level | Host Support (Inspected) | Allowed Workloads |
|---|---|---|---|---|
| `VettedLocalSubprocessBackend` | Phase 4 (MVP) | Process working-dir, restricted env vars, timeout, resource monitor (**NOT a security sandbox**) | Ready (Python 3.12 `uv` venv) | **Only** vetted, statically approved templates with explicit human approval |
| `DockerWSL2Backend` | Phase 4 (Hardening) | Container filesystem, non-root user, read-only rootfs, dropped caps, `--network=none` default, cgroup CPU/RAM limits | **Blocked:** Docker not installed (WSL2 Ubuntu is available) | Arbitrary/LLM-generated Python scripts after static check + approval |
| `RemoteWorkerBackend` | Phase 5 / 11 | Remote isolated GPU container/VM over authenticated channel | Future external GPU host | Heavy DL (ConvNeXt, transformers) and LoRA/QLoRA fine-tuning |

> [!WARNING]
> **Windows 11 Home Note:** Windows Sandbox is unavailable on Home edition, and Docker/Podman are not currently installed. Until Docker Engine (inside WSL2 Ubuntu) is installed and hardened, **arbitrary LLM-generated code must NOT execute autonomously**.

## 2. Execution Lifecycle

1. **Plan & Config Freeze:** Serialize config, seeds, dataset hashes, and declared dependency list.
2. **Static Pre-Flight (`CodeValidation`):** AST syntax check, import allowlist check, secret scan, prohibited call scan (`eval`, `exec`, `os.system`, arbitrary socket/network calls when disabled), optional `ruff`/`mypy`.
3. **Human Approval Gate:** Required before first execution of generated code, any dependency install, external dataset download, or run exceeding configured compute threshold.
4. **Workspace Materialization:** Create isolated run directory under `$RF_DATA_DIR/experiments/<exp_id>/<run_id>/` with minimal env vars (no host API keys/tokens leaked into child env).
5. **Resource Guarded Execution:** Launch process, attach `psutil` monitor (CPU%, RSS RAM, disk delta; `nvidia-smi`/PyTorch CUDA stats when GPU exists), enforce wall-clock timeout and soft/hard memory caps.
6. **Live Capture & Checkpointing:** Stream redacted stdout/stderr to log files; periodically snapshot metrics (`metrics.parquet`) and checkpoints.
7. **Termination / Cancellation:** Graceful `SIGTERM` → grace window → `SIGKILL` (Windows: process tree kill). Record explicit terminal status (`SUCCEEDED`, `FAILED`, `TIMEOUT`, `RESOURCE_LIMIT_EXCEEDED`, `CANCELLED`).
8. **Post-Run Artifact Harvest:** Compute SHA-256 of every output artifact, register in SQLite/CAS, and generate `repro_manifest.json`.

## 3. Resource Enforcement Defaults (Tuned for Host)

Because the inspected laptop has `15.73 GB` RAM (only `2.13 GB` free at snapshot) and `120.51 GB` free disk:
- Default single-run RAM cap: **2.0 GB** (configurable; warns at 80%).
- Default wall-clock timeout: **300 s** for MVP experiments.
- Default disk free-space floor: **50 GB** minimum (blocks downloads/runs that would breach OS buffer).
- Default network policy for experiment code: **OFF** (datasets downloaded separately via approved connector before execution).
- Default concurrency: **1 active experiment** on CPU-only host to avoid thrashing.

## 4. Failure Recovery & Resumption

- Transient infra/API errors retry with capped exponential backoff.
- Crashed or cancelled runs preserve partial logs/metrics and never silently overwrite prior runs.
- Multi-seed studies checkpoint per completed seed so interrupted sweeps resume only missing seeds.
