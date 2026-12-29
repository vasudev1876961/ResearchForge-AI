"""Sandbox job: Binary scientific entailment (SUPPORTED vs CONTRADICTED, gold only).

Executes strictly inside hardened WSL2 Docker sandbox (scikit-learn==1.6.1).
Uses full-abstract input for BOTH classes — zero empty evidence, zero weak negatives.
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
        "tfidf_linsvm_c1": Pipeline(
            [("vec", vec), ("clf", LinearSVC(C=1.0, class_weight="balanced", random_state=42))]
        ),
        "tfidf_sgd_log": Pipeline(
            [
                ("vec", vec),
                (
                    "clf",
                    SGDClassifier(
                        loss="log_loss", alpha=1e-4, max_iter=200, tol=1e-4, random_state=42
                    ),
                ),
            ]
        ),
    }
    if name not in mapping:
        raise ValueError(f"Unknown candidate: {name}")
    return mapping[name]


def _text_for_mode(row: dict[str, Any], mode: str) -> str:
    claim = str(row["claim_text"])
    ev = f"{row.get('title', '')} {row.get('abstract_text', '')}".strip()
    if mode == "claim_only":
        return claim
    if mode == "evidence_only":
        return ev
    return f"Claim: {claim} Evidence: {ev}"


def main() -> None:
    cfg = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    rows = [
        json.loads(ln)
        for ln in pathlib.Path("/input/binary_train.jsonl").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    out = pathlib.Path("/output")
    out.mkdir(parents=True, exist_ok=True)
    text_mode = str(cfg.get("text_mode", "joint"))
    mode = str(cfg["mode"])
    candidates = list(cfg["candidate_names"])
    texts = [_text_for_mode(r, text_mode) for r in rows]
    labels = np.array([str(r["label"]) for r in rows])
    groups = np.array([str(r["cv_group"]) for r in rows])
    t0 = time.monotonic()

    print(
        f"[BINARY-VERIFIER] mode={mode} text_mode={text_mode} n={len(rows)} "
        f"groups={len(set(groups))} candidates={len(candidates)}",
        flush=True,
    )

    if mode == "final":
        sel = str(cfg["selected_candidate"])
        model = _make_model(sel)
        ft0 = time.perf_counter()
        model.fit(texts, labels)
        fit_dur = time.perf_counter() - ft0
        mp = out / f"binary_verifier_{sel}.joblib"
        joblib.dump(model, mp)
        sha = hashlib.sha256(mp.read_bytes()).hexdigest()
        reloaded = joblib.load(mp)
        assert list(model.predict(texts[:5])) == list(reloaded.predict(texts[:5]))
        manifest = {
            "component": "BINARY_SCIENTIFIC_VERIFIER",
            "candidate": sel,
            "text_mode": text_mode,
            "n_records": len(rows),
            "fit_seconds": round(fit_dur, 4),
            "artifact_file": mp.name,
            "artifact_bytes": mp.stat().st_size,
            "artifact_sha256": sha,
            "reload_verified": True,
        }
        (out / f"binary_verifier_{sel}_manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        print(f"[FINAL DONE] {mp.name} ({mp.stat().st_size} B) sha={sha[:12]}")
        return

    gkf = GroupKFold(n_splits=5)
    oof_lines: list[str] = []
    fold_records: list[dict[str, Any]] = []
    summary: list[dict[str, Any]] = []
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
            acc = float(accuracy_score(labels[te], preds))
            mf1 = float(f1_score(labels[te], preds, average="macro", zero_division=0))
            accs.append(acc)
            f1s.append(mf1)
            print(
                f"  [{ci}/{len(candidates)}] {cname} | fold {fi}/5 "
                f"| acc={acc:.4f} macro_f1={mf1:.4f} | {dur:.3f}s",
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

    stem = f"binary_verifier_{text_mode}"
    (out / f"{stem}_oof_predictions.jsonl").write_text(
        "\n".join(oof_lines) + "\n", encoding="utf-8"
    )
    (out / f"{stem}_fold_metrics.json").write_text(
        json.dumps(
            {
                "task": "binary_supported_vs_contradicted",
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
    print(f"[DONE] {stem} | best={max(summary, key=lambda r: r['mean_macro_f1'])}", flush=True)


if __name__ == "__main__":
    main()
