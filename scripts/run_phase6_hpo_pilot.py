"""Gate F-I: 10-trial Breast Cancer Logistic Regression HPO Pilot (60/20/20 stratified).

- 5 Random Search trials (validation partition only).
- 5 Optuna TPE trials (ask/tell host-side; n_startup_trials=2 so trials 2-4 are TPE-guided).
- 3 matched held-out test evaluations (default baseline, best Random, best Optuna TPE).
- 1 reproducibility rerun of the selected Optuna TPE configuration.
- Total container executions: exactly 14 (within approved budget).
- All scientific training executes strictly inside `researchforge-sandbox:phase4.1`.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import statistics
import tempfile
import time
from pathlib import Path
from typing import Any

from researchforge.core.models import utc_now
from researchforge.execution.contracts import (
    ExecutionRequest,
    ExecutionResourceLimits,
    ExecutionStatus,
)
from researchforge.execution.readiness import load_readiness
from researchforge.execution.wsl import WslDockerRunner
from researchforge.experiments import (
    APPROVED_IMAGE_ID,
    ExperimentPredictorRecord,
    canonical_sha256,
    get_dataset,
)
from researchforge.experiments.metrics import load_predictions_csv, verify_reported_metrics
from researchforge.optimization import (
    LOGISTIC_REGRESSION_SPACE,
    OptimizationDirection,
    OptimizationObjective,
    OptimizationStore,
    OptimizationTrial,
    OptunaTPEController,
    RandomSearchStrategy,
    RouterTrainingRecord,
    StudyStatus,
    TrialStatus,
    prepare_optimization_study,
    select_best_trial,
    validate_params_in_space,
)

# Reviewed deterministic 60/20/20 stratified experiment script (runs inside Docker only).
_HPO_SCRIPT = '''"""ResearchForge AI Phase 6 HPO trial runner (60/20/20 stratified, leak-safe)."""
from __future__ import annotations
import csv, hashlib, json, pathlib, platform, sys, time
import numpy as np, sklearn
from sklearn.datasets import load_breast_cancer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, log_loss, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

def _hash_idx(arr: np.ndarray) -> str:
    return hashlib.sha256(",".join(str(int(v)) for v in sorted(arr.tolist())).encode()).hexdigest()

def main() -> None:
    cfg = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = pathlib.Path("/output")
    out.mkdir(parents=True, exist_ok=True)
    seed = int(cfg["split_seed"])
    mode = str(cfg["mode"])  # "val" or "test"

    t_load0 = time.perf_counter()
    data = load_breast_cancer()
    all_idx = np.arange(len(data.target))
    # Fixed 80/20 dev/test, then 75/25 of dev -> 60/20/20 overall
    dev_idx, test_idx = train_test_split(all_idx, test_size=0.20, random_state=seed, stratify=data.target)
    tr_idx, val_idx = train_test_split(dev_idx, test_size=0.25, random_state=seed, stratify=data.target[dev_idx])
    load_s = time.perf_counter() - t_load0

    assert len(set(tr_idx) & set(val_idx)) == 0
    assert len(set(tr_idx) & set(test_idx)) == 0
    assert len(set(val_idx) & set(test_idx)) == 0

    if mode == "val":
        fit_idx, eval_idx = tr_idx, val_idx
    elif mode == "test":
        fit_idx, eval_idx = dev_idx, test_idx
    else:
        raise ValueError(f"Unsupported mode: {mode}")

    params = dict(cfg["hyperparameters"])
    pipe = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(random_state=int(cfg["model_seed"]), **params)),
    ])
    t0 = time.perf_counter()
    pipe.fit(data.data[fit_idx], data.target[fit_idx])
    train_s = time.perf_counter() - t0
    t1 = time.perf_counter()
    y_pred = pipe.predict(data.data[eval_idx])
    y_prob = pipe.predict_proba(data.data[eval_idx])
    infer_s = time.perf_counter() - t1

    y_eval = data.target[eval_idx]
    metrics = {
        "accuracy": float(round(accuracy_score(y_eval, y_pred), 6)),
        "macro_f1": float(round(f1_score(y_eval, y_pred, average="macro"), 6)),
        "roc_auc": float(round(roc_auc_score(y_eval, y_prob[:, 1]), 6)),
        "log_loss": float(round(log_loss(y_eval, y_prob, labels=[0, 1]), 6)),
        "n_fit": int(len(fit_idx)),
        "n_eval": int(len(eval_idx)),
        "load_seconds": float(round(load_s, 6)),
        "train_seconds": float(round(train_s, 6)),
        "inference_seconds": float(round(infer_s, 6)),
    }
    split_manifest = {
        "dataset_id": "breast_cancer",
        "split_seed": seed,
        "mode": mode,
        "n_train": int(len(tr_idx)),
        "n_val": int(len(val_idx)),
        "n_test": int(len(test_idx)),
        "train_sha256": _hash_idx(tr_idx),
        "val_sha256": _hash_idx(val_idx),
        "test_sha256": _hash_idx(test_idx),
        "split_sha256": hashlib.sha256(
            f"{seed}|{_hash_idx(tr_idx)}|{_hash_idx(val_idx)}|{_hash_idx(test_idx)}".encode()
        ).hexdigest(),
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (out / "split_manifest.json").write_text(json.dumps(split_manifest, indent=2), encoding="utf-8")
    with (out / "predictions.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["sample_index", "y_true", "y_pred", "prob_class_0", "prob_class_1"])
        for i, (yt, yp) in enumerate(zip(y_eval, y_pred, strict=True)):
            w.writerow([int(eval_idx[i]), int(yt), int(yp), f"{float(y_prob[i,0]):.10f}", f"{float(y_prob[i,1]):.10f}"])
    print(json.dumps({"metrics": metrics, "split_sha256": split_manifest["split_sha256"]}, sort_keys=True))

if __name__ == "__main__":
    main()
'''


def _runtime_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_trial_in_sandbox(
    wsl: WslDockerRunner,
    *,
    run_id: str,
    run_dir: Path,
    params: dict[str, Any],
    mode: str,
    split_seed: int = 42,
    model_seed: int = 42,
) -> dict[str, Any]:
    t_prep0 = time.perf_counter()
    src_dir = run_dir / "workspace"
    out_dir = run_dir / "output"
    src_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = {
        "dataset_id": "breast_cancer",
        "model_id": "logistic_regression",
        "hyperparameters": params,
        "mode": mode,
        "split_seed": split_seed,
        "model_seed": model_seed,
    }
    (src_dir / "run_hpo.py").write_text(_HPO_SCRIPT, encoding="utf-8")
    (src_dir / "config.json").write_text(
        json.dumps(cfg, indent=2, sort_keys=True), encoding="utf-8"
    )
    script_hash = hashlib.sha256(_HPO_SCRIPT.encode("utf-8")).hexdigest()
    cfg_hash = canonical_sha256(cfg)
    prep_s = time.perf_counter() - t_prep0

    req = ExecutionRequest(
        execution_id=f"hpo-{run_id[:16]}",
        workflow_id="phase6-hpo-pilot",
        plan_sha256=cfg_hash,
        project_id="phase6-hpo-pilot",
        project_sha256=cfg_hash,
        file_manifest_sha256=script_hash,
        dependency_manifest_sha256=script_hash,
        image_digest=APPROVED_IMAGE_ID,
        entrypoint="run_hpo.py",
        arguments=("config.json",),
        limits=ExecutionResourceLimits(
            cpus=1.0,
            memory_mb=512,
            pids_limit=64,
            wall_timeout_seconds=60,
            tmpfs_mb=64,
            max_output_bytes=50 * 1024 * 1024,
            max_log_bytes=5 * 1024 * 1024,
            network_disabled=True,
        ),
    )
    res = wsl.run_container(req, source_dir=src_dir, output_dir=out_dir)
    if res.status != ExecutionStatus.COMPLETED:
        return {
            "status": str(res.status),
            "config_sha256": cfg_hash,
            "wall_seconds": res.telemetry.duration_seconds,
            "error": res.error,
        }

    t_ver0 = time.perf_counter()
    metrics = json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))
    split_manifest = json.loads((out_dir / "split_manifest.json").read_text(encoding="utf-8"))
    pred_path = out_dir / "predictions.csv"
    yt, yp, yprob = load_predictions_csv(pred_path)
    ver = verify_reported_metrics(
        run_id=run_id, reported=metrics, y_true=yt, y_pred=yp, y_prob=yprob
    )
    verify_s = time.perf_counter() - t_ver0
    art_bytes = sum(p.stat().st_size for p in out_dir.rglob("*") if p.is_file())

    return {
        "status": "COMPLETED",
        "config_sha256": cfg_hash,
        "split_manifest": split_manifest,
        "metrics": metrics,
        "metrics_verified": ver.verified,
        "discrepancies": ver.discrepancies,
        "predictions_sha256": _sha256_file(pred_path),
        "prep_seconds": round(prep_s, 6),
        "wall_seconds": res.telemetry.duration_seconds,
        "verify_seconds": round(verify_s, 6),
        "artifact_bytes": art_bytes,
        "error": None,
    }


def main() -> None:
    runtime_root = _runtime_root()
    readiness = load_readiness(runtime_root / "execution_readiness.json")
    if readiness is None or not readiness.is_ready_for(image_id=APPROVED_IMAGE_ID):
        raise RuntimeError("Sandbox readiness check failed; refusing HPO pilot execution.")

    out_root = runtime_root / "phase6" / "hpo_pilot"
    out_root.mkdir(parents=True, exist_ok=True)
    db_path = runtime_root / "data" / "researchforge.sqlite3"
    ostore = OptimizationStore(db_path)
    ostore.initialize()
    wsl = WslDockerRunner()
    objective = OptimizationObjective(
        metric_name="macro_f1",
        direction=OptimizationDirection.MAXIMIZE,
        evaluation_partition="validation",
    )

    try:
        # 1. Random Search (5 trials, validation only)
        rs_study, rs_pending = prepare_optimization_study(
            name="phase6-pilot-random-5",
            dataset_id="breast_cancer",
            model_id="logistic_regression",
            strategy_name="random_search",
            max_trials=5,
            study_seed=42,
            split_seed=42,
            objective=objective,
        )
        ostore.save_study(rs_study, rs_pending)
        rs_cands = RandomSearchStrategy().suggest(LOGISTIC_REGRESSION_SPACE, seed=42, n_trials=5)
        rs_trials: list[OptimizationTrial] = []
        trial_rows: list[dict[str, Any]] = []

        for idx, params in enumerate(rs_cands):
            errs = validate_params_in_space(LOGISTIC_REGRESSION_SPACE, params)
            if errs:
                raise RuntimeError(f"RS trial {idx} out of space: {errs}")
            rdir = out_root / "runs" / f"rs_t{idx}"
            out = _run_trial_in_sandbox(
                wsl, run_id=f"rs-t{idx}", run_dir=rdir, params=params, mode="val"
            )
            ok = out["status"] == "COMPLETED" and out.get("metrics_verified") is True
            val_obj = out["metrics"]["macro_f1"] if ok else None
            t_obj = OptimizationTrial(
                study_id=rs_study.study_id,
                trial_number=idx,
                params=params,
                params_sha256=canonical_sha256(params),
                status=TrialStatus.COMPLETED if ok else TrialStatus.FAILED,
                objective_value=val_obj,
                validation_metrics=out.get("metrics", {}),
                train_seconds=out.get("metrics", {}).get("train_seconds"),
                inference_seconds=out.get("metrics", {}).get("inference_seconds"),
                wall_seconds=out.get("wall_seconds"),
                error=out.get("error"),
            )
            rs_trials.append(t_obj)
            trial_rows.append(
                {
                    "strategy": "random_search",
                    "trial_number": idx,
                    "is_tpe_guided": False,
                    "params": json.dumps(params, sort_keys=True),
                    "config_sha256": out["config_sha256"],
                    "status": out["status"],
                    "metrics_verified": out.get("metrics_verified"),
                    "val_accuracy": out.get("metrics", {}).get("accuracy"),
                    "val_macro_f1": val_obj,
                    "val_roc_auc": out.get("metrics", {}).get("roc_auc"),
                    "val_log_loss": out.get("metrics", {}).get("log_loss"),
                    "load_seconds": out.get("metrics", {}).get("load_seconds"),
                    "train_seconds": out.get("metrics", {}).get("train_seconds"),
                    "inference_seconds": out.get("metrics", {}).get("inference_seconds"),
                    "prep_seconds": out.get("prep_seconds"),
                    "verify_seconds": out.get("verify_seconds"),
                    "wall_seconds": out.get("wall_seconds"),
                    "artifact_bytes": out.get("artifact_bytes"),
                    "split_sha256": out.get("split_manifest", {}).get("split_sha256"),
                }
            )
        rs_study = rs_study.model_copy(
            update={"status": StudyStatus.COMPLETED, "approval_granted": True}
        )
        ostore.save_study(rs_study, rs_trials)
        rs_best = select_best_trial(rs_study.study_id, rs_trials, objective)

        # 2. Optuna TPE (5 trials, n_startup_trials=2 -> trials 2,3,4 are TPE-guided!)
        opt_study, opt_pending = prepare_optimization_study(
            name="phase6-pilot-optuna-tpe-5",
            dataset_id="breast_cancer",
            model_id="logistic_regression",
            strategy_name="random_search",  # placeholder replaced by Optuna metadata below
            max_trials=5,
            study_seed=42,
            split_seed=42,
            objective=objective,
        )
        opt_study = opt_study.model_copy(update={"strategy_name": "optuna_tpe"})
        opt_ctrl = OptunaTPEController(
            study_name=f"rf-pilot-{opt_study.study_id[:12]}",
            direction=OptimizationDirection.MAXIMIZE,
            seed=42,
            n_startup_trials=2,
        )
        opt_trials: list[OptimizationTrial] = []
        for idx in range(5):
            sug = opt_ctrl.ask(LOGISTIC_REGRESSION_SPACE)
            errs = validate_params_in_space(LOGISTIC_REGRESSION_SPACE, sug.params)
            if errs:
                raise RuntimeError(f"Optuna trial {idx} out of space: {errs}")
            rdir = out_root / "runs" / f"tpe_t{idx}"
            out = _run_trial_in_sandbox(
                wsl, run_id=f"tpe-t{idx}", run_dir=rdir, params=sug.params, mode="val"
            )
            ok = out["status"] == "COMPLETED" and out.get("metrics_verified") is True
            val_obj = out["metrics"]["macro_f1"] if ok else None
            t_status = TrialStatus.COMPLETED if ok else TrialStatus.FAILED
            opt_ctrl.tell(sug.optuna_trial_number, status=t_status, value=val_obj)
            t_obj = OptimizationTrial(
                study_id=opt_study.study_id,
                trial_number=idx,
                params=sug.params,
                params_sha256=canonical_sha256(sug.params),
                status=t_status,
                objective_value=val_obj,
                validation_metrics=out.get("metrics", {}),
                train_seconds=out.get("metrics", {}).get("train_seconds"),
                inference_seconds=out.get("metrics", {}).get("inference_seconds"),
                wall_seconds=out.get("wall_seconds"),
                error=out.get("error"),
            )
            opt_trials.append(t_obj)
            trial_rows.append(
                {
                    "strategy": "optuna_tpe",
                    "trial_number": idx,
                    "is_tpe_guided": sug.is_tpe_guided,
                    "params": json.dumps(sug.params, sort_keys=True),
                    "config_sha256": out["config_sha256"],
                    "status": out["status"],
                    "metrics_verified": out.get("metrics_verified"),
                    "val_accuracy": out.get("metrics", {}).get("accuracy"),
                    "val_macro_f1": val_obj,
                    "val_roc_auc": out.get("metrics", {}).get("roc_auc"),
                    "val_log_loss": out.get("metrics", {}).get("log_loss"),
                    "load_seconds": out.get("metrics", {}).get("load_seconds"),
                    "train_seconds": out.get("metrics", {}).get("train_seconds"),
                    "inference_seconds": out.get("metrics", {}).get("inference_seconds"),
                    "prep_seconds": out.get("prep_seconds"),
                    "verify_seconds": out.get("verify_seconds"),
                    "wall_seconds": out.get("wall_seconds"),
                    "artifact_bytes": out.get("artifact_bytes"),
                    "split_sha256": out.get("split_manifest", {}).get("split_sha256"),
                }
            )
        opt_study = opt_study.model_copy(
            update={"status": StudyStatus.COMPLETED, "approval_granted": True}
        )
        ostore.save_study(opt_study, opt_trials)
        opt_best = select_best_trial(opt_study.study_id, opt_trials, objective)

        # 3. Matched held-out TEST evaluations (3 runs: baseline, best RS, best Optuna TPE)
        default_params = {"C": 1.0, "penalty": "l2", "solver": "lbfgs", "max_iter": 1000}
        eval_specs = [
            ("default_baseline", default_params),
            ("best_random_search", rs_best.best_params),
            ("best_optuna_tpe", opt_best.best_params),
        ]
        eval_rows: list[dict[str, Any]] = []
        tpe_test_out: dict[str, Any] = {}
        for label, params in eval_specs:
            res = _run_trial_in_sandbox(
                wsl,
                run_id=f"eval-{label}",
                run_dir=out_root / "final_eval" / label,
                params=params,
                mode="test",
            )
            if label == "best_optuna_tpe":
                tpe_test_out = res
            eval_rows.append(
                {
                    "label": label,
                    "params": json.dumps(params, sort_keys=True),
                    "config_sha256": res["config_sha256"],
                    "status": res["status"],
                    "metrics_verified": res.get("metrics_verified"),
                    "test_accuracy": res.get("metrics", {}).get("accuracy"),
                    "test_macro_f1": res.get("metrics", {}).get("macro_f1"),
                    "test_roc_auc": res.get("metrics", {}).get("roc_auc"),
                    "test_log_loss": res.get("metrics", {}).get("log_loss"),
                    "train_seconds": res.get("metrics", {}).get("train_seconds"),
                    "inference_seconds": res.get("metrics", {}).get("inference_seconds"),
                    "wall_seconds": res.get("wall_seconds"),
                    "predictions_sha256": res.get("predictions_sha256"),
                    "split_sha256": res.get("split_manifest", {}).get("split_sha256"),
                }
            )

        # 4. Reproducibility rerun (1 run matching best_optuna_tpe test eval)
        repro_out = _run_trial_in_sandbox(
            wsl,
            run_id="repro-tpe",
            run_dir=out_root / "repro" / "best_optuna_tpe",
            params=opt_best.best_params,
            mode="test",
        )
        repro_summary = {
            "config_sha256_match": tpe_test_out["config_sha256"] == repro_out["config_sha256"],
            "split_sha256_match": (
                tpe_test_out.get("split_manifest", {}).get("split_sha256")
                == repro_out.get("split_manifest", {}).get("split_sha256")
            ),
            "predictions_sha256_match": (
                tpe_test_out.get("predictions_sha256") == repro_out.get("predictions_sha256")
            ),
            "macro_f1_match": (
                tpe_test_out.get("metrics", {}).get("macro_f1")
                == repro_out.get("metrics", {}).get("macro_f1")
            ),
        }

        # Router training records
        for st_name, best_val in (
            ("random_search", rs_best.best_objective_value),
            ("optuna_tpe", opt_best.best_objective_value),
        ):
            ostore.save_router_record(
                RouterTrainingRecord(
                    available_strategies=("random_search", "optuna_tpe"),
                    selected_strategy=st_name,
                    selection_mechanism="phase6_pilot_benchmark",
                    budget_trials=5,
                    best_observed_value=best_val,
                    is_mock=False,
                    human_reviewed=False,
                    training_eligible=False,
                )
            )

        # Extended predictor observations (keeping Phase 5 untouched)
        ds = get_dataset("breast_cancer")
        pred_obs = [
            ExperimentPredictorRecord(
                dataset_id="breast_cancer",
                n_samples=ds.n_samples,
                n_features=ds.n_features,
                n_classes=ds.n_classes,
                model_id="logistic_regression",
                config_sha256=row["config_sha256"],
                observed_train_seconds=row["train_seconds"],
                observed_wall_seconds=row["wall_seconds"],
                observed_accuracy=row["val_accuracy"],
                observed_macro_f1=row["val_macro_f1"],
                completed=(row["status"] == "COMPLETED"),
                is_mock=False,
            ).model_dump(mode="json")
            for row in trial_rows
        ]

        # Write all 8 required optimization exports + predictor records
        (out_root / "optimization_trials.json").write_text(
            json.dumps(trial_rows, indent=2), encoding="utf-8"
        )
        with (out_root / "optimization_trials.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(trial_rows[0].keys()))
            w.writeheader()
            w.writerows(trial_rows)
        with (out_root / "optimization_baseline_comparison.csv").open(
            "w", newline="", encoding="utf-8"
        ) as fh:
            w = csv.DictWriter(fh, fieldnames=list(eval_rows[0].keys()))
            w.writeheader()
            w.writerows(eval_rows)
        (out_root / "optimization_best_configurations.json").write_text(
            json.dumps(
                {
                    "random_search": rs_best.model_dump(mode="json"),
                    "optuna_tpe": opt_best.model_dump(mode="json"),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        wall_vals = [float(r["wall_seconds"]) for r in trial_rows if r["wall_seconds"] is not None]
        train_vals = [
            float(r["train_seconds"]) for r in trial_rows if r["train_seconds"] is not None
        ]
        res_summary = {
            "total_trial_executions": len(trial_rows),
            "total_final_evals": len(eval_rows),
            "total_repro_runs": 1,
            "total_container_executions": len(trial_rows) + len(eval_rows) + 1,
            "total_trial_wall_seconds": round(sum(wall_vals), 4),
            "mean_trial_wall_seconds": round(statistics.mean(wall_vals), 4),
            "total_trial_train_seconds": round(sum(train_vals), 4),
            "non_training_overhead_pct": round((1.0 - sum(train_vals) / sum(wall_vals)) * 100.0, 2),
        }
        (out_root / "optimization_resource_summary.json").write_text(
            json.dumps(res_summary, indent=2), encoding="utf-8"
        )
        failures = [r for r in trial_rows if r["status"] != "COMPLETED"]
        (out_root / "optimization_failure_summary.json").write_text(
            json.dumps({"failed_count": len(failures), "failures": failures}, indent=2),
            encoding="utf-8",
        )
        (out_root / "optimization_study_summary.json").write_text(
            json.dumps(
                {
                    "optuna_version": opt_ctrl.optuna_version,
                    "n_startup_trials": opt_ctrl.n_startup_trials,
                    "tpe_guided_trials": sum(1 for r in trial_rows if r["is_tpe_guided"]),
                    "reproducibility_rerun": repro_summary,
                    "final_evaluations": eval_rows,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        (out_root / "optimization_manifest.json").write_text(
            json.dumps(
                {
                    "random_study_id": rs_study.study_id,
                    "optuna_study_id": opt_study.study_id,
                    "dataset_id": "breast_cancer",
                    "model_id": "logistic_regression",
                    "split_protocol": "stratified 60/20/20 train/val/test (seed=42)",
                    "image_id": APPROVED_IMAGE_ID,
                    "search_space_sha256": LOGISTIC_REGRESSION_SPACE.space_sha256,
                    "generated_at": utc_now().isoformat(),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        (out_root / "phase6_predictor_observations.json").write_text(
            json.dumps(pred_obs, indent=2), encoding="utf-8"
        )
        print(
            json.dumps(
                {
                    "rs_best_val_macro_f1": rs_best.best_objective_value,
                    "tpe_best_val_macro_f1": opt_best.best_objective_value,
                    "tpe_guided_trials": sum(1 for r in trial_rows if r["is_tpe_guided"]),
                    "final_evals": eval_rows,
                    "repro": repro_summary,
                    "resources": res_summary,
                },
                indent=2,
            )
        )
    finally:
        ostore.close()


if __name__ == "__main__":
    main()
