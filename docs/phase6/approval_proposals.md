# ResearchForge AI — Phase 6 Outstanding Approval Proposals

None of the actions below have been executed. Each requires explicit user authorization before proceeding.

## 1. Local Git Checkpoint Proposal (Phases 4, 4.1, 5)
- **Proposed commit message:** `feat: complete phases 4, 4.1, and 5 (sandbox, experiment runner, 27-run benchmark)`
- **Scope:** Working-tree changes across `src/researchforge/{codegen,execution,experiments,cli}/`, `docker/`, `scripts/`, `tests/`, `docs/phase{4,4_1,5}/`, `CHANGELOG.md`, `README.md`, `ROADMAP.md`.
- **Pre-commit exclusions verified:** Runtime databases, artifacts, logs, `.venv/`, API keys, credentials, and `%LOCALAPPDATA%\ResearchForgeAI\` are outside the repository and ignored.
- **Push status:** Local commit only — no push to GitHub without separate approval.

## 2. Optuna Dependency Installation Proposal (WP6.34)
- **Package:** `optuna` (Apache-2.0 / MIT-licensed ecosystem; latest Python 3.12–compatible release).
- **Proposed integration:** Ask/tell mode ONLY so scientific training remains strictly inside the hardened WSL2 Docker sandbox.
- **Current status:** **DEFERRED** (not installed in `.venv` or global Python). `random_search` and bounded `grid_search` are operational today; `optuna_tpe` raises an explicit deferral error.

## 3. Controlled Live Failure & Repair Benchmark Proposal (WP6.51)
- **Fixtures:** 12 benign synthetic fixtures (`syn-syntax`, `syn-name`, `syn-import`, `syn-config`, `syn-shape`, `syn-labels`, `syn-nan`, `syn-prob`, `syn-timeout`, `syn-oom`, `syn-artifact`, `syn-metric`).
- **Max executions:** 12 failure runs + up to 24 bounded retry runs (max 2 repair attempts per failure).
- **Limits:** Existing hardened policy (`1.0 CPU`, `512 MB RAM`, swap disabled, `64 PIDs`, `60s` timeout, `--network=none`, `USER 65534:65534`).
- **Current status:** Offline diagnosis benchmark **completed** (`12/12` synthetic fixtures classified accurately); live Docker execution **awaiting approval**.

## 4. HPO Pilot Study Proposal (WP6.53)
- **Dataset:** `breast_cancer`
- **Algorithm:** `logistic_regression` (frozen `LOGISTIC_REGRESSION_SPACE` v`1.0.0`)
- **Strategies:** `random_search` (5 trials) and `grid_search` (5 trials) — or `optuna_tpe` if separately approved.
- **Objective:** Maximize **validation** `macro_f1` (development/test split frozen; held-out test evaluated once after selection).
- **Limits:** `10` total trial executions (~`55s` estimated wall time based on Phase 5 mean `5.4s`/run), existing sandbox policy.
- **Current status:** **AWAITING APPROVAL** (no optimization trials executed yet).
