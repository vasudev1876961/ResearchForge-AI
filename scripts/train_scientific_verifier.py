"""Manual-execution-only Scientific Verifier runner (Phase 10.2.2).

Enforces official SciFact train-only partitioning (868 records before exact
in-train deduplication), connected claim-document component grouping, shortcut
diagnostic modes, OOF persistence, hash-bound approval, and optional final refit.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

from researchforge.execution.contracts import ExecutionRequest, ExecutionResourceLimits
from researchforge.execution.readiness import load_readiness
from researchforge.execution.wsl import WslDockerRunner
from researchforge.experiments import APPROVED_IMAGE_ID
from researchforge.training import (
    VERIFIER_FEATURE_SCHEMA_VERSION,
    ModelTrainingConfig,
    assign_claim_doc_components,
    component_size_summary,
    compute_group_overlap,
    create_training_approval,
    deduplicate_train_texts,
    partition_scifact_official,
    resolve_verifier_candidates,
    validate_final_selection,
    verify_training_approval,
)

_JOB_SCRIPT = Path(__file__).parent / "sandbox_jobs" / "verifier_job.py"


def _runtime_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"


def main() -> None:
    parser = argparse.ArgumentParser(description="Manual Scientific Verifier training runner.")
    parser.add_argument("--dry-run", action="store_true", help="Print plan without fitting.")
    parser.add_argument(
        "--candidate-set", type=str, default="phase10_2", choices=("full", "phase10_2")
    )
    parser.add_argument("--mode", type=str, default="cv", choices=("cv", "final"))
    parser.add_argument(
        "--text-mode",
        type=str,
        default="joint",
        choices=("joint", "claim_only", "evidence_only"),
    )
    parser.add_argument("--selected-candidate", type=str, default="tfidf_logreg_c1")
    parser.add_argument("--cv-metrics-json", type=str, default=None)
    parser.add_argument("--override-reason", type=str, default=None)
    parser.add_argument("--approved-by", type=str, default=None)
    args = parser.parse_args()

    candidates = resolve_verifier_candidates(args.candidate_set)
    trainable = [str(c["name"]) for c in candidates if str(c["name"]) != "v0_deterministic_lexical"]
    planned_fits = 1 if args.mode == "final" else len(trainable) * 5

    root = _runtime_root()
    sf_path = root / "phase9_1" / "final" / "scifact_verifier_records.jsonl"
    raw_rows = [
        json.loads(ln) for ln in sf_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ]
    train_raw, dev_raw = partition_scifact_official(raw_rows)
    train_dedup, dup_dropped = deduplicate_train_texts(train_raw)
    comp_ids = assign_claim_doc_components(train_dedup)
    comp_stats = component_size_summary(comp_ids)
    overlap = compute_group_overlap(train_dedup, dev_raw)

    plan = {
        "component": "SCIENTIFIC_VERIFIER",
        "mode": args.mode,
        "text_mode": args.text_mode,
        "feature_schema_version": VERIFIER_FEATURE_SCHEMA_VERSION,
        "candidate_set": args.candidate_set,
        "candidate_names": [args.selected_candidate] if args.mode == "final" else trainable,
        "official_train_records": len(train_raw),
        "train_dedup_records": len(train_dedup),
        "train_duplicates_dropped": dup_dropped,
        "official_dev_held_out": len(dev_raw),
        "grouping": "connected_claim_doc_component (excluding sentinel doc_id='none')",
        "component_summary": comp_stats,
        "train_dev_overlap": overlap,
        "folds": 1 if args.mode == "final" else 5,
        "total_planned_fits": planned_fits,
        "estimated_cpu_seconds": round(planned_fits * 0.5, 2),
        "serialization_format": "joblib_local_verified" if args.mode == "final" else "none",
    }
    if args.dry_run:
        print(json.dumps(plan, indent=2))
        return
    if not args.approved_by:
        raise SystemExit("Refusing to train without explicit --approved-by <reviewer>.")

    if args.mode == "final" and args.cv_metrics_json:
        cv_data = json.loads(Path(args.cv_metrics_json).read_text(encoding="utf-8"))
        cv_winner = str(max(cv_data["summary"], key=lambda r: r["mean_macro_f1"])["candidate"])
        validate_final_selection(
            selected_candidate=args.selected_candidate,
            cv_winner=cv_winner,
            override_reason=args.override_reason,
        )

    readiness = load_readiness(root / "execution_readiness.json")
    if readiness is None or not readiness.is_ready_for(image_id=APPROVED_IMAGE_ID):
        raise SystemExit("Sandbox readiness check failed.")

    prepared_lines = [
        json.dumps(
            {
                "source_id": r["source_id"],
                "text": r["text"],
                "label": r["label"],
                "cv_group": gid,
            }
        )
        for r, gid in zip(train_dedup, comp_ids, strict=True)
    ]
    prep_text = "\n".join(prepared_lines) + "\n"
    job_code = _JOB_SCRIPT.read_text(encoding="utf-8")
    ds_sha = hashlib.sha256(prep_text.encode("utf-8")).hexdigest()
    code_sha = hashlib.sha256(job_code.encode("utf-8")).hexdigest()

    cfg = ModelTrainingConfig(
        component="SCIENTIFIC_VERIFIER",
        dataset_version="scifact-v1.0-official-train-dedup",
        dataset_sha256=ds_sha,
        feature_schema_version=VERIFIER_FEATURE_SCHEMA_VERSION,
        model_family=args.selected_candidate if args.mode == "final" else args.candidate_set,
        hyperparameters={
            "plan": plan,
            "job_code_sha256": code_sha,
            "max_planned_fits": planned_fits,
        },
        evaluation_protocol="connected_claim_doc_component_5fold",
    )
    approval = create_training_approval(cfg, approved_by=args.approved_by)
    verify_training_approval(approval, cfg)

    stage = root / "phase10_2_2" / "verifier"
    src_dir, in_dir, out_dir = stage / "workspace", stage / "input", stage / "output"
    for d in (src_dir, in_dir, out_dir):
        d.mkdir(parents=True, exist_ok=True)
    (out_dir / f"approval_verifier_{args.mode}_{args.text_mode}.json").write_text(
        approval.model_dump_json(indent=2), encoding="utf-8"
    )
    (in_dir / "scifact_train.jsonl").write_text(prep_text, encoding="utf-8")
    (src_dir / "verifier_job.py").write_text(job_code, encoding="utf-8")
    (src_dir / "config.json").write_text(
        json.dumps(
            {
                "mode": args.mode,
                "text_mode": args.text_mode,
                "candidate_names": trainable,
                "selected_candidate": args.selected_candidate,
                "approval_sha256": approval.approval_sha256,
            }
        ),
        encoding="utf-8",
    )

    req = ExecutionRequest(
        execution_id=f"p1022-ver-{args.mode}-{args.text_mode}",
        workflow_id="phase10_2_2-verifier",
        plan_sha256=code_sha,
        project_id="phase10_2_2-verifier",
        project_sha256=code_sha,
        file_manifest_sha256=ds_sha,
        dependency_manifest_sha256=code_sha,
        image_digest=APPROVED_IMAGE_ID,
        entrypoint="verifier_job.py",
        arguments=("config.json",),
        limits=ExecutionResourceLimits(
            cpus=1.0,
            memory_mb=512,
            pids_limit=64,
            wall_timeout_seconds=240,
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
