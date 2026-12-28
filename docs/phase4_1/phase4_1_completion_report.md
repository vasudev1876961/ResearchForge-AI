# Phase 4.1 Completion Report

- **Infrastructure Readiness:** **OPERATIONAL AND VALIDATED**
- **Real Execution Readiness:** **ENABLED UNDER VALIDATED POLICY** (via `WslDockerRunner` + hardened pinned `researchforge-sandbox:phase4.1` image; arbitrary LLM-generated code remains gated by static AST checks + hash-bound execution approval)
- **Phase 5 Readiness:** **READY FOR PHASE 5**

## 1. Installed Infrastructure & Image Provenance
- **WSL2 Distro:** `Ubuntu 24.04.1 LTS (Noble Numbat)`, Kernel `6.18.33.2-microsoft-standard-WSL2`, `systemd` active, `cgroup2fs` (cgroups v2).
- **Docker Engine CE:** `29.10.2` (API `1.57`), `containerd v2.4.3`, `runc 1.5.3`, `CgroupDriver=systemd`, `StorageDriver=overlayfs`, `SecurityOptions=[name=seccomp,profile=builtin name=cgroupns]`.
- **Base Image (digest-pinned):** `python@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76`.
- **Built Sandbox Image:** `researchforge-sandbox:phase4.1`
  - Image ID: `sha256:839eca84b3be8ddef21d799967a87541d2cb63da8666ca38a6a75eea2fa114a1`
  - Size: `652,481,375` bytes (~`622 MiB`)
  - Runtime user: `65534:65534` (non-root)
  - Installed packages (`pip freeze`): `joblib==1.4.2`, `numpy==2.2.3`, `pandas==2.2.3`, `python-dateutil==4.0.0`, `pytz==2026.6`, `scikit-learn==1.6.1`, `scipy==1.15.2`, `threadpoolctl==3.8.0`, `tzdata==2026.6`.
- **Disk Delta (Physical `C:`):** `117.32 GB` free → `115.58 GB` free (`-1.74 GB` net).
- **Host RAM Note:** Snapshot free RAM dropped to `1.40 GB` of `15.73 GB` while WSL2 was active; shut down idle WSL2 VM when not running experiments.

## 2. Verified Runtime Isolation Matrix (Real Container Output)
| Control | Observed Value | Status |
|---|---|---|
| Non-root identity | `uid=65534`, `gid=65534` | **Enforced & Verified** |
| Read-only rootfs | `rootfs_readonly=true` | **Enforced & Verified** |
| Network disabled (`--network=none`) | `network_blocked=true` | **Enforced & Verified** |
| All Linux capabilities dropped | `CapEff=0000000000000000` | **Enforced & Verified** |
| `no-new-privileges` | `NoNewPrivs=1` | **Enforced & Verified** |
| Seccomp filter | `Seccomp=2` | **Enforced & Verified** |
| No Docker socket | `docker_sock_exists=false` | **Enforced & Verified** |
| Writable `noexec` `/tmp` tmpfs | `tmpfs_writable=true`, `tmpfs_noexec=true` | **Enforced & Verified** |

## 3. Real Scientific Computation & Reproducibility
- **Deterministic NumPy:** `[[1,2],[3,4]] @ [[5,6],[7,8]] = [[19.0, 22.0], [43.0, 50.0]]`, `det(A) = -2.0` (exact match).
- **Real `scikit-learn` Breast Cancer Experiment (`seed=42`, `455` train / `114` test):**
  - `accuracy=0.982456`, `precision=0.986111`, `recall=0.986111`, `f1=0.986111`, `roc_auc=0.99537`
  - `confusion_matrix=[[41, 1], [1, 71]]`
  - `train_seconds=0.006279`, `inference_seconds=0.001792`
  - **2-Run Reproducibility Check:** `REPRO_CONFIG_MATCH=True`, `REPRO_ENV_MATCH=True`, `REPRO_PREDICTIONS_MATCH=True` (`predictions.csv` SHA-256: `e9a5dd731f799914470007001d2905fd4c236a4e1a4f6dde08d7c8e0c3c6b2e7`).

## 4. Residual Risks & Deferred
- Default WSL user remains `root` (per constraint: not modified without separate approval); no non-root user was added to `docker` group.
- Rootless Docker not configured (`newuidmap` absent).
- Host physical RAM pressure (`1.40 GB` free when WSL2 active) requires running at most 1 container at a time (`512 MB` cap).
- Vulnerability scan (e.g., Trivy/Grype) & SBOM export tool not installed; image is **not** claimed vulnerability-free.
- Live LLM inference remains deferred pending separate provider/budget approval.
