"""Manual-execution-only Experiment Predictor runner (Phase 10.2.2).

Under the Mandatory Manual Training and Live Monitoring Policy, DO NOT invoke
without explicit user execution. Always supports `--dry-run` without fitting.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

from researchforge.execution.contracts import ExecutionRequest, ExecutionResourceLimits
from researchforge.execution.readiness import load_readiness
from researchforge.execution.wsl import WslDockerRunner
from researchforge.experiments import APPROVED_IMAGE_ID
from researchforge.training import (
    ABLATION_SETS,
    PREDICTOR_FEATURE_SCHEMA_V2_VERSION,
    ModelTrainingConfig,
    assert_no_target_leakage,
    build_predictor_feature_row,
    create_training_approval,
    filter_predictor_eligible_records,
    resolve_predictor_candidates,
    validate_final_selection,
    verify_training_approval,
)

_JOB_SCRIPT = Path(__file__).parent / "sandbox_jobs" / "predictor_job.py"


def _runtime_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"


def _prepare_rows(
    raw_rows: list[str],
    *,
    target: str,
    feature_set: str,
) -> tuple[list[dict[str, Any]], int]:
    parsed = [json.loads(r) for r in raw_rows]
    eligible, excluded = filter_predictor_eligible_records(parsed, target=target)
    prepared: list[dict[str, Any]] = []
    for rec in eligible:
        feats = rec.get("features", {})
        prepared.append(
            {
                "record_id": str(rec.get("record_id", "")),
                "dataset_id": str(feats.get("dataset_id", "unknown")),
                "group_id": str(rec.get("group_id", "")),
                "x": build_predictor_feature_row(rec, feature_set=feature_set),
                "y": float(feats[f"observed_{target}"]),
            }
        )
    return prepared, len(excluded)


def main() -> None:
    parser = argparse.ArgumentParser(description="Manual Experiment Predictor training runner.")
    parser.add_argument("--dry-run", action="store_true", help="Print plan without fitting.")
    parser.add_argument("--target", type=str, default="macro_f1")
    parser.add_argument(
        "--feature-set",
        type=str,
        default="v2_full",
        choices=tuple(ABLATION_SETS.keys()),
    )
    parser.add_argument("--protocol", type=str, default="lodo", choices=("lodo", "grouped"))
    parser.add_argument("--candidate-set", type=str, default="full", choices=("full", "phase10_1"))
    parser.add_argument("--mode", type=str, default="cv", choices=("cv", "final"))
    parser.add_argument("--selected-candidate", type=str, default="et_100")
    parser.add_argument("--cv-metrics-json", type=str, default=None)
    parser.add_argument("--override-reason", type=str, default=None)
    parser.add_argument("--approved-by", type=str, default=None)
    args = parser.parse_args()

    feature_names = ABLATION_SETS[args.feature_set]
    assert_no_target_leakage(feature_names)
    candidates = resolve_predictor_candidates(args.candidate_set)
    cand_names = [str(c["name"]) for c in candidates]
    n_folds = 4 if args.protocol == "lodo" else 5
    planned_fits = 1 if args.mode == "final" else len(cand_names) * n_folds
    rec_default = 204 if args.target == "macro_f1" else 241

    plan = {
        "component": "EXPERIMENT_PREDICTOR",
        "mode": args.mode,
        "target": args.target,
        "protocol": args.protocol,
        "feature_schema_version": PREDICTOR_FEATURE_SCHEMA_V2_VERSION,
        "feature_set": args.feature_set,
        "feature_count": len(feature_names),
        "feature_names": list(feature_names),
        "candidate_set": args.candidate_set,
        "candidate_names": [args.selected_candidate] if args.mode == "final" else cand_names,
        "expected_eligible_records": rec_default,
        "folds": 1 if args.mode == "final" else n_folds,
        "total_planned_fits": planned_fits,
        "estimated_cpu_seconds": round(planned_fits * 0.15, 2),
        "serialization_format": "joblib_local_verified" if args.mode == "final" else "none",
    }
    if args.dry_run:
        print(json.dumps(plan, indent=2))
        return
    if not args.approved_by:
        raise SystemExit("Refusing to train without explicit --approved-by <reviewer>.")

    if args.mode == "final" and args.cv_metrics_json:
        cv_data = json.loads(Path(args.cv_metrics_json).read_text(encoding="utf-8"))
        cv_winner = str(min(cv_data["summary"], key=lambda r: r["mean_mae"])["candidate"])
        validate_final_selection(
            selected_candidate=args.selected_candidate,
            cv_winner=cv_winner,
            override_reason=args.override_reason,
        )

    root = _runtime_root()
    readiness = load_readiness(root / "execution_readiness.json")
    if readiness is None or not readiness.is_ready_for(image_id=APPROVED_IMAGE_ID):
        raise SystemExit("Sandbox readiness check failed.")

    con = sqlite3.connect(root / "data" / "researchforge.sqlite3")
    raw_rows = [
        r[0]
        for r in con.execute(
            "SELECT record_json FROM training_records_v9 WHERE component = 'EXPERIMENT_PREDICTOR'"
        ).fetchall()
    ]
    con.close()
    prepared, excluded_count = _prepare_rows(
        raw_rows, target=args.target, feature_set=args.feature_set
    )
    prep_text = "\n".join(json.dumps(r) for r in prepared) + "\n"
    job_code = _JOB_SCRIPT.read_text(encoding="utf-8")
    ds_sha = hashlib.sha256(prep_text.encode("utf-8")).hexdigest()
    code_sha = hashlib.sha256(job_code.encode("utf-8")).hexdigest()

    cfg = ModelTrainingConfig(
        component="EXPERIMENT_PREDICTOR",
        dataset_version="phase9_2-reconciled-v2",
        dataset_sha256=ds_sha,
        feature_schema_version=PREDICTOR_FEATURE_SCHEMA_V2_VERSION,
        model_family=args.selected_candidate if args.mode == "final" else args.candidate_set,
        hyperparameters={
            "plan": plan,
            "actual_eligible_records": len(prepared),
            "excluded_records": excluded_count,
            "job_code_sha256": code_sha,
            "max_planned_fits": planned_fits,
        },
        target_name=args.target,
        evaluation_protocol=args.protocol,
    )
    approval = create_training_approval(cfg, approved_by=args.approved_by)
    verify_training_approval(approval, cfg)

    stage = root / "phase10_2_2" / "predictor"
    src_dir, in_dir, out_dir = stage / "workspace", stage / "input", stage / "output"
    for d in (src_dir, in_dir, out_dir):
        d.mkdir(parents=True, exist_ok=True)
    (out_dir / f"approval_{args.target}_{args.protocol}_{args.mode}.json").write_text(
        approval.model_dump_json(indent=2), encoding="utf-8"
    )
    (in_dir / "predictor_prepared.jsonl").write_text(prep_text, encoding="utf-8")
    (src_dir / "predictor_job.py").write_text(job_code, encoding="utf-8")
    (src_dir / "config.json").write_text(
        json.dumps(
            {
                "target": args.target,
                "mode": args.mode,
                "protocol": args.protocol,
                "feature_schema_version": PREDICTOR_FEATURE_SCHEMA_V2_VERSION,
                "feature_names": list(feature_names),
                "candidate_names": cand_names,
                "selected_candidate": args.selected_candidate,
                "approval_sha256": approval.approval_sha256,
            }
        ),
        encoding="utf-8",
    )

    req = ExecutionRequest(
        execution_id=f"p1022-pred-{args.target}-{args.protocol}-{args.mode}",
        workflow_id="phase10_2_2-predictor",
        plan_sha256=code_sha,
        project_id="phase10_2_2-predictor",
        project_sha256=code_sha,
        file_manifest_sha256=ds_sha,
        dependency_manifest_sha256=code_sha,
        image_digest=APPROVED_IMAGE_ID,
        entrypoint="predictor_job.py",
        arguments=("config.json",),
        limits=ExecutionResourceLimits(
            cpus=1.0,
            memory_mb=512,
            pids_limit=64,
            wall_timeout_seconds=180,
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
