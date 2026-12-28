"""Pure-Python deterministic statistical engine (WP7.8-WP7.18).

Zero external dependencies beyond Python stdlib. Handles empty, single-element,
constant, tied, and non-finite inputs honestly without fabricating variance or p-values.
"""

from __future__ import annotations

import math
import random
import statistics

from researchforge.evaluation.contracts import (
    ConfidenceInterval,
    CorrectionMethod,
    DescriptiveStats,
    EffectSize,
    MultipleComparisonResult,
    StatisticalDecision,
    StatisticalTestResult,
)


def _quantile(sorted_vals: list[float], q: float) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def compute_descriptive_stats(values: list[float | None]) -> DescriptiveStats:
    """Compute descriptive statistics excluding None/NaN/Inf transparently."""
    valid = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    n_total = len(values)
    n_valid = len(valid)
    n_missing = n_total - n_valid
    if n_valid == 0:
        return DescriptiveStats(n_total=n_total, n_valid=0, n_missing=n_missing)

    s = sorted(valid)
    mean_v = statistics.mean(s)
    med_v = statistics.median(s)
    q25 = _quantile(s, 0.25)
    q75 = _quantile(s, 0.75)
    if n_valid >= 2:
        std_val = statistics.stdev(s)
        var_val = statistics.variance(s)
        std_v: float | None = std_val
        var_v: float | None = var_val
        se_v: float | None = std_val / math.sqrt(n_valid)
    else:
        std_v = None
        var_v = None
        se_v = None
    return DescriptiveStats(
        n_total=n_total,
        n_valid=n_valid,
        n_missing=n_missing,
        mean=round(mean_v, 6),
        median=round(med_v, 6),
        sample_std=round(std_v, 6) if std_v is not None else None,
        sample_var=round(var_v, 6) if var_v is not None else None,
        min_value=round(s[0], 6),
        max_value=round(s[-1], 6),
        q25=round(q25, 6),
        q75=round(q75, 6),
        iqr=round(q75 - q25, 6),
        std_error=round(se_v, 6) if se_v is not None else None,
    )


def wilson_score_interval(
    successes: int,
    n: int,
    *,
    confidence_level: float = 0.95,
) -> ConfidenceInterval:
    """Wilson score interval for binomial proportion (z=1.959964 for 95%)."""
    if n <= 0 or successes < 0 or successes > n:
        return ConfidenceInterval(
            method="wilson_score",
            confidence_level=confidence_level,
            n_samples=max(0, n),
            limitations="Invalid or empty sample count.",
        )
    z = 1.959964 if abs(confidence_level - 0.95) < 1e-6 else 1.644854
    p = successes / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4 * n)) / n)) / denom
    return ConfidenceInterval(
        method="wilson_score",
        estimate=round(p, 6),
        lower=round(max(0.0, center - half), 6),
        upper=round(min(1.0, center + half), 6),
        confidence_level=confidence_level,
        n_samples=n,
        assumptions="Independent Bernoulli trials.",
    )


def paired_bootstrap_ci(
    a: list[float],
    b: list[float],
    *,
    confidence_level: float = 0.95,
    n_resamples: int = 2000,
    seed: int = 42,
) -> ConfidenceInterval:
    """Seeded paired percentile bootstrap CI for mean(a - b)."""
    if len(a) != len(b) or len(a) < 2:
        return ConfidenceInterval(
            method="paired_bootstrap",
            confidence_level=confidence_level,
            n_samples=len(a),
            limitations="Requires at least 2 paired observations.",
        )
    diffs = [float(x) - float(y) for x, y in zip(a, b, strict=True)]
    obs_mean = statistics.mean(diffs)
    rng = random.Random(seed)
    n = len(diffs)
    means = sorted(statistics.mean(rng.choices(diffs, k=n)) for _ in range(n_resamples))
    alpha = 1.0 - confidence_level
    lo = _quantile(means, alpha / 2.0)
    hi = _quantile(means, 1.0 - alpha / 2.0)
    return ConfidenceInterval(
        method="paired_bootstrap",
        estimate=round(obs_mean, 6),
        lower=round(lo, 6),
        upper=round(hi, 6),
        confidence_level=confidence_level,
        n_samples=n,
        n_resamples=n_resamples,
        seed=seed,
        assumptions="Paired differences sampled with replacement.",
        limitations="Small n (e.g. 3 seeds) yields coarse discrete bootstrap distributions.",
    )


