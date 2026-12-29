"""Manual-execution-only Scientific Verifier training runner (Phase 10.2).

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
    ModelTrainingConfig,
    build_verifier_dry_run_plan,
    create_training_approval,
    resolve_verifier_candidates,
    verify_training_approval,
)

_SANDBOX_VERIFY_TRAIN_CODE = '''"""Runs inside hardened WSL2 Docker sandbox (scikit-learn==1.6.1)."""
from __future__ import annotations
import json, pathlib, sys, time
import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, SGDClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

def main() -> None:
    rows = [json.loads(ln) for ln in pathlib.Path("/input/scifact.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
    out = pathlib.Path("/output")
    out.mkdir(parents=True, exist_ok=True)
    texts = [r["text"] for r in rows]
    labels = [r["label"] for r in rows]
    groups = [r["group_id"] for r in rows]
    print(f"[VERIFIER] n_records={len(rows)} | unique_docs={len(set(groups))}", flush=True)

    candidates = [
        ("dummy_majority", DummyClassifier(strategy="most_frequent")),
        ("tfidf_logreg_c1", Pipeline([("vec", TfidfVectorizer(ngram_range=(1, 2), max_features=20000)), ("clf", LogisticRegression(C=1.0, max_iter=1000, class_weight="balanced", random_state=42))])),
        ("tfidf_logreg_c10", Pipeline([("vec", TfidfVectorizer(ngram_range=(1, 2), max_features=20000)), ("clf", LogisticRegression(C=10.0, max_iter=1000, class_weight="balanced", random_state=42))])),
        ("tfidf_linsvm_c1", Pipeline([("vec", TfidfVectorizer(ngram_range=(1, 2), max_features=20000)), ("clf", LinearSVC(C=1.0, class_weight="balanced", random_state=42))])),
        ("tfidf_sgd_log", Pipeline([("vec", TfidfVectorizer(ngram_range=(1, 2), max_features=20000)), ("clf", SGDClassifier(loss="log_loss", alpha=1e-4, max_iter=30, random_state=42))])),
    ]
    gkf = GroupKFold(n_splits=5)
    y_arr = np.array(labels)
    g_arr = np.array(groups)
    results = []
    t0 = time.monotonic()
    for ci, (name, model) in enumerate(candidates, start=1):
        accs, f1s = [], []
        for fi, (tr, te) in enumerate(gkf.split(texts, y_arr, g_arr), start=1):
            X_tr = [texts[i] for i in tr]; X_te = [texts[i] for i in te]
            ft0 = time.perf_counter()
            model.fit(X_tr, y_arr[tr])
            pred = model.predict(X_te)
            dur = time.perf_counter() - ft0
            acc = float(accuracy_score(y_arr[te], pred))
            mf1 = float(f1_score(y_arr[te], pred, average="macro", zero_division=0))
            accs.append(acc); f1s.append(mf1)
            print(f"  [{ci}/{len(candidates)}] {name} | fold {fi}/5 | acc={acc:.4f} macro_f1={mf1:.4f} | {dur:.3f}s", flush=True)
        results.append({"candidate": name, "mean_accuracy": round(float(np.mean(accs)), 6), "mean_macro_f1": round(float(np.mean(f1s)), 6)})
    (out / "verifier_cv_eval.json").write_text(json.dumps({"elapsed_seconds": round(time.monotonic() - t0, 3), "results": results}, indent=2), encoding="utf-8")
    print(f"[DONE] best={max(results, key=lambda r: r['mean_macro_f1'])}", flush=True)

if __name__ == "__main__":
    main()
'''


def _runtime_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"


def main() -> None:
    parser = argparse.ArgumentParser(description="Manual Scientific Verifier training script.")
    parser.add_argument("--dry-run", action="store_true", help="Print plan without fitting.")
    parser.add_argument(
        "--candidate-set",
        type=str,
        default="phase10_2",
        choices=("full", "phase10_2"),
        help="Shared candidate registry slice (must match dry-run and execution).",
    )
    parser.add_argument(
        "--mode",
        type=str,
        default="cv",
        choices=("cv", "shortcut", "final"),
        help="cv: grouped CV; shortcut: claim/evidence-only baselines; final: refit & save.",
    )
    parser.add_argument("--approved-by", type=str, default=None)
    args = parser.parse_args()

    candidates = resolve_verifier_candidates(args.candidate_set)
    if args.dry_run:
        plan = build_verifier_dry_run_plan(candidate_set=args.candidate_set)
        plan["mode"] = args.mode
        print(json.dumps(plan, indent=2))
        return
    if not args.approved_by:
        raise SystemExit("Refusing to train without explicit --approved-by <reviewer>.")

    root = _runtime_root()
    readiness = load_readiness(root / "execution_readiness.json")
    if readiness is None or not readiness.is_ready_for(image_id=APPROVED_IMAGE_ID):
        raise SystemExit("Sandbox readiness check failed.")

    stage = root / "phase10" / "verifier"
    src_dir = stage / "workspace"
    in_dir = stage / "input"
    out_dir = stage / "output"
    for d in (src_dir, in_dir, out_dir):
        d.mkdir(parents=True, exist_ok=True)

    scifact_src = root / "phase9_1" / "final" / "scifact_verifier_records.jsonl"
    scifact_bytes = scifact_src.read_bytes()
    dataset_sha = hashlib.sha256(scifact_bytes).hexdigest()
    cfg = ModelTrainingConfig(
        component="SCIENTIFIC_VERIFIER",
        dataset_version="scifact-v1.0-official-train-only",
        dataset_sha256=dataset_sha,
        model_family=args.candidate_set,
        hyperparameters={
            "mode": args.mode,
            "candidates": [str(c["name"]) for c in candidates],
        },
        evaluation_protocol="official_train_only_claim_grouped_5fold",
    )
    approval = create_training_approval(cfg, approved_by=args.approved_by)
    verify_training_approval(approval, cfg)
    (out_dir / f"approval_verifier_{args.mode}.json").write_text(
        approval.model_dump_json(indent=2), encoding="utf-8"
    )
    (in_dir / "scifact.jsonl").write_bytes(scifact_bytes)
    (src_dir / "train_verifier.py").write_text(_SANDBOX_VERIFY_TRAIN_CODE, encoding="utf-8")
    h = hashlib.sha256(_SANDBOX_VERIFY_TRAIN_CODE.encode("utf-8")).hexdigest()

    req = ExecutionRequest(
        execution_id="p10-verifier-cv",
        workflow_id="phase10-verifier",
        plan_sha256=h,
        project_id="phase10-verifier",
        project_sha256=h,
        file_manifest_sha256=h,
        dependency_manifest_sha256=h,
        image_digest=APPROVED_IMAGE_ID,
        entrypoint="train_verifier.py",
        arguments=(),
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
