"""Gate 4 & 7: Artifact-only verification recovery for all 46 Phase 9.1 failures.

NO model retraining is performed. Preserves original SQLite failure statuses verbatim
and writes auditable recovery CSV/JSON exports outside OneDrive under `phase9_2/`.
"""

from __future__ import annotations

import csv
import json
import os
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from researchforge.core.models import utc_now
from researchforge.experiments.metrics import load_predictions_csv, verify_reported_metrics
from researchforge.training_data import (
    IntelligenceComponent,
    LabelOrigin,
    TrainingDataStore,
    TrainingRecord,
    assess_component_readiness,
    record_content_hash,
    validate_training_record,
)


def main() -> None:
    root = Path(os.environ["LOCALAPPDATA"]) / "ResearchForgeAI"
    out_dir = root / "phase9_2"
    out_dir.mkdir(parents=True, exist_ok=True)
    db_path = root / "data" / "researchforge.sqlite3"
    obs_path = root / "phase9_1" / "predictor_study" / "observations.jsonl"
    obs_rows = [
        json.loads(line)
        for line in obs_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    con = sqlite3.connect(db_path)
    cur = con.cursor()
    td_store = TrainingDataStore(db_path)
    td_store.initialize()

    comparison_rows: list[dict[str, Any]] = []
    recovered_count = 0
    still_failed: list[str] = []
    ingested_new = 0
    dup_count = 0
    by_model_recovered: Counter[str] = Counter()

    try:
        for obs in obs_rows:
            h = obs["config_sha256"]
            rec = cur.execute(
                "SELECT run_id, group_id, dataset_id, model_id, seed, status, run_json "
                "FROM experiment_runs_v5 WHERE config_sha256 = ? ORDER BY updated_at DESC LIMIT 1",
                (h,),
            ).fetchone()
            if rec is None:
                still_failed.append(f"missing_db:{h}")
                continue
            run_id, group_id, ds_id, model_id, seed, orig_status, rjson_s = rec
            rj = json.loads(rjson_s)
            run_out = root / "experiments" / "p91_obs" / group_id / run_id / "output"
            pred_path = run_out / "predictions.csv"
            metrics_path = run_out / "metrics.json"

            if not pred_path.exists() or not metrics_path.exists():
                still_failed.append(f"missing_artifact:{run_id}")
                continue

            reported = json.loads(metrics_path.read_text(encoding="utf-8"))
            yt, yp, yprob = load_predictions_csv(pred_path)
            ver = verify_reported_metrics(
                run_id=run_id, reported=reported, y_true=yt, y_pred=yp, y_prob=yprob
            )
            new_status = "COMPLETED_VERIFIED" if ver.verified else "STILL_FAILED"
            if orig_status == "VERIFICATION_FAILED" and ver.verified:
                recovered_count += 1
                by_model_recovered[model_id] += 1
            if not ver.verified:
                still_failed.append(run_id)

            comparison_rows.append(
                {
                    "run_id": run_id,
                    "config_sha256": h,
                    "dataset_id": ds_id,
                    "model_id": model_id,
                    "seed": seed,
                    "original_status": orig_status,
                    "recovered_status": new_status,
                    "verified_with_eps": sys.float_info.epsilon,
                    "discrepancies_after_fix": json.dumps(ver.discrepancies),
                }
            )

            # Ingest eligible verified observation into SQLite v9 training registry
            if ver.verified:
                text_s = f"p91_obs dataset={ds_id} model={model_id} seed={seed}"
                lbl = (
                    str(reported["macro_f1"]) if reported.get("macro_f1") is not None else None
                )
                tr = TrainingRecord(
                    component=IntelligenceComponent.EXPERIMENT_PREDICTOR,
                    source_id=f"p91-obs-{run_id}",
                    group_id=f"ds:{ds_id}:cfg:{h[:12]}",
                    text=text_s,
                    features={
                        "dataset_id": ds_id,
                        "model_id": model_id,
                        "seed": seed,
                        "hyperparameters": rj["config"].get("hyperparameters", {}),
                        "observed_accuracy": reported.get("accuracy"),
                        "observed_macro_f1": reported.get("macro_f1"),
                        "observed_roc_auc": reported.get("roc_auc"),
                        "observed_log_loss": reported.get("log_loss"),
                        "observed_train_seconds": reported.get("train_seconds"),
                        "observed_inference_seconds": reported.get("inference_seconds"),
                        "observed_wall_seconds": rj.get("wall_seconds"),
                    },
                    label=lbl,
                    label_origin=LabelOrigin.EXECUTION_VERIFIED,
                    license_spdx="internal-observed",
                    is_synthetic=False,
                    is_mock=False,
                    content_sha256=record_content_hash(
                        component=IntelligenceComponent.EXPERIMENT_PREDICTOR,
                        source_id=f"p91-obs-{run_id}",
                        group_id=f"ds:{ds_id}:cfg:{h[:12]}",
                        text=text_s,
                        label=lbl,
                    ),
                )
                clean, _ = validate_training_record(tr)
                if td_store.save_record(clean):
                    ingested_new += 1
                else:
                    dup_count += 1

        all_recs = td_store.list_records()
        pred_readiness = assess_component_readiness(
            IntelligenceComponent.EXPERIMENT_PREDICTOR, all_recs
        )
    finally:
        con.close()
        td_store.close()

    with (out_dir / "original_vs_recovered_verification.csv").open(
        "w", newline="", encoding="utf-8"
    ) as fh:
        w = csv.DictWriter(fh, fieldnames=list(comparison_rows[0].keys()))
        w.writeheader()
        w.writerows(comparison_rows)

    report = {
        "total_matrix_runs": len(obs_rows),
        "original_completed": sum(
            1 for r in comparison_rows if r["original_status"] == "COMPLETED"
        ),
        "original_verification_failed": sum(
            1 for r in comparison_rows if r["original_status"] == "VERIFICATION_FAILED"
        ),
        "recovered_count": recovered_count,
        "recovered_by_model": dict(by_model_recovered),
        "still_failed_count": len(still_failed),
        "still_failed_ids": still_failed,
        "reruns_needed": len(still_failed),
        "ingested_new_predictor_records": ingested_new,
        "duplicate_skipped": dup_count,
        "predictor_readiness": pred_readiness.model_dump(mode="json"),
        "verifier_fix": (
            "compute_log_loss default eps changed from 1e-15 to sys.float_info.epsilon "
            "(matches sklearn >= 1.5)"
        ),
        "generated_at": utc_now().isoformat(),
    }
    (out_dir / "verification_recovery_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    (out_dir / "pending_rerun_manifest.json").write_text(
        json.dumps({"reruns_needed": len(still_failed), "configs": still_failed}, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