def paired_permutation_test(
    a: list[float],
    b: list[float],
    *,
    n_resamples: int = 2000,
    seed: int = 42,
    alpha: float = 0.05,
) -> StatisticalTestResult:
    """Two-sided paired sign-flip permutation test (exact for n <= 12, MC otherwise)."""
    if len(a) != len(b):
        return StatisticalTestResult(
            test_name="paired_permutation",
            n_observations=len(a),
            alpha=alpha,
            decision=StatisticalDecision.INCOMPATIBLE_DESIGN,
            interpretation_note="Sample lengths differ; cannot pair observations.",
        )
    diffs = [float(x) - float(y) for x, y in zip(a, b, strict=True)]
    n = len(diffs)
    if n < 2:
        return StatisticalTestResult(
            test_name="paired_permutation",
            n_observations=n,
            alpha=alpha,
            decision=StatisticalDecision.INSUFFICIENT_OBSERVATIONS,
            interpretation_note="Requires at least 2 paired observations.",
        )
    obs = abs(statistics.mean(diffs))
    if all(d == 0.0 for d in diffs):
        return StatisticalTestResult(
            test_name="paired_permutation",
            statistic=0.0,
            p_value=1.0,
            alpha=alpha,
            n_observations=n,
            decision=StatisticalDecision.FAIL_TO_REJECT_NULL,
            interpretation_note="All paired differences are zero; no evidence against null.",
        )
    if n <= 12:
        total = 1 << n
        extreme = 0
        for mask in range(total):
            signed_sum = sum(diffs[i] if (mask & (1 << i)) else -diffs[i] for i in range(n))
            if abs(signed_sum / n) >= obs - 1e-12:
                extreme += 1
        p_val = extreme / total
        mode_note = f"Exact sign-flip enumeration ({total} permutations)."
    else:
        rng = random.Random(seed)
        extreme = 0
        for _ in range(n_resamples):
            signed_sum = sum(d if rng.random() < 0.5 else -d for d in diffs)
            if abs(signed_sum / n) >= obs - 1e-12:
                extreme += 1
        p_val = (extreme + 1) / (n_resamples + 1)
        mode_note = f"Monte Carlo sign-flip ({n_resamples} resamples, seed={seed})."

    decision = (
        StatisticalDecision.REJECT_NULL
        if p_val < alpha
        else StatisticalDecision.FAIL_TO_REJECT_NULL
    )
    return StatisticalTestResult(
        test_name="paired_permutation",
        statistic=round(obs, 6),
        p_value=round(p_val, 6),
        alpha=alpha,
        n_observations=n,
        decision=decision,
        paired=True,
        assumptions_note=mode_note,
        interpretation_note=(
            "Failure to reject null does not establish equivalence."
            if decision == StatisticalDecision.FAIL_TO_REJECT_NULL
            else "Observed difference exceeds random sign-flip threshold."
        ),
    )


def mcnemar_test(
    y_true: list[int],
    pred_a: list[int],
    pred_b: list[int],
    *,
    alpha: float = 0.05,
) -> StatisticalTestResult:
    """Exact binomial McNemar test on paired binary correctness outcomes."""
    if not (len(y_true) == len(pred_a) == len(pred_b)):
        return StatisticalTestResult(
            test_name="mcnemar_exact",
            n_observations=len(y_true),
            alpha=alpha,
            decision=StatisticalDecision.INCOMPATIBLE_DESIGN,
            interpretation_note="Prediction arrays are not aligned in length.",
        )
    b = sum(1 for yt, pa, pb in zip(y_true, pred_a, pred_b, strict=True) if pa == yt and pb != yt)
    c = sum(1 for yt, pa, pb in zip(y_true, pred_a, pred_b, strict=True) if pa != yt and pb == yt)
    n_disc = b + c
    if n_disc == 0:
        return StatisticalTestResult(
            test_name="mcnemar_exact",
            statistic=0.0,
            p_value=1.0,
            alpha=alpha,
            n_observations=len(y_true),
            decision=StatisticalDecision.FAIL_TO_REJECT_NULL,
            interpretation_note="Zero discordant predictions (b=0, c=0).",
        )
    k = min(b, c)
    # Exact two-sided binomial tail P(X <= k) * 2
    tail = sum(math.comb(n_disc, i) * (0.5**n_disc) for i in range(k + 1))
    p_val = min(1.0, 2.0 * tail)
    decision = (
        StatisticalDecision.REJECT_NULL
        if p_val < alpha
        else StatisticalDecision.FAIL_TO_REJECT_NULL
    )
    return StatisticalTestResult(
        test_name="mcnemar_exact",
        statistic=float(abs(b - c)),
        p_value=round(p_val, 6),
        alpha=alpha,
        n_observations=len(y_true),
        decision=decision,
        paired=True,
        assumptions_note=f"Discordant counts b={b} (A only correct), c={c} (B only correct).",
        interpretation_note=(
            "Failure to reject null does not establish model equivalence."
            if decision == StatisticalDecision.FAIL_TO_REJECT_NULL
            else "Statistically significant difference in discordant predictions."
        ),
    )


