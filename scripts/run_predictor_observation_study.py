"""Manual CPU-only Experiment Predictor observation study runner (Gates 6 & 7).

DO NOT RUN AUTOMATICALLY — designed strictly for manual user execution under the
Mandatory Manual Training and Live Monitoring Policy.

Features:
- Generates a deduplicated matrix of ~204 diverse configurations across:
  breast_cancer, wine, digits, iris x (logistic_regression, random_forest, svm,
  decision_tree, dummy) x seeds (42, 123, 2026).
- Runs strictly inside the hardened WSL2 Docker sandbox (`researchforge-sandbox:phase4.1`).
- Displays live real-time terminal progress (index/total, dataset, model, params, seed,
  metrics, train_s, wall_s, elapsed, ETA, completed/failed/remaining).
- Supports checkpoint/resume via JSONL state file outside OneDrive (`--resume`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from researchforge.core.models import utc_now
from researchforge.execution.readiness import load_readiness
from researchforge.experiments import (
    APPROVED_IMAGE_ID,
    ExperimentConfiguration,
    ExperimentRunner,
    ExperimentStatus,
    ExperimentStore,
    canonical_sha256,
    create_group_approval,
    expand_experiment_matrix,
)

DATASETS: tuple[str, ...] = ("breast_cancer", "wine", "digits", "iris")
SEEDS: tuple[int, ...] = (42, 123, 2026)

PARAM_GRID: dict[str, list[dict[str, Any]]] = {
    "logistic_regression": [
        {"C": 0.01, "max_iter": 1000, "penalty": "l2", "solver": "lbfgs"},
        {"C": 0.1, "max_iter": 1000, "penalty": "l2", "solver": "lbfgs"},
        {"C": 1.0, "max_iter": 1000, "penalty": "l2", "solver": "lbfgs"},
        {"C": 10.0, "max_iter": 1000, "penalty": "l2", "solver": "lbfgs"},
        {"C": 1.0, "max_iter": 1000, "penalty": "l2", "solver": "liblinear"},
    ],
    "random_forest": [
        {"n_estimators": 50, "max_depth": 5},
        {"n_estimators": 100, "max_depth": 10},
        {"n_estimators": 100, "max_depth": None},
        {"n_estimators": 150, "max_depth": 20},
    ],
    "svm": [
        {"C": 0.1, "kernel": "rbf", "probability": True},
        {"C": 1.0, "kernel": "rbf", "probability": True},
        {"C": 10.0, "kernel": "rbf", "probability": True},
        {"C": 1.0, "kernel": "linear", "probability": True},
    ],
    "decision_tree": [
        {"max_depth": 3},
        {"max_depth": 7},
        {"max_depth": None},
    ],
    "dummy": [
        {"strategy": "most_frequent"},
    ],
}


def build_matrix() -> list[dict[str, Any]]:
    """Build exact deduplicated configuration matrix (4 x 17 x 3 = 204 runs)."""
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for ds in DATASETS:
        for model_id, p_list in PARAM_GRID.items():
            for params in p_list:
                for seed in SEEDS:
                    cfg = ExperimentConfiguration(
                        dataset_id=ds,
                        model_id=model_id,
                        hyperparameters=params,
                        seed=seed,
                    )
                    h = cfg.config_sha256
                    if h not in seen:
                        seen.add(h)
                        items.append(
                            {
                                "dataset_id": ds,
                                "model_id": model_id,
                                "hyperparameters": params,
                                "seed": seed,
                                "config_sha256": h,
                            }
                        )
    return items


def _runtime_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Manual CPU-only Experiment Predictor observation study (live progress)."
    )
    parser.add_argument("--dry-run", action="store_true", help="Print matrix stats and exit.")
    parser.add_argument("--resume", action="store_true", help="Skip already-recorded hashes.")
    parser.add_argument("--limit", type=int, default=None, help="Max runs in this invocation.")
    parser.add_argument("--approved-by", type=str, default=None, help="Required for execution.")
    args = parser.parse_args()

    matrix = build_matrix()
    root = _runtime_root()
    out_dir = root / "phase9_1" / "predictor_study"
    state_path = out_dir / "observations.jsonl"

    if args.dry_run:
        summary = {
            "total_unique_configs": len(matrix),
            "datasets": list(DATASETS),
            "models": list(PARAM_GRID),
            "seeds": list(SEEDS),
            "estimated_wall_seconds": round(len(matrix) * 5.8, 1),
            "estimated_wall_minutes": round(len(matrix) * 5.8 / 60.0, 1),
            "worst_case_hours_at_60s": round(len(matrix) * 60.0 / 3600.0, 2),
            "estimated_artifacts_mb": round(len(matrix) * 0.055, 2),
            "matrix_sha256": hashlib.sha256(
                json.dumps(matrix, sort_keys=True).encode("utf-8")
            ).hexdigest(),
        }
        print(json.dumps(summary, indent=2))
        return

    if not args.approved_by:
        raise SystemExit("Refusing to execute without explicit --approved-by <reviewer>.")

    readiness = load_readiness(root / "execution_readiness.json")
    if readiness is None or not readiness.is_ready_for(image_id=APPROVED_IMAGE_ID):
        raise SystemExit("Sandbox readiness check failed; refusing execution.")

    out_dir.mkdir(parents=True, exist_ok=True)
    completed_hashes: set[str] = set()
    if args.resume and state_path.exists():
        for line in state_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                completed_hashes.add(json.loads(line)["config_sha256"])

    pending = [m for m in matrix if m["config_sha256"] not in completed_hashes]
    if args.limit is not None:
        pending = pending[: args.limit]

    total = len(pending)
    print(
        f"[START] {total} pending runs (skipped={len(completed_hashes)} already done) | "
        f"image={APPROVED_IMAGE_ID[:19]}...",
        flush=True,
    )
    db_path = root / "data" / "researchforge.sqlite3"
    store = ExperimentStore(db_path)
    store.initialize()
    runner = ExperimentRunner(store=store, runtime_root=root)
    t_study0 = time.monotonic()
    ok_n = 0
    fail_n = 0

    try:
        with state_path.open("a", encoding="utf-8") as fh:
            for idx, item in enumerate(pending, start=1):
                grp, runs = expand_experiment_matrix(
                    name=f"p91-obs-{item['config_sha256'][:10]}",
                    datasets=(item["dataset_id"],),
                    models=(item["model_id"],),
                    seeds=(item["seed"],),
                    hyperparameters_by_model={item["model_id"]: item["hyperparameters"]},
                )
                store.save_group(grp, runs)
                appr = create_group_approval(
                    grp, runs, approved_by=args.approved_by, note="Manual Phase 9.1 observation run"
                )
                store.save_group_approval(appr)
                store.update_group(
                    grp.model_copy(
                        update={
                            "approval_granted": True,
                            "approved_by": args.approved_by,
                            "status": ExperimentStatus.APPROVED,
                        }
                    )
                )
                updated, _ = runner.run_single(
                    group=grp, run=runs[0], approval=appr, run_tag="p91_obs"
                )
                elapsed = time.monotonic() - t_study0
                eta = (elapsed / idx) * (total - idx)
                if updated.status == ExperimentStatus.COMPLETED:
                    ok_n += 1
                else:
                    fail_n += 1
                row = {
                    "config_sha256": item["config_sha256"],
                    "dataset_id": item["dataset_id"],
                    "model_id": item["model_id"],
                    "hyperparameters": item["hyperparameters"],
                    "seed": item["seed"],
                    "status": str(updated.status),
                    "accuracy": updated.metrics.get("accuracy"),
                    "macro_f1": updated.metrics.get("macro_f1"),
                    "roc_auc": updated.metrics.get("roc_auc"),
                    "log_loss": updated.metrics.get("log_loss"),
                    "train_seconds": updated.train_seconds,
                    "inference_seconds": updated.inference_seconds,
                    "wall_seconds": updated.wall_seconds,
                    "metrics_verified": updated.metrics_verified,
                    "recorded_at": utc_now().isoformat(),
                }
                fh.write(json.dumps(row, sort_keys=True) + "\n")
                fh.flush()
                print(
                    f"[{idx}/{total}] {item['dataset_id']} | {item['model_id']} | "
                    f"seed={item['seed']} | status={updated.status} | "
                    f"acc={updated.metrics.get('accuracy')} | "
                    f"train={updated.train_seconds}s | wall={updated.wall_seconds}s | "
                    f"ok={ok_n} fail={fail_n} | elapsed={elapsed:.1f}s | eta={eta:.1f}s",
                    flush=True,
                )
    finally:
        store.close()
    print(f"[DONE] ok={ok_n} fail={fail_n} output={state_path}", flush=True)


if __name__ == "__main__":
    main()
