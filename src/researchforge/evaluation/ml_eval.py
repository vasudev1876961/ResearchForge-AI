"""Calibration, selective prediction, disagreement & compatibility checks (WP7.21-WP7.26)."""

from __future__ import annotations

from typing import Any

from researchforge.evaluation.contracts import (
    CalibrationResult,
    ComparisonCompatibilityResult,
    ReliabilityBin,
    SelectivePredictionResult,
    SelectiveRiskPoint,
)


def compute_brier_score(
    y_true: list[int],
    y_prob: list[list[float]],
    labels: list[int],
) -> float:
    """Multiclass/binary Brier score (mean squared probability error)."""
    if not y_true or len(y_true) != len(y_prob):
        raise ValueError("y_true and y_prob must be non-empty and equal length.")
    total = 0.0
    for yt, row in zip(y_true, y_prob, strict=True):
        for idx, lbl in enumerate(labels):
            target = 1.0 if yt == lbl else 0.0
            diff = row[idx] - target
            total += diff * diff
    return total / len(y_true)


def compute_calibration_metrics(
    y_true: list[int],
    y_prob: list[list[float]],
    labels: list[int],
    *,
    n_bins: int = 10,
) -> CalibrationResult:
    """Compute Brier score, ECE, MCE, and reliability diagram bin statistics."""
    n = len(y_true)
    if n == 0 or n != len(y_prob):
        return CalibrationResult(n_samples=0, n_bins=n_bins)

    brier = compute_brier_score(y_true, y_prob, labels)
    confs: list[float] = []
    corrects: list[int] = []
    for yt, row in zip(y_true, y_prob, strict=True):
        best_idx = max(range(len(row)), key=lambda i: row[i])
        confs.append(row[best_idx])
        corrects.append(1 if labels[best_idx] == yt else 0)

    bins: list[ReliabilityBin] = []
    ece = 0.0
    mce = 0.0
    for b in range(n_bins):
        lo = b / n_bins
        hi = (b + 1) / n_bins
        idxs = [
            i
            for i, c in enumerate(confs)
            if (c >= lo and (c < hi or (b == n_bins - 1 and c <= hi)))
        ]
        if not idxs:
            bins.append(ReliabilityBin(bin_index=b, lower=lo, upper=hi, count=0))
            continue
        mean_c = sum(confs[i] for i in idxs) / len(idxs)
        acc = sum(corrects[i] for i in idxs) / len(idxs)
        gap = abs(acc - mean_c)
        ece += (len(idxs) / n) * gap
        mce = max(mce, gap)
        bins.append(
            ReliabilityBin(
                bin_index=b,
                lower=lo,
                upper=hi,
                count=len(idxs),
                mean_confidence=round(mean_c, 6),
                accuracy=round(acc, 6),
                gap=round(gap, 6),
            )
        )
    return CalibrationResult(
        n_samples=n,
        n_bins=n_bins,
        brier_score=round(brier, 6),
        ece=round(ece, 6),
        mce=round(mce, 6),
        bins=tuple(bins),
    )


def compute_selective_prediction(
    y_true: list[int],
    y_pred: list[int],
    y_prob: list[list[float]],
) -> SelectivePredictionResult:
    """Compute coverage, selective risk curve, and AURC ordered by max confidence."""
    n = len(y_true)
    if n == 0 or not (n == len(y_pred) == len(y_prob)):
        return SelectivePredictionResult(n_samples=0)

    items = sorted(
        (
            (max(row), 1 if yt != yp else 0)
            for yt, yp, row in zip(y_true, y_pred, y_prob, strict=True)
        ),
        key=lambda pair: pair[0],
        reverse=True,
    )
    curve: list[SelectiveRiskPoint] = []
    cum_err = 0
    risks: list[float] = []
    for k, (conf, err) in enumerate(items, start=1):
        cum_err += err
        risk = cum_err / k
        risks.append(risk)
        curve.append(
            SelectiveRiskPoint(
                threshold=round(conf, 6),
                coverage=round(k / n, 6),
                selective_risk=round(risk, 6),
            )
        )
    return SelectivePredictionResult(
        n_samples=n,
        aurc=round(sum(risks) / n, 6),
        curve=tuple(curve),
    )


def analyze_prediction_disagreement(
    y_true: list[int],
    pred_a: list[int],
    pred_b: list[int],
) -> dict[str, Any]:
    """Compare aligned predictions between two models."""
    if not (len(y_true) == len(pred_a) == len(pred_b)) or not y_true:
        raise ValueError("Aligned non-empty prediction arrays required.")
    both_ok = both_err = only_a = only_b = disagree = 0
    for yt, pa, pb in zip(y_true, pred_a, pred_b, strict=True):
        if pa != pb:
            disagree += 1
        a_ok = pa == yt
        b_ok = pb == yt
        if a_ok and b_ok:
            both_ok += 1
        elif not a_ok and not b_ok:
            both_err += 1
        elif a_ok:
            only_a += 1
        else:
            only_b += 1
    n = len(y_true)
    return {
        "n_samples": n,
        "both_correct": both_ok,
        "both_wrong": both_err,
        "only_a_correct": only_a,
        "only_b_correct": only_b,
        "disagreement_count": disagree,
        "disagreement_rate": round(disagree / n, 6),
    }


def check_comparison_compatibility(
    run_a: dict[str, Any],
    run_b: dict[str, Any],
    *,
    required_keys: tuple[str, ...] = ("dataset_id", "split_sha256", "metric_name"),
) -> ComparisonCompatibilityResult:
    """Verify two experiment evaluations share compatible dataset, split, and metric."""
    mismatches: list[str] = []
    for key in required_keys:
        va = run_a.get(key)
        vb = run_b.get(key)
        if va is None or vb is None:
            mismatches.append(f"Missing '{key}' in comparison metadata.")
        elif va != vb:
            mismatches.append(f"Incompatible '{key}': {va!r} != {vb!r}.")
    return ComparisonCompatibilityResult(
        compatible=len(mismatches) == 0,
        mismatches=tuple(mismatches),
    )