def apply_multiple_comparison_correction(
    p_values: list[float],
    *,
    method: CorrectionMethod = CorrectionMethod.HOLM,
    alpha: float = 0.05,
) -> MultipleComparisonResult:
    """Apply Bonferroni, Holm, or Benjamini-Hochberg adjustment cleanly."""
    m = len(p_values)
    if m == 0:
        return MultipleComparisonResult(
            method=method,
            alpha=alpha,
            original_p_values=(),
            adjusted_p_values=(),
            rejected=(),
            n_comparisons=0,
        )
    adj = [0.0] * m
    if method == CorrectionMethod.BONFERRONI:
        adj = [min(1.0, p * m) for p in p_values]
    elif method == CorrectionMethod.HOLM:
        order = sorted(range(m), key=lambda i: p_values[i])
        running_max = 0.0
        for rank, idx in enumerate(order):
            val = min(1.0, p_values[idx] * (m - rank))
            running_max = max(running_max, val)
            adj[idx] = running_max
    else:  # BENJAMINI_HOCHBERG
        order = sorted(range(m), key=lambda i: p_values[i], reverse=True)
        running_min = 1.0
        for rev_rank, idx in enumerate(order):
            rank = m - rev_rank
            val = min(1.0, p_values[idx] * m / rank)
            running_min = min(running_min, val)
            adj[idx] = running_min
    adj_r = tuple(round(v, 6) for v in adj)
    return MultipleComparisonResult(
        method=method,
        alpha=alpha,
        original_p_values=tuple(round(p, 6) for p in p_values),
        adjusted_p_values=adj_r,
        rejected=tuple(v < alpha for v in adj_r),
        n_comparisons=m,
    )


def compute_effect_size(a: list[float], b: list[float]) -> EffectSize:
    """Compute paired absolute/relative differences, Cohen's d_z, and Hedges' g."""
    if len(a) != len(b) or not a:
        return EffectSize(undefined_reason="Empty or unequal sample lengths.")
    diffs = [float(x) - float(y) for x, y in zip(a, b, strict=True)]
    mean_d = statistics.mean(diffs)
    mean_b = statistics.mean(b)
    rel = (mean_d / abs(mean_b)) if abs(mean_b) > 1e-12 else None
    if len(diffs) < 2:
        return EffectSize(
            absolute_diff=round(mean_d, 6),
            relative_diff=round(rel, 6) if rel is not None else None,
            undefined_reason="Need >= 2 paired observations for standardized effect size.",
        )
    std_d = statistics.stdev(diffs)
    if std_d <= 1e-12:
        return EffectSize(
            absolute_diff=round(mean_d, 6),
            relative_diff=round(rel, 6) if rel is not None else None,
            undefined_reason="Zero variance in paired differences.",
        )
    d = mean_d / std_d
    n = len(diffs)
    j = 1.0 - (3.0 / (4.0 * (n - 1) - 1.0)) if n > 2 else 1.0
    return EffectSize(
        absolute_diff=round(mean_d, 6),
        relative_diff=round(rel, 6) if rel is not None else None,
        cohens_d=round(d, 6),
        hedges_g=round(d * j, 6),
    )
