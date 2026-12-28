"""Trusted Phase 4.1 scikit-learn breast cancer classification experiment (WP4.1.21)."""

from __future__ import annotations

import csv
import hashlib
import json
import pathlib
import platform
import time

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.datasets import load_breast_cancer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

SEED = 42


def main() -> None:
    out_dir = pathlib.Path("/output")
    out_dir.mkdir(parents=True, exist_ok=True)

    data = load_breast_cancer()
    x_data = data.data
    y_data = data.target

    x_train, x_test, y_train, y_test = train_test_split(
        x_data, y_data, test_size=0.2, random_state=SEED, stratify=y_data
    )

    pipe = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(max_iter=1000, random_state=SEED)),
        ]
    )

    t0 = time.perf_counter()
    pipe.fit(x_train, y_train)
    train_sec = time.perf_counter() - t0

    t1 = time.perf_counter()
    y_pred = pipe.predict(x_test)
    y_prob = pipe.predict_proba(x_test)[:, 1]
    infer_sec = time.perf_counter() - t1

    metrics = {
        "dataset": "sklearn.datasets.load_breast_cancer",
        "n_train": len(y_train),
        "n_test": len(y_test),
        "seed": SEED,
        "accuracy": float(round(accuracy_score(y_test, y_pred), 6)),
        "precision": float(round(precision_score(y_test, y_pred), 6)),
        "recall": float(round(recall_score(y_test, y_pred), 6)),
        "f1": float(round(f1_score(y_test, y_pred), 6)),
        "roc_auc": float(round(roc_auc_score(y_test, y_prob), 6)),
        "confusion_matrix": confusion_matrix(y_test, y_pred).tolist(),
        "train_seconds": float(round(train_sec, 6)),
        "inference_seconds": float(round(infer_sec, 6)),
    }

    config = {
        "model": "Pipeline(StandardScaler, LogisticRegression(max_iter=1000, random_state=42))",
        "dataset": "breast_cancer",
        "test_size": 0.2,
        "stratify": True,
        "seed": SEED,
    }

    env = {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "pandas": pd.__version__,
        "scikit_learn": sklearn.__version__,
        "joblib": joblib.__version__,
    }

    pred_path = out_dir / "predictions.csv"
    with pred_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["index", "y_true", "y_pred", "y_prob_pos"])
        for idx, (yt, yp, pr) in enumerate(zip(y_test, y_pred, y_prob, strict=True)):
            w.writerow([idx, int(yt), int(yp), f"{float(pr):.8f}"])

    (out_dir / "experiment_config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (out_dir / "environment.json").write_text(json.dumps(env, indent=2), encoding="utf-8")

    hashes = {}
    for name in ("experiment_config.json", "metrics.json", "predictions.csv", "environment.json"):
        p = out_dir / name
        hashes[name] = hashlib.sha256(p.read_bytes()).hexdigest()
    (out_dir / "artifact_hashes.json").write_text(
        json.dumps(hashes, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps({"metrics": metrics, "hashes": hashes}, sort_keys=True))


if __name__ == "__main__":
    main()
