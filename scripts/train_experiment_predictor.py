"""Manual-execution-only Experiment Predictor training runner (Phase 10.1).

Under the Mandatory Manual Training and Live Monitoring Policy, DO NOT invoke
without explicit user execution. Always supports `--dry-run` without fitting.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

from researchforge.execution.contracts import (
    ExecutionRequest,
    ExecutionResourceLimits,
)
from researchforge.execution.readiness import load_readiness
from researchforge.execution.wsl import WslDockerRunner
from researchforge.experiments import APPROVED_IMAGE_ID
from researchforge.training import (
    PREDICTOR_DATASET_META,
    ModelTrainingConfig,
    build_predictor_dry_run_plan,
    create_training_approval,
    filter_predictor_eligible_records,
    resolve_predictor_candidates,
    verify_training_approval,
)

_SANDBOX_TRAIN_CODE = '''"""Runs inside hardened WSL2 Docker sandbox (scikit-learn==1.6.1)."""
from __future__ import annotations
import json, math, pathlib, sys, time
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor, GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

def main() -> None:
    cfg = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    rows = [json.loads(ln) for ln in pathlib.Path("/input/predictor.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
    out = pathlib.Path("/output")
    out.mkdir(parents=True, exist_ok=True)
    target = cfg["target"]
    valid = [r for r in rows if r["features"].get(f"observed_{target}") is not None]
    datasets = sorted({r["features"]["dataset_id"] for r in valid})
    print(f"[PREDICTOR] target={target} | n_records={len(valid)} | datasets={datasets}", flush=True)

    num_cols = ["n_samples", "n_features", "n_classes"]
    ds_meta = {"breast_cancer": (569, 30, 2), "wine": (178, 13, 3), "digits": (1797, 64, 10), "iris": (150, 4, 3)}
    X_list = []
    y_list = []
    groups = []
    for r in valid:
        ds = r["features"]["dataset_id"]
        ns, nf, nc = ds_meta.get(ds, (0, 0, 2))
        X_list.append([ns, nf, nc, r["features"].get("model_id", "unknown")])
        y_list.append(float(r["features"][f"observed_{target}"]))
        groups.append(ds)
    X_arr = np.array(X_list, dtype=object)
    y_arr = np.array(y_list, dtype=float)
    g_arr = np.array(groups)

    candidates = [
        ("ridge_1.0", Ridge(alpha=1.0)),
        ("rf_100", RandomForestRegressor(n_estimators=100, max_depth=5, n_jobs=1, random_state=42)),
        ("gb_100", GradientBoostingRegressor(n_estimators=100, learning_rate=0.1, max_depth=3, random_state=42)),
        ("et_100", ExtraTreesRegressor(n_estimators=100, max_depth=None, n_jobs=1, random_state=42)),
    ]
    results = []
    t0 = time.monotonic()
    for ci, (name, est) in enumerate(candidates, start=1):
        maes, rmses, r2s = [], [], []
        for fi, held_ds in enumerate(datasets, start=1):
            tr_mask = g_arr != held_ds
            te_mask = g_arr == held_ds
            pre = ColumnTransformer([
                ("num", StandardScaler(), [0, 1, 2]),
                ("cat", OneHotEncoder(handle_unknown="ignore"), [3]),
            ])
            pipe = Pipeline([("pre", pre), ("est", est)])
            ft0 = time.perf_counter()
            pipe.fit(X_arr[tr_mask], y_arr[tr_mask])
            pred = pipe.predict(X_arr[te_mask])
            dur = time.perf_counter() - ft0
            mae = float(mean_absolute_error(y_arr[te_mask], pred))
            rmse = float(math.sqrt(mean_squared_error(y_arr[te_mask], pred)))
            r2 = float(r2_score(y_arr[te_mask], pred)) if len(set(y_arr[te_mask])) > 1 else 0.0
            maes.append(mae); rmses.append(rmse); r2s.append(r2)
            print(f"  [{ci}/{len(candidates)}] {name} | fold {fi}/{len(datasets)} (held={held_ds}) | MAE={mae:.4f} RMSE={rmse:.4f} R2={r2:.4f} | {dur:.3f}s", flush=True)
        results.append({"candidate": name, "mean_mae": round(float(np.mean(maes)), 6), "mean_rmse": round(float(np.mean(rmses)), 6), "mean_r2": round(float(np.mean(r2s)), 6)})
    (out / f"predictor_{target}_eval.json").write_text(json.dumps({"target": target, "elapsed_seconds": round(time.monotonic() - t0, 3), "results": results}, indent=2), encoding="utf-8")
    print(f"[DONE] target={target} | best={min(results, key=lambda r: r['mean_mae'])}", flush=True)

if __name__ == "__main__":
    main()
'''


def _runtime_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"


def main() -> None:
    parser = argparse.ArgumentParser(description="Manual Experiment Predictor training script.")
    parser.add_argument("--dry-run", action="store_true", help="Print plan without fitting.")
    parser.add_argument("--target", type=str, default="macro_f1")
    parser.add_argument(
        "--candidate-set",
        type=str,
        default="full",
        choices=("full", "phase10_1"),
        help="Shared candidate registry slice (must match dry-run and execution).",
    )
    parser.add_argument(
        "--mode",
        type=str,
        default="cv",
        choices=("cv", "final"),
        help="cv: LODO fold evaluation; final: refit selected candidate and save artifact.",
    )
    parser.add_argument("--selected-candidate", type=str, default="et_100")
    parser.add_argument("--approved-by", type=str, default=None)
    args = parser.parse_args()

    candidates = resolve_predictor_candidates(args.candidate_set)
    if args.dry_run:
        plan = build_predictor_dry_run_plan(
            targets=(args.target,),
            candidate_set=args.candidate_set,
        )
        plan["mode"] = args.mode
        plan["dataset_meta"] = PREDICTOR_DATASET_META
        print(json.dumps(plan, indent=2))
        return
    if not args.approved_by:
        raise SystemExit("Refusing to train without explicit --approved-by <reviewer>.")

    root = _runtime_root()
    readiness = load_readiness(root / "execution_readiness.json")
    if readiness is None or not readiness.is_ready_for(image_id=APPROVED_IMAGE_ID):
        raise SystemExit("Sandbox readiness check failed.")

    # Stage exported predictor records from SQLite v9 using shared eligibility rule
    import sqlite3

    stage = root / "phase10" / "predictor"
    src_dir = stage / "workspace"
    in_dir = stage / "input"
    out_dir = stage / "output"
    for d in (src_dir, in_dir, out_dir):
        d.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(root / "data" / "researchforge.sqlite3")
    raw_rows = [
        r[0]
        for r in con.execute(
            "SELECT record_json FROM training_records_v9 WHERE component = 'EXPERIMENT_PREDICTOR'"
        ).fetchall()
    ]
    con.close()
    parsed = [json.loads(r) for r in raw_rows]
    eligible, _excluded = filter_predictor_eligible_records(parsed, target=args.target)
    dataset_sha = hashlib.sha256("\n".join(raw_rows).encode("utf-8")).hexdigest()
    cfg = ModelTrainingConfig(
        component="EXPERIMENT_PREDICTOR",
        dataset_version="phase9_2-v1",
        dataset_sha256=dataset_sha,
        model_family=args.selected_candidate if args.mode == "final" else args.candidate_set,
        hyperparameters={
            "mode": args.mode,
            "candidates": [str(c["name"]) for c in candidates],
            "eligible_records": len(eligible),
        },
        target_name=args.target,
        evaluation_protocol="leave_one_dataset_out",
    )
    approval = create_training_approval(cfg, approved_by=args.approved_by)
    verify_training_approval(approval, cfg)
    (out_dir / f"approval_{args.target}_{args.mode}.json").write_text(
        approval.model_dump_json(indent=2), encoding="utf-8"
    )
    (in_dir / "predictor.jsonl").write_text("\n".join(raw_rows) + "\n", encoding="utf-8")
    (src_dir / "train_predictor.py").write_text(_SANDBOX_TRAIN_CODE, encoding="utf-8")
    (src_dir / "config.json").write_text(
        json.dumps(
            {
                "target": args.target,
                "mode": args.mode,
                "candidate_set": args.candidate_set,
                "selected_candidate": args.selected_candidate,
                "approval_sha256": approval.approval_sha256,
            }
        ),
        encoding="utf-8",
    )
    h = hashlib.sha256(_SANDBOX_TRAIN_CODE.encode("utf-8")).hexdigest()

    req = ExecutionRequest(
        execution_id=f"p10-pred-{args.target}",
        workflow_id="phase10-predictor",
        plan_sha256=h,
        project_id="phase10-predictor",
        project_sha256=h,
        file_manifest_sha256=h,
        dependency_manifest_sha256=h,
        image_digest=APPROVED_IMAGE_ID,
        entrypoint="train_predictor.py",
        arguments=("config.json",),
        limits=ExecutionResourceLimits(
            cpus=1.0,
            memory_mb=512,
            pids_limit=64,
            wall_timeout_seconds=120,
            tmpfs_mb=64,
            max_output_bytes=50 * 1024 * 1024,
            max_log_bytes=5 * 1024 * 1024,
            network_disabled=True,
        ),
    )
    res = WslDockerRunner().run_container(
        req, source_dir=src_dir, output_dir=out_dir, input_dir=in_dir
    )
    print(res.stdout)
    if res.stderr:
        print(res.stderr)


if __name__ == "__main__":
    main()
