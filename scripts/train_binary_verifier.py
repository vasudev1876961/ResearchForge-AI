"""Manual-execution-only Binary Scientific Entailment runner (Task A, Phase 10.2.6).

Uses ONLY the 564 SOURCE_ANNOTATED_GOLD SciFact full-abstract records
(370 SUPPORTED, 194 CONTRADICTED, 0 empty evidence, 0 weak negatives).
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
    ModelTrainingConfig,
    assign_claim_doc_components,
    component_size_summary,
    create_training_approval,
    validate_final_selection,
    verify_training_approval,
)

_JOB_SCRIPT = Path(__file__).parent / "sandbox_jobs" / "binary_verifier_job.py"
_CANDIDATES = [
    "dummy_majority",
    "tfidf_logreg_c0.1",
    "tfidf_logreg_c1",
    "tfidf_linsvm_c1",
    "tfidf_sgd_log",
]


def _runtime_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"


def main() -> None:
    parser = argparse.ArgumentParser(description="Manual binary SUPPORTED vs CONTRADICTED runner.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--mode", choices=("cv", "final"), default="cv")
    parser.add_argument(
        "--text-mode", choices=("joint", "claim_only", "evidence_only"), default="joint"
    )
    parser.add_argument("--selected-candidate", default="tfidf_logreg_c1")
    parser.add_argument("--cv-metrics-json", default=None)
    parser.add_argument("--override-reason", default=None)
    parser.add_argument("--approved-by", default=None)
    args = parser.parse_args()

    root = _runtime_root()
    src_path = root / "phase10_2_4" / "verifier_dataset_v2" / "verifier_dataset_v2_train.jsonl"
    raw = [json.loads(ln) for ln in src_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    gold = [
        r
        for r in raw
        if r.get("label_provenance") == "SOURCE_ANNOTATED_GOLD"
        and r.get("label") in ("SUPPORTED", "CONTRADICTED")
    ]
    groups = assign_claim_doc_components(gold)
    comp_stats = component_size_summary(groups)
    planned_fits = 1 if args.mode == "final" else len(_CANDIDATES) * 5

    plan = {
        "task": "TASK_A_BINARY_SUPPORTED_VS_CONTRADICTED",
        "mode": args.mode,
        "text_mode": args.text_mode,
        "gold_records": len(gold),
        "labels": {
            "SUPPORTED": sum(1 for r in gold if r["label"] == "SUPPORTED"),
            "CONTRADICTED": sum(1 for r in gold if r["label"] == "CONTRADICTED"),
        },
        "weak_negatives_included": 0,
        "empty_evidence_count": sum(1 for r in gold if not r.get("abstract_text", "").strip()),
        "component_summary": comp_stats,
        "candidates": [args.selected_candidate] if args.mode == "final" else _CANDIDATES,
        "folds": 1 if args.mode == "final" else 5,
        "total_planned_fits": planned_fits,
        "estimated_cpu_seconds": round(planned_fits * 0.4, 2),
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

    prep_lines = [json.dumps({**r, "cv_group": g}) for r, g in zip(gold, groups, strict=True)]
    prep_text = "\n".join(prep_lines) + "\n"
    job_code = _JOB_SCRIPT.read_text(encoding="utf-8")
    ds_sha = hashlib.sha256(prep_text.encode("utf-8")).hexdigest()
    code_sha = hashlib.sha256(job_code.encode("utf-8")).hexdigest()
    cfg = ModelTrainingConfig(
        component="BINARY_SCIENTIFIC_VERIFIER",
        dataset_version="scifact-v2-gold-binary-564",
        dataset_sha256=ds_sha,
        model_family=args.selected_candidate if args.mode == "final" else "binary_cv",
        hyperparameters={"plan": plan, "job_code_sha256": code_sha},
        evaluation_protocol="connected_claim_doc_component_5fold",
    )
    approval = create_training_approval(cfg, approved_by=args.approved_by)
    verify_training_approval(approval, cfg)

    stage = root / "phase10_2_6" / "binary_verifier"
    src_dir, in_dir, out_dir = stage / "workspace", stage / "input", stage / "output"
    for d in (src_dir, in_dir, out_dir):
        d.mkdir(parents=True, exist_ok=True)
    (out_dir / f"approval_binary_{args.mode}_{args.text_mode}.json").write_text(
        approval.model_dump_json(indent=2), encoding="utf-8"
    )
    (in_dir / "binary_train.jsonl").write_text(prep_text, encoding="utf-8")
    (src_dir / "binary_verifier_job.py").write_text(job_code, encoding="utf-8")
    (src_dir / "config.json").write_text(
        json.dumps(
            {
                "mode": args.mode,
                "text_mode": args.text_mode,
                "candidate_names": _CANDIDATES,
                "selected_candidate": args.selected_candidate,
            }
        ),
        encoding="utf-8",
    )
    req = ExecutionRequest(
        execution_id=f"p1026-bin-{args.mode}-{args.text_mode}",
        workflow_id="phase10_2_6-binary-verifier",
        plan_sha256=code_sha,
        project_id="phase10_2_6-binary-verifier",
        project_sha256=code_sha,
        file_manifest_sha256=ds_sha,
        dependency_manifest_sha256=code_sha,
        image_digest=APPROVED_IMAGE_ID,
        entrypoint="binary_verifier_job.py",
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
