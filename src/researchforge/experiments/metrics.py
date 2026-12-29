"""Pure-Python independent metric recomputation & prediction checks (WP5.25-WP5.28, Gate D3).

Supports accuracy, balanced accuracy, macro precision/recall/F1, weighted F1,
confusion matrix, binary ROC-AUC with tied-score average ranks, multiclass
one-vs-rest macro ROC-AUC, and log loss with strict probability validation.
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

from researchforge.experiments.contracts import MetricVerificationResult


def validate_probabilities(
    y_prob: list[list[float]],
    *,
    n_samples: int,
    n_classes: int,
    norm_tolerance: float = 1e-3,
) -> None:
    """Validate probability matrix shape, finiteness, bounds, and row normalization."""
    if len(y_prob) != n_samples:
        raise ValueError(f"Probability row count {len(y_prob)} != n_samples {n_samples}.")
    for i, row in enumerate(y_prob):
        if len(row) != n_classes:
            raise ValueError(f"Probability row {i} length {len(row)} != n_classes {n_classes}.")
        total = 0.0
        for p in row:
            if not math.isfinite(p) or p < -1e-9 or p > 1.0 + 1e-9:
                raise ValueError(f"Invalid probability value {p!r} at row {i}.")
            total += p
        if abs(total - 1.0) > norm_tolerance:
            raise ValueError(f"Probability row {i} sums to {total:.6f} (expected ~1.0).")


def load_predictions_csv(path: Path) -> tuple[list[int], list[int], list[list[float]] | None]:
    """Read `(y_true, y_pred, y_prob)` from exported predictions.csv."""
    y_true: list[int] = []
    y_pred: list[int] = []
    y_prob: list[list[float]] = []
    prob_cols: list[str] = []
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = list(reader.fieldnames or [])
        prob_cols = sorted(
            [c for c in fieldnames if c.startswith("prob_class_")],
            key=lambda name: int(name.removeprefix("prob_class_")),
        )
        for row in reader:
            y_true.append(int(row["y_true"]))
            y_pred.append(int(row["y_pred"]))
            if prob_cols:
                y_prob.append([float(row[c]) for c in prob_cols])
    if not y_true or len(y_true) != len(y_pred):
        raise ValueError("Invalid or empty predictions CSV.")
    probs: list[list[float]] | None = y_prob if prob_cols else None
    if probs is not None:
        validate_probabilities(probs, n_samples=len(y_true), n_classes=len(prob_cols))
    return y_true, y_pred, probs


def compute_binary_roc_auc(y_true_binary: list[int], y_scores: list[float]) -> float | None:
    """Exact binary ROC-AUC using average-rank Mann-Whitney U with tie handling.

    Returns `None` if `y_true_binary` lacks either positive or negative examples.
    """
    if len(y_true_binary) != len(y_scores) or not y_true_binary:
        raise ValueError("y_true_binary and y_scores must be non-empty and equal length.")
    n_pos = sum(1 for y in y_true_binary if y == 1)
    n_neg = len(y_true_binary) - n_pos
    if n_pos == 0 or n_neg == 0:
        return None
    for s in y_scores:
        if not math.isfinite(s):
            raise ValueError(f"Non-finite score in ROC-AUC: {s!r}")

    indexed = sorted(zip(y_scores, y_true_binary, strict=True), key=lambda pair: pair[0])
    pos_rank_sum = 0.0
    i = 0
    n = len(indexed)
    while i < n:
        j = i
        while j < n and indexed[j][0] == indexed[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0  # 1-based average rank for tied group [i, j)
        for k in range(i, j):
            if indexed[k][1] == 1:
                pos_rank_sum += avg_rank
        i = j
    return (pos_rank_sum - (n_pos * (n_pos + 1) / 2.0)) / (n_pos * n_neg)


def compute_multiclass_roc_auc_ovr_macro(
    y_true: list[int],
    y_prob: list[list[float]],
    labels: list[int],
) -> float | None:
    """Macro-averaged one-vs-rest ROC-AUC across `labels`."""
    validate_probabilities(y_prob, n_samples=len(y_true), n_classes=len(labels))
    aucs: list[float] = []
    for idx, cls in enumerate(labels):
        binary_y = [1 if y == cls else 0 for y in y_true]
        scores = [row[idx] for row in y_prob]
        auc = compute_binary_roc_auc(binary_y, scores)
        if auc is None:
            return None
        aucs.append(auc)
    return sum(aucs) / len(aucs) if aucs else None


def compute_log_loss(
    y_true: list[int],
    y_prob: list[list[float]],
    labels: list[int],
    *,
    eps: float = sys.float_info.epsilon,
) -> float:
    """Multiclass/binary cross-entropy log loss matching scikit-learn >= 1.5 clipping.

    Uses `sys.float_info.epsilon` (`np.finfo(float).eps` = `2.220446049250313e-16`),
    avoiding false verification failures on hard 0.0/1.0 probabilities produced by
    DecisionTreeClassifier and DummyClassifier.
    """
    validate_probabilities(y_prob, n_samples=len(y_true), n_classes=len(labels))
    label_to_idx = {lbl: i for i, lbl in enumerate(labels)}
    total = 0.0
    for yt, row in zip(y_true, y_prob, strict=True):
        idx = label_to_idx[yt]
        p = min(max(row[idx], eps), 1.0 - eps)
        total += -math.log(p)
    return total / len(y_true)


def compute_confusion_matrix(
    y_true: list[int],
    y_pred: list[int],
    labels: list[int],
) -> list[list[int]]:
    idx = {lbl: i for i, lbl in enumerate(labels)}
    k = len(labels)
    mat = [[0 for _ in range(k)] for _ in range(k)]
    for yt, yp in zip(y_true, y_pred, strict=True):
        mat[idx[yt]][idx[yp]] += 1
    return mat


def compute_classification_metrics(
    y_true: list[int],
    y_pred: list[int],
    y_prob: list[list[float]] | None = None,
) -> dict[str, float]:
    """Deterministically recompute classification metrics without sklearn on host."""
    if not y_true or len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must be non-empty and equal length.")
    n = len(y_true)
    labels = sorted(set(y_true) | set(y_pred))
    correct = sum(1 for yt, yp in zip(y_true, y_pred, strict=True) if yt == yp)
    accuracy = correct / n

    per_class_prec: list[float] = []
    per_class_rec: list[float] = []
    per_class_f1: list[float] = []
    weighted_f1_sum = 0.0
    for cls in labels:
        tp = sum(1 for yt, yp in zip(y_true, y_pred, strict=True) if yt == cls and yp == cls)
        fp = sum(1 for yt, yp in zip(y_true, y_pred, strict=True) if yt != cls and yp == cls)
        fn = sum(1 for yt, yp in zip(y_true, y_pred, strict=True) if yt == cls and yp != cls)
        support = tp + fn
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / support if support > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        per_class_prec.append(prec)
        per_class_f1.append(f1)
        if support > 0:
            per_class_rec.append(rec)
        weighted_f1_sum += f1 * support

    out: dict[str, float] = {
        "accuracy": round(accuracy, 6),
        "balanced_accuracy": round(
            sum(per_class_rec) / len(per_class_rec) if per_class_rec else 0.0, 6
        ),
        "precision_macro": round(sum(per_class_prec) / len(per_class_prec), 6),
        "recall_macro": round(sum(per_class_rec) / len(per_class_rec) if per_class_rec else 0.0, 6),
        "macro_f1": round(sum(per_class_f1) / len(per_class_f1), 6),
        "weighted_f1": round(weighted_f1_sum / n, 6),
    }

    if y_prob is not None and len(labels) >= 2:
        n_prob_cols = len(y_prob[0]) if y_prob else 0
        if n_prob_cols == len(labels):
            out["log_loss"] = round(compute_log_loss(y_true, y_prob, labels), 6)
            if len(labels) == 2:
                auc = compute_binary_roc_auc(
                    [1 if y == labels[1] else 0 for y in y_true],
                    [row[1] for row in y_prob],
                )
            else:
                auc = compute_multiclass_roc_auc_ovr_macro(y_true, y_prob, labels)
            if auc is not None:
                out["roc_auc"] = round(auc, 6)
    return out


def verify_reported_metrics(
    *,
    run_id: str,
    reported: dict[str, object],
    y_true: list[int],
    y_pred: list[int],
    y_prob: list[list[float]] | None = None,
    tolerance: float = 1e-4,
) -> MetricVerificationResult:
    """Compare independently recomputed metrics against container-reported metrics."""
    recomputed = compute_classification_metrics(y_true, y_pred, y_prob=y_prob)
    discrepancies: dict[str, float] = {}
    checked: list[str] = []
    for name, expected in recomputed.items():
        raw_rep = reported.get(name)
        if not isinstance(raw_rep, (int, float)):
            continue
        checked.append(name)
        diff = abs(float(raw_rep) - expected)
        if math.isnan(diff) or diff > tolerance:
            discrepancies[name] = round(diff, 8)
    return MetricVerificationResult(
        run_id=run_id,
        verified=len(discrepancies) == 0 and len(checked) > 0,
        tolerance=tolerance,
        discrepancies=discrepancies,
        checked_metrics=tuple(checked),
    )
