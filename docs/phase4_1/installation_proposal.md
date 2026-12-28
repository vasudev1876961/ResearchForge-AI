# Phase 4.1 — Docker Engine Installation Proposal (WP4.1.4 / WP4.1.5)

**Status:** **PENDING EXPLICIT USER APPROVAL — NO SYSTEM CHANGES MADE**

## 1. Target Environment
- **WSL2 Distro:** `Ubuntu 24.04.1 LTS (Noble Numbat)` (`noble`, `x86_64`)
- **Kernel / Init / Cgroups:** `6.18.33.2-microsoft-standard-WSL2` | `systemd` active | `cgroup2fs` (cgroups v2)
- **Official Docs:** https://docs.docker.com/engine/install/ubuntu/

## 2. Exact Proposed Installation Steps (Conventional Rootful Docker CE inside WSL2)
Prefer **Docker Engine CE** inside existing WSL2 Ubuntu (lighter than Docker Desktop, no desktop licensing concerns). **No unverified third-party installer scripts.**

```bash
# 1. Install official prerequisite packages
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg

# 2. Add Docker's official GPG key & apt repository (noble)
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu noble stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

# 3. Install Docker Engine CE + containerd (no Buildx/Compose bloat required, or minimal CLI)
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io

# 4. Enable systemd service (Unix socket ONLY — NO TCP endpoint!)
sudo systemctl enable --now docker
```

## 3. Resource & Footprint Estimates
- **Download size:** ~120–180 MB (Docker CE + `containerd.io`) + ~50 MB (`python:3.12-slim`) + ~150–250 MB (`numpy`, `scipy`, `scikit-learn`, `pandas`, `joblib`). Total ~320–480 MB.
- **Disk usage:** ~1.0–1.5 GB inside WSL2 virtual disk (`955 GB` free inside VHDX, `116.12 GB` free on `C:`).
- **Memory overhead:** ~150–300 MB idle daemon inside WSL2 (`7.0 GiB` available inside WSL2; note host Windows only had **`2.85 GB` free** at snapshot!).

## 4. Security & Privilege Implications (Explicitly Disclosed)
- **Rootful Docker daemon:** Any user with access to the Docker socket (or added to the `docker` group) effectively has **root-equivalent control** inside the WSL2 Ubuntu environment. We will **NOT** expose TCP (`2375`/`2376`), **NOT** mount `/var/run/docker.sock` into containers, and **NOT** automatically add non-root users to the `docker` group.
- **Container hardening:** Every experiment container still runs with `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, `--user=65534:65534`, `--network=none`, `--ipc=none`, `--pids-limit=64`, `--memory=512m`, `--cpus=1.0`, and `noexec` `/tmp` tmpfs.
- **Rootless alternative:** Requires installing `uidmap` (`newuidmap` currently missing) + `docker-ce-rootless-extras`; heavier setup and some cgroup/network quirks in WSL2.
- **Windows-to-WSL integration:** Fixed `wsl.exe -d Ubuntu -- docker run ...` argv list (no `shell=True`, no arbitrary WSL commands exposed to LLMs).

## 5. Rollback Procedure
```bash
sudo systemctl disable --now docker
sudo apt-get purge -y docker-ce docker-ce-cli containerd.io
sudo rm -f /etc/apt/sources.list.d/docker.list /etc/apt/keyrings/docker.asc
sudo rm -rf /var/lib/docker /var/lib/containerd
```

## 6. Actions Requiring Explicit Approval (Gate 3)
Please reply with explicit approval for any/all of:
1. Install Docker Engine CE (`docker-ce`, `docker-ce-cli`, `containerd.io`) inside WSL2 `Ubuntu 24.04.1 LTS`.
2. Start and enable the `docker` systemd service (Unix socket only).
3. Download `python:3.12-slim` base image (pinned by SHA-256 digest) and build `docker/Dockerfile.sandbox`.
4. Run trusted sandbox smoke test + isolation/resource checks + small `scikit-learn` breast cancer demonstration.
