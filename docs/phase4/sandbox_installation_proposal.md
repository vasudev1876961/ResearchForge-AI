# Sandbox Installation Proposal (WP4.6 — Awaiting Explicit Approval)

**Status:** **PENDING USER APPROVAL — NOTHING INSTALLED**

## 1. Inspected State (Read-Only)
- **OS:** Windows 11 Home (`10.0.22621`)
- **WSL2:** `Ubuntu` distro present (`STATE: Stopped`, `VERSION: 2`)
- **Docker CLI / Podman CLI:** `NOT FOUND`
- **Free RAM:** `3.82 GB` of `15.73 GB`

## 2. Recommended Option: Docker Engine inside WSL2 Ubuntu (NOT Docker Desktop)
- **Why:** Lighter RAM overhead than Docker Desktop on a `15.73 GB` laptop; avoids commercial desktop licensing terms; native Linux cgroups v2 & namespaces.
- **Components (if approved later):** `docker.io` / official Docker CE Engine inside existing WSL2 `Ubuntu`, plus building `docker/Dockerfile.sandbox` (`python:3.12-slim` pinned by SHA-256 digest + `numpy`, `scipy`, `pandas`, `scikit-learn`, `joblib`).
- **Estimated Footprint:** ~300–500 MB download; ~1–1.5 GB disk (engine + slim scientific image); ~200–400 MB idle daemon RAM inside WSL2.
- **Privileges / Changes:** Requires `sudo` inside WSL2 Ubuntu to install packages and enable the service. No Windows firewall rules or Docker socket mounts into experiment containers.
- **Rollback:** `sudo apt purge docker-ce docker-ce-cli containerd.io` and `docker image rm`.
- **Alternatives:** Rootless Podman in WSL2; dedicated remote Linux GPU/CPU VM worker (Phase 5/11).
- **Authoritative Docs:** https://docs.docker.com/engine/install/ubuntu/

**Do NOT run arbitrary generated code on the host while this proposal awaits approval.**
