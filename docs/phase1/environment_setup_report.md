# Environment Setup Report (WP1.2 / WP1.4)

## 1. Revalidated Host Environment
- **OS:** Windows 11 Home Single Language (`10.0.22621`, 64-bit)
- **CPU:** 12th Gen Intel Core i5-1240P (12 cores / 16 threads)
- **RAM:** `15.73 GB` total (**`1.35 GB` free** at Phase 1 revalidation snapshot)
- **Disk (`C:`):** `474.72 GB` total, `120.69 GB` free
- **GPU:** Intel Iris Xe integrated (no NVIDIA GPU / CUDA)
- **Tools:** Python `3.12.8`, `uv 0.11.31`, `git 2.56.1`, `node v20.11.1`, WSL2 Ubuntu
- **Unavailable (Optional / Future):** Docker, Ollama, `nvidia-smi`, CUDA

## 2. Repository & Runtime Paths
- **Repository Root:** `C:\Users\vasud\OneDrive\Desktop\ResearchForge AI\ResearchForge-AI` (local Git initialized on branch `main`; no remote created, no push performed).
- **OneDrive Constraint:** Workspace was **not** relocated automatically. Default runtime directories use `platformdirs` outside OneDrive:
  - `RF_DATA_DIR`: `%LOCALAPPDATA%\ResearchForgeAI\data` (SQLite DB under `db/researchforge.sqlite`)
  - `RF_ARTIFACT_DIR`: `%LOCALAPPDATA%\ResearchForgeAI\data\artifacts`
  - `RF_LOG_DIR`: `%LOCALAPPDATA%\ResearchForgeAI\logs`
  - `RF_CACHE_DIR`: `%LOCALAPPDATA%\ResearchForgeAI\cache`
  - `RF_CONFIG_DIR`: `%LOCALAPPDATA%\ResearchForgeAI\config`

### Optional Manual Relocation Instructions
To move the repository outside OneDrive later (only after your approval):
```powershell
Copy-Item -Recurse "C:\Users\vasud\OneDrive\Desktop\ResearchForge AI\ResearchForge-AI" "C:\Users\vasud\Projects\ResearchForge-AI"
Set-Location "C:\Users\vasud\Projects\ResearchForge-AI"
uv sync --locked --dev
```

## 3. Isolated Environment
Managed exclusively via `uv` (`.venv/` + `uv.lock`). Global Python 3.12 site-packages were **not** modified.
