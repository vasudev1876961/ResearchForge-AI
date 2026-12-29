"""Pure-Python evaluation metrics for Predictor & Verifier (Gates 9 & 13)."""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from typing import Any


def _rank(values: Sequence[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg_rank
        i = j + 1
    return ranks


def spearman_correlation(y_true: Sequence[float], y_pred: Sequence[float]) -> float | None:
    """Pure-Python Spearman rho; returns None when undefined (len<2 or constant)."""
    if len(y_true) < 2 or len(y_true) != len(y_pred):
        return None
    if len(set(y_true)) < 2 or len(set(y_pred)) < 2:
        return None
    rt = _rank(y_true)
    rp = _rank(y_pred)
    mt = statistics.fmean(rt)
    mp = statistics.fmean(rp)
    num = sum((a - mt) * (b - mp) for a, b in zip(rt, rp, strict=True))
    dt = math.sqrt(sum((a - mt) ** 2 for a in rt))
    dp = math.sqrt(sum((b - mp) ** 2 for b in rp))
    if dt == 0.0 or dp == 0.0:
        return None
    return num / (dt * dp)


def compute_regression_metrics(
    y_true: Sequence[float],
    y_pred: Sequence[float],
) -> dict[str, float | None]:
    """Compute MAE, RMSE, R2, MedAE, and Spearman rho from OOF predictions."""
    if not y_true or len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must be non-empty and equal length.")
    abs_err = [abs(a - b) for a, b in zip(y_true, y_pred, strict=True)]
    sq_err = [(a - b) ** 2 for a, b in zip(y_true, y_pred, strict=True)]
    mae = statistics.fmean(abs_err)
    rmse = math.sqrt(statistics.fmean(sq_err))
    medae = statistics.median(abs_err)
    mean_y = statistics.fmean(y_true)
    ss_tot = sum((a - mean_y) ** 2 for a in y_true)
    r2: float | None = 1.0 - (sum(sq_err) / ss_tot) if ss_tot > 0 else None
    return {
        "mae": round(mae, 6),
        "rmse": round(rmse, 6),
        "r2": round(r2, 6) if r2 is not None else None,
        "median_ae": round(medae, 6),
        "spearman_rho": (
            round(rho, 6) if (rho := spearman_correlation(y_true, y_pred)) is not None else None
        ),
    }


def compute_verifier_metrics(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    *,
    labels: Sequence[str] = ("SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"),
) -> dict[str, Any]:
    """Compute full classification, confusion-matrix & safety-rate metrics."""
    if not y_true or len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must be non-empty and equal length.")
    n = len(y_true)
    acc = sum(1 for a, b in zip(y_true, y_pred, strict=True) if a == b) / n
    cm: dict[str, dict[str, int]] = {t: {p: 0 for p in labels} for t in labels}
    for t, p in zip(y_true, y_pred, strict=True):
        if t in cm and p in cm[t]:
            cm[t][p] += 1

    per_class: dict[str, dict[str, float | int]] = {}
    f1s: list[float] = []
    weighted_sum = 0.0
    for lbl in labels:
        tp = cm[lbl][lbl]
        fp = sum(cm[t][lbl] for t in labels if t != lbl)
        fn = sum(cm[lbl][p] for p in labels if p != lbl)
        sup = tp + fn
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / sup if sup else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        per_class[lbl] = {
            "precision": round(prec, 6),
            "recall": round(rec, 6),
            "f1": round(f1, 6),
            "support": sup,
        }
        f1s.append(f1)
        weighted_sum += f1 * sup

    non_sup_n = sum(1 for t in y_true if t != "SUPPORTED")
    false_sup = sum(
        1 for t, p in zip(y_true, y_pred, strict=True) if t != "SUPPORTED" and p == "SUPPORTED"
    )
    non_con_n = sum(1 for t in y_true if t != "CONTRADICTED")
    false_con = sum(
        1
        for t, p in zip(y_true, y_pred, strict=True)
        if t != "CONTRADICTED" and p == "CONTRADICTED"
    )
    return {
        "n_records": n,
        "accuracy": round(acc, 6),
        "macro_f1": round(statistics.fmean(f1s), 6),
        "weighted_f1": round(weighted_sum / n, 6),
        "false_support_rate": round(false_sup / non_sup_n, 6) if non_sup_n else None,
        "false_contradiction_rate": round(false_con / non_con_n, 6) if non_con_n else None,
        "insufficient_evidence_recall": per_class.get("INSUFFICIENT_EVIDENCE", {}).get("recall"),
        "per_class": per_class,
        "confusion_matrix": cm,
    }
