# Frontend & Backend Dependency Proposal — Phase 10.2.7

**Zero unapproved packages were installed.** Node `v20.11.1` and npm `10.5.0` are present locally; `fastapi`/`uvicorn`/`starlette` are not currently installed.

The live **ResearchForge AI Platform** runs **immediately with zero installs** using `src/researchforge/api/` (stdlib `ThreadingHTTPServer` + modular ES6/CSS SPA). To migrate to the scaffolded `frontend/` React + TypeScript + Vite build and FastAPI backend, approve:

- **Backend (optional upgrade):** `uv add fastapi uvicorn` (~15 MB, MIT/BSD-3-Clause)
- **Frontend (`frontend/package.json`):** `cd frontend && npm install` (~140 MB, MIT): `react`, `react-dom`, `react-router-dom`, `@tanstack/react-query`, `lucide-react`, `typescript`, `vite`, `@vitejs/plugin-react`, `tailwindcss`, `postcss`, `autoprefixer`.
