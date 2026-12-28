"""Reviewed deterministic scikit-learn experiment template (WP5.20, Gate D).

Executes inside the hardened WSL2 Docker container only. No eval/exec/dynamic imports.
Uses identical stratified train/test splits per `(dataset, seed)` and training-only
`Pipeline` scaling to prevent leakage. Exports `split_manifest.json` and class
probabilities in `predictions.csv` so host-side pure-Python verification can
independently recompute accuracy, balanced accuracy, macro precision/recall/F1,
weighted F1, confusion matrix, ROC-AUC (with tied scores), and log loss.
"""

from __future__ import annotations

import hashlib

EXPERIMENT_TEMPLATE_VERSION = "1.1.0"

TRUSTED_EXPERIMENT_TEMPLATE = '''"""ResearchForge AI trusted experiment runner (v1.1.0)."""
from __future__ import annotations
import csv
import hashlib
import json
import pathlib
import platform
import sys
import time
import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.datasets import load_breast_cancer, load_digits, load_iris, load_wine
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    log_loss,
    matthews_corrcoef,
    precision_recall_fscore_support,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

DATASETS = {
    "breast_cancer": load_breast_cancer,
    "wine": load_wine,
    "digits": load_digits,
    "iris": load_iris,
}


def _sha256_ints(vals: np.ndarray) -> str:
    payload = ",".join(str(int(v)) for v in sorted(vals.tolist()))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_model(model_id: str, params: dict, seed: int) -> Pipeline:
    if model_id == "logistic_regression":
        clf = LogisticRegression(random_state=seed, **params)
        return Pipeline([("scaler", StandardScaler()), ("clf", clf)])
    if model_id == "random_forest":
        clf = RandomForestClassifier(random_state=seed, n_jobs=1, **params)
        return Pipeline([("clf", clf)])
    if model_id == "svm":
        clf = SVC(random_state=seed, **params)
        return Pipeline([("scaler", StandardScaler()), ("clf", clf)])
    if model_id == "decision_tree":
        clf = DecisionTreeClassifier(random_state=seed, **params)
        return Pipeline([("clf", clf)])
    if model_id == "dummy":
        clf = DummyClassifier(random_state=seed, **params)
        return Pipeline([("clf", clf)])
    raise ValueError(f"Unsupported model_id: {model_id}")


def main() -> None:
    cfg = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = pathlib.Path("/output")
    out.mkdir(parents=True, exist_ok=True)
    seed = int(cfg["seed"])
    test_size = float(cfg.get("test_size", 0.2))
    stratify_flag = bool(cfg.get("stratify", True))
    data = DATASETS[cfg["dataset_id"]]()

    all_idx = np.arange(len(data.target))
    tr_idx, te_idx = train_test_split(
        all_idx,
        test_size=test_size,
        random_state=seed,
        stratify=data.target if stratify_flag else None,
    )
    x_tr, y_tr = data.data[tr_idx], data.target[tr_idx]
    x_te, y_te = data.data[te_idx], data.target[te_idx]

    overlap_count = int(len(set(tr_idx.tolist()) & set(te_idx.tolist())))
    tr_hash = _sha256_ints(tr_idx)
    te_hash = _sha256_ints(te_idx)
    split_raw = f"{cfg['dataset_id']}|{seed}|{tr_hash}|{te_hash}".encode("utf-8")
    split_hash = hashlib.sha256(split_raw).hexdigest()
    unique_cls, cls_counts = np.unique(data.target, return_counts=True)
    class_distribution = {
        str(int(c)): int(cnt) for c, cnt in zip(unique_cls, cls_counts, strict=True)
    }
    is_float = np.issubdtype(data.data.dtype, np.floating)
    missing_values = int(np.isnan(data.data).sum()) if is_float else 0

    split_manifest = {
        "dataset_id": cfg["dataset_id"],
        "dataset_n_samples": int(data.data.shape[0]),
        "dataset_n_features": int(data.data.shape[1]),
        "dataset_n_classes": int(len(unique_cls)),
        "class_distribution": class_distribution,
        "missing_values": missing_values,
        "seed": seed,
        "test_size": test_size,
        "stratify": stratify_flag,
        "n_train": int(len(tr_idx)),
        "n_test": int(len(te_idx)),
        "overlap_count": overlap_count,
        "train_indices_sha256": tr_hash,
        "test_indices_sha256": te_hash,
        "split_sha256": split_hash,
    }

    pipe = build_model(cfg["model_id"], dict(cfg.get("hyperparameters", {})), seed)
    t0 = time.perf_counter()
    pipe.fit(x_tr, y_tr)
    train_s = time.perf_counter() - t0
    t1 = time.perf_counter()
    y_pred = pipe.predict(x_te)
    y_prob = pipe.predict_proba(x_te) if hasattr(pipe, "predict_proba") else None
    infer_s = time.perf_counter() - t1

    labels = [int(c) for c in unique_cls]
    n_classes = len(labels)
    auc = None
    auc_strategy = None
    ll = None
    if y_prob is not None:
        ll = float(round(log_loss(y_te, y_prob, labels=labels), 6))
        if n_classes == 2:
            auc = float(round(roc_auc_score(y_te, y_prob[:, 1]), 6))
            auc_strategy = "binary_pos_class"
        else:
            auc_val = roc_auc_score(
                y_te, y_prob, multi_class="ovr", average="macro", labels=labels
            )
            auc = float(round(auc_val, 6))
            auc_strategy = "ovr_macro"

    p_cls, r_cls, f_cls, s_cls = precision_recall_fscore_support(
        y_te, y_pred, labels=labels, zero_division=0
    )
    class_metrics = {
        str(lbl): {
            "precision": float(round(p_cls[i], 6)),
            "recall": float(round(r_cls[i], 6)),
            "f1": float(round(f_cls[i], 6)),
            "support": int(s_cls[i]),
        }
        for i, lbl in enumerate(labels)
    }

    metrics = {
        "accuracy": float(round(accuracy_score(y_te, y_pred), 6)),
        "balanced_accuracy": float(round(balanced_accuracy_score(y_te, y_pred), 6)),
        "macro_f1": float(round(f1_score(y_te, y_pred, average="macro"), 6)),
        "weighted_f1": float(round(f1_score(y_te, y_pred, average="weighted"), 6)),
        "precision_macro": float(
            round(precision_score(y_te, y_pred, average="macro", zero_division=0), 6)
        ),
        "recall_macro": float(
            round(recall_score(y_te, y_pred, average="macro", zero_division=0), 6)
        ),
        "mcc": float(round(matthews_corrcoef(y_te, y_pred), 6)),
        "roc_auc": auc,
        "roc_auc_strategy": auc_strategy,
        "log_loss": ll,
        "class_metrics": class_metrics,
        "n_train": int(len(y_tr)),
        "n_test": int(len(y_te)),
        "train_seconds": float(round(train_s, 6)),
        "inference_seconds": float(round(infer_s, 6)),
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (out / "split_manifest.json").write_text(json.dumps(split_manifest, indent=2), encoding="utf-8")
    (out / "confusion_matrix.json").write_text(
        json.dumps(confusion_matrix(y_te, y_pred, labels=labels).tolist(), indent=2),
        encoding="utf-8",
    )
    (out / "config.json").write_text(json.dumps(cfg, indent=2, sort_keys=True), encoding="utf-8")
    (out / "environment.json").write_text(
        json.dumps({
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "pandas": pd.__version__,
            "scikit_learn": sklearn.__version__,
            "joblib": joblib.__version__,
            "template_version": "1.1.0",
        }, indent=2),
        encoding="utf-8",
    )
    with (out / "predictions.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        header = ["sample_index", "y_true", "y_pred"]
        if y_prob is not None:
            header.extend([f"prob_class_{c}" for c in labels])
        w.writerow(header)
        for i, (yt, yp) in enumerate(zip(y_te, y_pred, strict=True)):
            row = [int(te_idx[i]), int(yt), int(yp)]
            if y_prob is not None:
                row.extend([f"{float(p):.10f}" for p in y_prob[i]])
            w.writerow(row)
    print(json.dumps({"metrics": metrics, "split_sha256": split_hash}, sort_keys=True))


if __name__ == "__main__":
    main()
'''


def template_sha256() -> str:
    return hashlib.sha256(TRUSTED_EXPERIMENT_TEMPLATE.encode("utf-8")).hexdigest()
