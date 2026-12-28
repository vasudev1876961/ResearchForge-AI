"""Execute Gate F (smoke), Gate G (27-run benchmark), Gate H (9 report files),
Gate I (reproducibility rerun), and Gate K (observed predictor training records).

All runs execute through the real ResearchForge `ExperimentRunner` and
`SequentialScheduler` inside the hardened WSL2 Docker sandbox (`researchforge-sandbox:phase4.1`).
No host execution of scientific code. No fabricated values.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import statistics
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from researchforge.core.models import utc_now
from researchforge.experiments import (
    APPROVED_IMAGE_ID,
    MVP_BENCHMARK_DATASETS,
    MVP_BENCHMARK_MODELS,
    MVP_BENCHMARK_SEEDS,
    ExperimentPredictorRecord,
    ExperimentRunner,
    ExperimentStatus,
    ExperimentStore,
    SequentialScheduler,
    aggregate_experiment_runs,
    create_group_approval,
    expand_experiment_matrix,
    get_dataset,
    template_sha256,
)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _runtime_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"


def main() -> None:
    runtime_root = _runtime_root()
    db_path = runtime_root / "data" / "researchforge.db"
    report_dir = runtime_root / "experiments" / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)

    store = ExperimentStore(db_path)
    store.initialize()
    runner = ExperimentRunner(store=store, runtime_root=runtime_root)
    scheduler = SequentialScheduler(store=store, runner=runner)

    try:
        # ------------------------------------------------------------------
        # Gate F: 1 separately tracked smoke experiment
        # ------------------------------------------------------------------
        smoke_group, smoke_runs = expand_experiment_matrix(
            name="phase5-smoke-bc-lr-42",
            datasets=("breast_cancer",),
            models=("logistic_regression",),
            seeds=(42,),
            objective="Gate F smoke test: Breast Cancer, Logistic Regression, seed 42.",
        )
        store.save_group(smoke_group, smoke_runs)
        smoke_approval = create_group_approval(
            smoke_group,
            smoke_runs,
            approved_by="user-phase5-authorization",
            note="Authorized Gate F smoke test",
        )
        store.save_group_approval(smoke_approval)
        store.update_group(
            smoke_group.model_copy(
                update={
                    "approval_granted": True,
                    "approved_by": "user-phase5-authorization",
                    "status": ExperimentStatus.APPROVED,
                }
            )
        )
        smoke_res = scheduler.run_group(
            group_id=smoke_group.group_id, approval=smoke_approval, run_tag="smoke"
        )
        smoke_run = store.list_group_runs(smoke_group.group_id)[0]
        print(
            json.dumps(
                {
                    "gate": "F_smoke",
                    "group_id": smoke_group.group_id,
                    "run_id": smoke_run.run_id,
                    "status": str(smoke_run.status),
                    "metrics_verified": smoke_run.metrics_verified,
                    "accuracy": smoke_run.metrics.get("accuracy"),
                    "roc_auc": smoke_run.metrics.get("roc_auc"),
                    "log_loss": smoke_run.metrics.get("log_loss"),
                    "wall_seconds": smoke_run.wall_seconds,
                }
            ),
            flush=True,
        )
        if smoke_res.completed_count != 1 or not smoke_run.metrics_verified:
            raise RuntimeError(f"Gate F smoke experiment failed: {smoke_res}")

        # ------------------------------------------------------------------
        # Gate G: Full 27-run sequential benchmark (3 datasets x 3 models x 3 seeds)
        # ------------------------------------------------------------------
        bench_group, bench_runs = expand_experiment_matrix(
            name="phase5-mvp-benchmark-3x3x3",
            datasets=MVP_BENCHMARK_DATASETS,
            models=MVP_BENCHMARK_MODELS,
            seeds=MVP_BENCHMARK_SEEDS,
            objective=(
                "Compare Logistic Regression, Random Forest, and SVM across "
                "breast_cancer, wine, and digits over deterministic seeds 42, 123, 2026."
            ),
        )
        store.save_group(bench_group, bench_runs)
        bench_approval = create_group_approval(
            bench_group,
            bench_runs,
            approved_by="user-phase5-authorization",
            note="Authorized Gate G 27-run sequential benchmark",
        )
        store.save_group_approval(bench_approval)
        store.update_group(
            bench_group.model_copy(
                update={
                    "approval_granted": True,
                    "approved_by": "user-phase5-authorization",
                    "status": ExperimentStatus.APPROVED,
                }
            )
        )
        bench_res = scheduler.run_group(
            group_id=bench_group.group_id, approval=bench_approval, run_tag="benchmark_27"
        )
        final_runs = store.list_group_runs(bench_group.group_id)
        print(
            json.dumps(
                {
                    "gate": "G_benchmark_27",
                    "group_id": bench_group.group_id,
                    "group_status": str(bench_res.group_status),
                    "executed_count": bench_res.executed_count,
                    "completed_count": bench_res.completed_count,
                    "failed_count": bench_res.failed_count,
                    "skipped_count": bench_res.skipped_count,
                }
            ),
            flush=True,
        )

        # ------------------------------------------------------------------
        # Gate I: 1 separately tracked reproducibility rerun
        # ------------------------------------------------------------------
        repro_group, repro_runs = expand_experiment_matrix(
            name="phase5-repro-bc-lr-42",
            datasets=("breast_cancer",),
            models=("logistic_regression",),
            seeds=(42,),
            objective="Gate I reproducibility rerun matching benchmark configuration.",
        )
        store.save_group(repro_group, repro_runs)
        repro_approval = create_group_approval(
            repro_group,
            repro_runs,
            approved_by="user-phase5-authorization",
            note="Authorized Gate I reproducibility rerun",
        )
        store.save_group_approval(repro_approval)
        store.update_group(
            repro_group.model_copy(
                update={
                    "approval_granted": True,
                    "approved_by": "user-phase5-authorization",
                    "status": ExperimentStatus.APPROVED,
                }
            )
        )
        repro_res = scheduler.run_group(
            group_id=repro_group.group_id, approval=repro_approval, run_tag="repro"
        )
        repro_run = store.list_group_runs(repro_group.group_id)[0]

        orig_match = next(
            r
            for r in final_runs
            if r.config.dataset_id == "breast_cancer"
            and r.config.model_id == "logistic_regression"
            and r.config.seed == 42
        )
        orig_pred = bench_res.run_dirs[orig_match.run_id] / "output" / "predictions.csv"
        repro_pred = repro_res.run_dirs[repro_run.run_id] / "output" / "predictions.csv"
        repro_summary = {
            "original_run_id": orig_match.run_id,
            "repro_run_id": repro_run.run_id,
            "config_sha256_match": orig_match.config_sha256 == repro_run.config_sha256,
            "split_sha256_match": orig_match.metrics.get("split_sha256")
            == repro_run.metrics.get("split_sha256"),
            "predictions_sha256_match": _sha256_file(orig_pred) == _sha256_file(repro_pred),
            "accuracy_match": orig_match.metrics.get("accuracy")
            == repro_run.metrics.get("accuracy"),
            "macro_f1_match": orig_match.metrics.get("macro_f1")
            == repro_run.metrics.get("macro_f1"),
            "roc_auc_match": orig_match.metrics.get("roc_auc") == repro_run.metrics.get("roc_auc"),
            "log_loss_match": orig_match.metrics.get("log_loss")
            == repro_run.metrics.get("log_loss"),
        }
        print(json.dumps({"gate": "I_reproducibility", **repro_summary}), flush=True)

        # Verify split equality across all 3 models per (dataset, seed)
        splits_by_ds_seed: dict[tuple[str, int], set[str]] = defaultdict(set)
        for r in final_runs:
            sh = r.metrics.get("split_sha256")
            if isinstance(sh, str):
                splits_by_ds_seed[(r.config.dataset_id, r.config.seed)].add(sh)
        all_splits_identical = all(len(v) == 1 for v in splits_by_ds_seed.values())

        # ------------------------------------------------------------------
        # Gate H: Write all 9 required benchmark files
        # ------------------------------------------------------------------
        run_rows: list[dict[str, Any]] = []
        for r in final_runs:
            run_rows.append(
                {
                    "run_id": r.run_id,
                    "group_id": r.group_id,
                    "dataset_id": r.config.dataset_id,
                    "model_id": r.config.model_id,
                    "seed": r.config.seed,
                    "status": str(r.status),
                    "config_sha256": r.config_sha256,
                    "split_sha256": r.metrics.get("split_sha256"),
                    "accuracy": r.metrics.get("accuracy"),
                    "balanced_accuracy": r.metrics.get("balanced_accuracy"),
                    "precision_macro": r.metrics.get("precision_macro"),
                    "recall_macro": r.metrics.get("recall_macro"),
                    "macro_f1": r.metrics.get("macro_f1"),
                    "weighted_f1": r.metrics.get("weighted_f1"),
                    "mcc": r.metrics.get("mcc"),
                    "roc_auc": r.metrics.get("roc_auc"),
                    "roc_auc_strategy": r.metrics.get("roc_auc_strategy"),
                    "log_loss": r.metrics.get("log_loss"),
                    "n_train": r.metrics.get("n_train"),
                    "n_test": r.metrics.get("n_test"),
                    "train_seconds": r.train_seconds,
                    "inference_seconds": r.inference_seconds,
                    "wall_seconds": r.wall_seconds,
                    "artifact_bytes": r.metrics.get("artifact_bytes"),
                    "metrics_verified": r.metrics_verified,
                    "error": r.error,
                }
            )

        (report_dir / "benchmark_run_results.json").write_text(
            json.dumps(run_rows, indent=2), encoding="utf-8"
        )
        with (report_dir / "benchmark_run_results.csv").open(
            "w", newline="", encoding="utf-8"
        ) as fh:
            w = csv.DictWriter(fh, fieldnames=list(run_rows[0].keys()))
            w.writeheader()
            w.writerows(run_rows)

        agg_metrics = (
            "accuracy",
            "balanced_accuracy",
            "precision_macro",
            "recall_macro",
            "macro_f1",
            "weighted_f1",
            "roc_auc",
            "log_loss",
        )
        aggs = [
            a.model_dump(mode="json")
            for a in aggregate_experiment_runs(final_runs, metric_names=agg_metrics)
        ]
        (report_dir / "benchmark_aggregate_results.json").write_text(
            json.dumps(aggs, indent=2), encoding="utf-8"
        )
        with (report_dir / "benchmark_aggregate_results.csv").open(
            "w", newline="", encoding="utf-8"
        ) as fh:
            w = csv.DictWriter(fh, fieldnames=list(aggs[0].keys()))
            w.writeheader()
            w.writerows(aggs)

        # Paired comparisons by (dataset, seed)
        by_ds_model_seed: dict[tuple[str, str, int], dict[str, Any]] = {}
        for r in final_runs:
            if r.status == ExperimentStatus.COMPLETED:
                by_ds_model_seed[(r.config.dataset_id, r.config.model_id, r.config.seed)] = (
                    r.metrics
                )
        pairs = [
            ("logistic_regression", "random_forest"),
            ("logistic_regression", "svm"),
            ("random_forest", "svm"),
        ]
        paired_rows: list[dict[str, Any]] = []
        for ds in MVP_BENCHMARK_DATASETS:
            for m_a, m_b in pairs:
                for metric in ("accuracy", "macro_f1", "roc_auc", "log_loss"):
                    diffs: list[float] = []
                    for s in MVP_BENCHMARK_SEEDS:
                        va = by_ds_model_seed.get((ds, m_a, s), {}).get(metric)
                        vb = by_ds_model_seed.get((ds, m_b, s), {}).get(metric)
                        if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
                            diffs.append(float(va) - float(vb))
                    paired_rows.append(
                        {
                            "dataset_id": ds,
                            "model_a": m_a,
                            "model_b": m_b,
                            "metric": metric,
                            "n_pairs": len(diffs),
                            "mean_diff_a_minus_b": round(statistics.mean(diffs), 6)
                            if diffs
                            else None,
                            "std_diff": round(statistics.stdev(diffs), 6)
                            if len(diffs) >= 2
                            else None,
                        }
                    )
        with (report_dir / "benchmark_paired_comparisons.csv").open(
            "w", newline="", encoding="utf-8"
        ) as fh:
            w = csv.DictWriter(fh, fieldnames=list(paired_rows[0].keys()))
            w.writeheader()
            w.writerows(paired_rows)

        wall_vals = [r.wall_seconds for r in final_runs if r.wall_seconds is not None]
        train_vals = [r.train_seconds for r in final_runs if r.train_seconds is not None]
        art_vals = [
            int(r.metrics["artifact_bytes"])
            for r in final_runs
            if isinstance(r.metrics.get("artifact_bytes"), (int, float))
        ]
        resource_summary = {
            "total_runs": len(final_runs),
            "total_wall_seconds": round(sum(wall_vals), 4),
            "mean_wall_seconds": round(statistics.mean(wall_vals), 4) if wall_vals else None,
            "max_wall_seconds": round(max(wall_vals), 4) if wall_vals else None,
            "total_train_seconds": round(sum(train_vals), 4),
            "total_artifact_bytes": sum(art_vals),
            "max_artifact_bytes": max(art_vals) if art_vals else None,
            "limits": {
                "max_concurrency": 1,
                "cpus": 1.0,
                "memory_mb": 512,
                "swap_disabled": True,
                "pids_limit": 64,
                "wall_timeout_seconds": 60,
                "tmpfs_mb": 64,
                "max_artifact_bytes": 50 * 1024 * 1024,
                "max_log_bytes": 5 * 1024 * 1024,
                "threads": 1,
            },
        }
        (report_dir / "benchmark_resource_summary.json").write_text(
            json.dumps(resource_summary, indent=2), encoding="utf-8"
        )

        failures = [
            {"run_id": r.run_id, "status": str(r.status), "error": r.error}
            for r in final_runs
            if r.status != ExperimentStatus.COMPLETED
        ]
        (report_dir / "benchmark_failure_summary.json").write_text(
            json.dumps({"failed_count": len(failures), "failures": failures}, indent=2),
            encoding="utf-8",
        )

        verification_summary = {
            "total_runs": len(final_runs),
            "verified_count": sum(1 for r in final_runs if r.metrics_verified is True),
            "all_splits_identical_per_dataset_seed": all_splits_identical,
            "reproducibility_rerun": repro_summary,
        }
        (report_dir / "benchmark_verification_summary.json").write_text(
            json.dumps(verification_summary, indent=2), encoding="utf-8"
        )

        manifest = {
            "benchmark_group_id": bench_group.group_id,
            "benchmark_group_sha256": bench_group.group_sha256,
            "benchmark_approval_id": bench_approval.approval_id,
            "benchmark_approval_sha256": bench_approval.approval_sha256,
            "smoke_group_id": smoke_group.group_id,
            "repro_group_id": repro_group.group_id,
            "image_id": APPROVED_IMAGE_ID,
            "template_sha256": template_sha256(),
            "datasets": list(MVP_BENCHMARK_DATASETS),
            "models": list(MVP_BENCHMARK_MODELS),
            "seeds": list(MVP_BENCHMARK_SEEDS),
            "total_benchmark_runs": len(final_runs),
            "completed_benchmark_runs": bench_res.completed_count,
            "report_dir": str(report_dir),
            "generated_at": utc_now().isoformat(),
        }
        (report_dir / "benchmark_manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )

        # ------------------------------------------------------------------
        # Gate K: Emit genuine observed training records (NO model training!)
        # ------------------------------------------------------------------
        predictor_records: list[dict[str, Any]] = []
        for r in final_runs:
            ds = get_dataset(r.config.dataset_id)
            rec = ExperimentPredictorRecord(
                dataset_id=r.config.dataset_id,
                n_samples=ds.n_samples,
                n_features=ds.n_features,
                n_classes=ds.n_classes,
                model_id=r.config.model_id,
                config_sha256=r.config_sha256,
                observed_train_seconds=r.train_seconds,
                observed_wall_seconds=r.wall_seconds,
                observed_accuracy=r.metrics.get("accuracy"),
                observed_macro_f1=r.metrics.get("macro_f1"),
                completed=(r.status == ExperimentStatus.COMPLETED),
                is_mock=False,
            )
            predictor_records.append(rec.model_dump(mode="json"))
        (report_dir / "predictor_training_records.json").write_text(
            json.dumps(predictor_records, indent=2), encoding="utf-8"
        )
        print(
            json.dumps(
                {
                    "gate": "H_K_complete",
                    "report_dir": str(report_dir),
                    "all_splits_identical_per_dataset_seed": all_splits_identical,
                    "predictor_records": len(predictor_records),
                }
            ),
            flush=True,
        )
    finally:
        store.close()


if __name__ == "__main__":
    main()
