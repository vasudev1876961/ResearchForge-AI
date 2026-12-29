"""Sandbox job: Scientific Verifier CV, shortcut diagnostics, eval & final refit.

Executes strictly inside hardened WSL2 Docker sandbox (scikit-learn==1.6.1).
Persists:
  - verifier_<mode>_fold_metrics.json
  - verifier_<mode>_oof_predictions.jsonl
  - verifier_final_<selected>.joblib (only when mode == "final")
  - verifier_final_<selected>_manifest.json
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import time
import warnings
from typing import Any

import joblib
import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, SGDClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC


def _sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _make_model(name: str) -> Any:
    vec = TfidfVectorizer(ngram_range=(1, 2), max_features=20000)
    mapping: dict[str, Any] = {
        "dummy_majority": DummyClassifier(strategy="most_frequent"),
        "tfidf_logreg_c0.1": Pipeline(
            [
                ("vec", vec),
                (
                    "clf",
                    LogisticRegression(
                        C=0.1, max_iter=1000, class_weight="balanced", random_state=42
                    ),
                ),
            ]
        ),
        "tfidf_logreg_c1": Pipeline(
            [
                ("vec", vec),
                (
                    "clf",
                    LogisticRegression(
                        C=1.0, max_iter=1000, class_weight="balanced", random_state=42
                    ),
                ),
            ]
        ),
        "tfidf_logreg_c10": Pipeline(
            [
                ("vec", vec),
                ("clf", LogisticRegression(C=10.0, max_iter=1000, random_state=42)),
            ]
        ),
        "tfidf_linsvm_c1": Pipeline(
            [("vec", vec), ("clf", LinearSVC(C=1.0, class_weight="balanced", random_state=42))]
        ),
        "tfidf_sgd_log": Pipeline(
            [
                ("vec", vec),
                (
                    "clf",
                    SGDClassifier(
                        loss="log_loss",
                        alpha=1e-4,
                        max_iter=200,
                        tol=1e-4,
                        random_state=42,
                    ),
                ),
            ]
        ),
    }
    if name not in mapping:
        raise ValueError(f"Unknown verifier candidate: {name}")
    return mapping[name]


def _text_for_mode(row: dict[str, Any], text_mode: str) -> str:
    txt = str(row["text"])
    if text_mode == "claim_only":
        return txt.split("Evidence:")[0].replace("Claim:", "").strip()
    if text_mode == "evidence_only":
        parts = txt.split("Evidence:", 1)
        return parts[1].strip() if len(parts) > 1 else ""
    return txt


def main() -> None:
    cfg = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    rows = [
        json.loads(ln)
        for ln in pathlib.Path("/input/scifact_train.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if ln.strip()
    ]
    out = pathlib.Path("/output")
    out.mkdir(parents=True, exist_ok=True)
    mode = str(cfg["mode"])
    text_mode = str(cfg.get("text_mode", "joint"))
    candidates: list[str] = [c for c in cfg["candidate_names"] if c != "v0_deterministic_lexical"]
    t0 = time.monotonic()

    texts = [_text_for_mode(r, text_mode) for r in rows]
    labels = np.array([str(r["label"]) for r in rows])
    groups = np.array([str(r["cv_group"]) for r in rows])
    print(
        f"[VERIFIER] mode={mode} text_mode={text_mode} n={len(rows)} "
        f"groups={len(set(groups))} candidates={len(candidates)}",
        flush=True,
    )

    if mode == "final":
        sel = str(cfg["selected_candidate"])
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            model = _make_model(sel)
            ft0 = time.perf_counter()
            model.fit(texts, labels)
            fit_dur = time.perf_counter() - ft0
        model_path = out / f"verifier_final_{sel}.joblib"
        joblib.dump(model, model_path)
        sha = _sha256_file(model_path)
        reloaded = joblib.load(model_path)
        assert list(model.predict(texts[:5])) == list(reloaded.predict(texts[:5]))
        manifest = {
            "component": "SCIENTIFIC_VERIFIER",
            "candidate": sel,
            "text_mode": text_mode,
            "n_records": len(rows),
            "fit_seconds": round(fit_dur, 4),
            "wall_seconds": round(time.monotonic() - t0, 4),
            "artifact_file": model_path.name,
            "artifact_bytes": model_path.stat().st_size,
            "artifact_sha256": sha,
            "serialization_format": "joblib_local_verified",
            "approval_sha256": cfg.get("approval_sha256"),
            "warnings": [str(w.message) for w in caught],
            "reload_verified": True,
        }
        (out / f"verifier_final_{sel}_manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        print(f"[FINAL DONE] {model_path.name} ({manifest['artifact_bytes']} B) sha={sha[:12]}")
        return

    gkf = GroupKFold(n_splits=5)
    oof_lines: list[str] = []
    fold_records: list[dict[str, Any]] = []
    summary: list[dict[str, Any]] = []
    total_fits = len(candidates) * 5
    done = 0

    for ci, cname in enumerate(candidates, start=1):
        accs, f1s = [], []
        for fi, (tr, te) in enumerate(gkf.split(texts, labels, groups), start=1):
            x_tr = [texts[i] for i in tr]
            x_te = [texts[i] for i in te]
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                model = _make_model(cname)
                ft0 = time.perf_counter()
                model.fit(x_tr, labels[tr])
                preds = model.predict(x_te)
                dur = time.perf_counter() - ft0
            probs = model.predict_proba(x_te).tolist() if hasattr(model, "predict_proba") else None
            classes = [str(c) for c in model.classes_] if hasattr(model, "classes_") else None
            acc = float(accuracy_score(labels[te], preds))
            mf1 = float(f1_score(labels[te], preds, average="macro", zero_division=0))
            accs.append(acc)
            f1s.append(mf1)
            done += 1
            elapsed = time.monotonic() - t0
            eta = (elapsed / done) * (total_fits - done) if done else 0.0
            n_iter = None
            if hasattr(model, "named_steps") and "clf" in model.named_steps:
                clf = model.named_steps["clf"]
                if hasattr(clf, "n_iter_"):
                    ni = clf.n_iter_
                    n_iter = int(ni) if isinstance(ni, (int, np.integer)) else ni.tolist()
            print(
                f"  [{ci}/{len(candidates)}] {cname} | fold {fi}/5 "
                f"| acc={acc:.4f} macro_f1={mf1:.4f} | {dur:.3f}s | ETA={eta:.1f}s",
                flush=True,
            )
            fold_records.append(
                {
                    "candidate": cname,
                    "fold": fi,
                    "n_eval": len(te),
                    "accuracy": round(acc, 6),
                    "macro_f1": round(mf1, 6),
                    "fit_seconds": round(dur, 4),
                    "n_iter": n_iter,
                    "warnings": [str(w.message) for w in caught],
                }
            )
            for idx_pos, idx in enumerate(te):
                r = rows[int(idx)]
                oof_lines.append(
                    json.dumps(
                        {
                            "source_id": r["source_id"],
                            "cv_group": r["cv_group"],
                            "candidate": cname,
                            "text_mode": text_mode,
                            "fold": fi,
                            "y_true": str(labels[idx]),
                            "y_pred": str(preds[idx_pos]),
                            "classes": classes,
                            "proba": (
                                [round(float(p), 6) for p in probs[idx_pos]]
                                if probs is not None
                                else None
                            ),
                            "approval_sha256": cfg.get("approval_sha256"),
                        }
                    )
                )
        summary.append(
            {
                "candidate": cname,
                "text_mode": text_mode,
                "mean_accuracy": round(float(np.mean(accs)), 6),
                "mean_macro_f1": round(float(np.mean(f1s)), 6),
            }
        )

    stem = f"verifier_{mode}_{text_mode}"
    (out / f"{stem}_oof_predictions.jsonl").write_text(
        "\n".join(oof_lines) + "\n", encoding="utf-8"
    )
    (out / f"{stem}_fold_metrics.json").write_text(
        json.dumps(
            {
                "mode": mode,
                "text_mode": text_mode,
                "n_records": len(rows),
                "elapsed_seconds": round(time.monotonic() - t0, 3),
                "summary": summary,
                "folds": fold_records,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    best = max(summary, key=lambda r: r["mean_macro_f1"])
    print(f"[DONE] {stem} | best={best} | oof_rows={len(oof_lines)}", flush=True)


if __name__ == "__main__":
    main()
