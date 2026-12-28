# ResearchForge AI — Security & Threat Model (WP0.6)

## 1. Scope and Assumptions

ResearchForge AI processes untrusted scientific documents, executes potentially LLM-generated code, interacts with external APIs, stores research artifacts, and eventually trains ML models. Security is designed **fail-closed, least-privilege, and defense-in-depth**.

> [!CAUTION]
> **Docker is NOT a complete security boundary by itself.** Container escapes, misconfigured volume mounts, privileged flags, or unrestricted egress defeat container isolation. Furthermore, on the inspected host, **Docker is not currently installed** and Windows 11 Home lacks Windows Sandbox. Until hardened Docker/WSL2 isolation is configured, arbitrary untrusted LLM code execution is **disabled/blocked**.

## 2. Threat Matrix & Mitigations

| ID | Threat | Risk | Primary Attack Vector | Planned Mitigations | Phase |
|---|---|---|---|---|---|
| `T-01` | **Untrusted Generated Code** | Critical | Arbitrary filesystem/OS commands, reverse shell | AST allowlist, banned calls scan, HITL approval gate, hardened Docker/WSL2 (non-root, RO rootfs, dropped caps, no network) | P4 |
| `T-02` | **Malicious Research Documents / Prompt Injection** | High | Hidden instructions in PDFs/abstracts hijacking agent tool calls | Strict delimiter isolation, untrusted-data tagging, read-only tool scopes, no direct shell/write tool access from literature agents | P2–P3 |
| `T-03` | **Unauthorized Filesystem Access** | Critical | Path traversal (`../`), deleting host files | Scoped run directories, canonical path validation, container mount allowlist (never mount `$HOME` or `.ssh`) | P1, P4 |
| `T-04` | **Credential / Secret Exposure** | Critical | API keys leaked in logs, prompts, generated code, or child env | Never pass host env wholesale to subprocesses; regex/entropy secret redaction in logs/events/training data; `.env` excluded from Git | P1 |
| `T-05` | **Unauthorized Network Access / Exfiltration** | High | Generated code posting local data to remote host | `--network=none` default inside execution sandbox; explicit allowlist for literature/API connectors; offline mode test | P2, P4 |
| `T-06` | **Dependency Supply-Chain Attacks** | High | Typosquatting/malicious PyPI package installed by agent | Lockfiles (`uv.lock`), pinned versions, prohibit autonomous `pip install` without human approval, `pip-audit` checks | P1, P4 |
| `T-07` | **Resource Exhaustion (CPU/RAM/Disk)** | High | Infinite loop, fork bomb, huge dataset filling `C:` | Hard timeouts, `psutil`/cgroup RAM caps, disk floor (≥50 GB free), process-tree termination, max 1 concurrent job on CPU | P4 |
| `T-08` | **GPU Resource Abuse** | Medium | Runaway cloud GPU cost / VRAM exhaustion | Budget caps, explicit approval for remote GPU jobs, per-job wall-clock limit | P5/P11 |
| `T-09` | **Data Poisoning & Training Contamination** | High | Unverified/malicious LLM outputs or test data entering training | Provenance labels, exclude `SYNTHETIC_DRAFT` from gold sets, human review queue, leakage checks | P9 |
| `T-10` | **Model Poisoning** | High | Corrupted/tampered weights silently promoted | SHA-256 checksum verification, baseline eval gate, human approval gate, rollback support | P10–P12 |
| `T-11` | **Unsafe Model Serialization** | High | Arbitrary code exec via untrusted `pickle`/`torch.load` | Prefer `safetensors`, JSON, Parquet; use `weights_only=True` for PyTorch where applicable; never load untrusted pickles | P5, P10 |
| `T-12` | **Uncontrolled Agent Execution** | High | Infinite loops, runaway token/API spend | Bounded state machine (`max_steps`, `max_wall_seconds`, `max_tokens`, `max_cost_usd`), no-progress detector | P3 |
| `T-13` | **Fabricated Citations / Results** | High | Hallucinated DOIs, metrics, or p-values | External metadata resolution, programmatic number injection, deterministic SciPy stats, Verification Engine gate | P2, P7 |
| `T-14` | **Invalid Statistical Conclusions** | Medium | p-hacking, single-seed claims, cherry-picking | Multi-seed enforcement, multiple-testing correction, preserve/report failed runs | P5, P7 |
| `T-15` | **Unauthorized Model Deployment** | High | Auto-promoting unvalidated model to production | No online auto-updates; signed approval record required in SQLite `approvals` | P10–P12 |

## 3. Unsupported / Insufficiently Isolated Configurations

The following configurations are **explicitly unsupported** for autonomous untrusted code execution:
- Running generated code directly on the host OS (`VettedLocalSubprocessBackend` is restricted to vetted templates with explicit human approval).
- Running Docker with `--privileged`, host networking, Docker socket mount (`/var/run/docker.sock`), or writable host `$HOME` mounts.
- Storing active API keys inside repository files or OneDrive-synced folders.

## 4. Audit Logging & Approval Gates

All high-risk actions require a persisted `ApprovalRecord` (`actor`, `action`, `scope`, `rationale`, `timestamp_utc`) and emit a redacted entry to `$RF_DATA_DIR/audit/audit_events.jsonl`:
- First execution of any generated code
- Package installation or version changes
- External dataset downloads exceeding size cap (default 250 MB)
- Remote/cloud GPU jobs or external data transfers
- Model promotion to `PRODUCTION` or override of verification warning
