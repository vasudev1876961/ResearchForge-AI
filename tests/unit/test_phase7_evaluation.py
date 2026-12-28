"""Unit tests for Phase 7 statistics, calibration, verification & integrity."""

from __future__ import annotations

import pytest

from researchforge.evaluation import (
    ClaimCategory,
    ClaimStatus,
    CorrectionMethod,
    DeterministicLexicalVerifier,
    IntegritySeverity,
    ScientificClaim,
    StatisticalDecision,
    analyze_prediction_disagreement,
    apply_multiple_comparison_correction,
    audit_scientific_integrity,
    check_comparison_compatibility,
    compute_brier_score,
    compute_calibration_metrics,
    compute_descriptive_stats,
    compute_effect_size,
    compute_selective_prediction,
    decompose_compound_claim,
    detect_numerical_contradiction,
    evaluate_verifier_benchmark,
    mcnemar_test,
    paired_bootstrap_ci,
    paired_permutation_test,
    verify_causal_or_novelty_claim,
    verify_comparative_claim,
    verify_numerical_claim,
    verify_reproducibility_claim,
    verify_statistical_claim,
    wilson_score_interval,
)

pytestmark = pytest.mark.unit


def test_descriptive_stats_and_cis_handle_edge_cases() -> None:
    empty = compute_descriptive_stats([])
    assert empty.n_valid == 0 and empty.sample_std is None

    single = compute_descriptive_stats([5.0, None, float("nan")])
    assert single.n_valid == 1 and single.n_missing == 2 and single.sample_std is None

    full = compute_descriptive_stats([1.0, 2.0, 3.0, 4.0, 5.0])
    assert full.mean == pytest.approx(3.0)
    assert full.median == pytest.approx(3.0)
    assert full.iqr == pytest.approx(2.0)

    w = wilson_score_interval(9, 10)
    assert (
        w.lower is not None and w.upper is not None and 0.0 <= w.lower < w.estimate < w.upper <= 1.0
    )  # type: ignore[operator]
    assert wilson_score_interval(0, 0).estimate is None

    boot = paired_bootstrap_ci([0.9, 0.92, 0.95], [0.85, 0.87, 0.90], n_resamples=500, seed=42)
    assert boot.lower is not None and boot.upper is not None and boot.lower > 0.0
    assert paired_bootstrap_ci([1.0], [1.0]).estimate is None


def test_hypothesis_tests_corrections_and_effect_sizes() -> None:
    # Identical samples -> FAIL_TO_REJECT_NULL, p=1.0
    t_eq = paired_permutation_test([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])
    assert t_eq.decision == StatisticalDecision.FAIL_TO_REJECT_NULL
    assert t_eq.p_value == pytest.approx(1.0)

    # Incompatible lengths
    assert (
        paired_permutation_test([1.0, 2.0], [1.0]).decision
        == StatisticalDecision.INCOMPATIBLE_DESIGN
    )
    assert (
        paired_permutation_test([1.0], [1.0]).decision
        == StatisticalDecision.INSUFFICIENT_OBSERVATIONS
    )

    # Strong paired difference with n=8 exact enumeration
    a = [1.0] * 8
    b = [0.0] * 8
    t_sig = paired_permutation_test(a, b, alpha=0.05)
    assert t_sig.decision == StatisticalDecision.REJECT_NULL
    assert t_sig.p_value is not None and t_sig.p_value < 0.01

    # Exact McNemar
    y = [0, 0, 1, 1, 0, 1]
    pa = [0, 0, 1, 1, 0, 1]
    pb = [1, 1, 0, 0, 1, 0]
    mcn = mcnemar_test(y, pa, pb)
    assert mcn.p_value is not None and mcn.p_value < 0.05
    assert mcnemar_test(y, pa, pa).p_value == pytest.approx(1.0)

    # Multiple comparison corrections
    pvals = [0.01, 0.03, 0.20]
    bon = apply_multiple_comparison_correction(pvals, method=CorrectionMethod.BONFERRONI)
    assert bon.adjusted_p_values == (0.03, 0.09, 0.6)
    holm = apply_multiple_comparison_correction(pvals, method=CorrectionMethod.HOLM)
    assert holm.adjusted_p_values[0] == pytest.approx(0.03)
    bh = apply_multiple_comparison_correction(pvals, method=CorrectionMethod.BENJAMINI_HOCHBERG)
    assert bh.adjusted_p_values[0] <= bh.adjusted_p_values[1] <= bh.adjusted_p_values[2]

    # Effect sizes
    eff = compute_effect_size([0.95, 0.96, 0.98], [0.90, 0.92, 0.91])
    assert eff.cohens_d is not None and eff.hedges_g is not None and eff.cohens_d > 0
    assert compute_effect_size([1.0, 1.0], [1.0, 1.0]).undefined_reason is not None


def test_calibration_selective_prediction_and_disagreement() -> None:
    y = [0, 1, 0, 1]
    pred_a = [0, 1, 0, 1]
    pred_b = [0, 0, 0, 1]
    probs = [[0.9, 0.1], [0.2, 0.8], [0.8, 0.2], [0.1, 0.9]]
    assert compute_brier_score(y, probs, [0, 1]) < 0.1
    cal = compute_calibration_metrics(y, probs, [0, 1], n_bins=5)
    assert cal.ece is not None and cal.mce is not None and len(cal.bins) == 5

    sel = compute_selective_prediction(y, pred_a, probs)
    assert sel.aurc == pytest.approx(0.0)

    dis = analyze_prediction_disagreement(y, pred_a, pred_b)
    assert dis["only_a_correct"] == 1 and dis["disagreement_count"] == 1

    assert (
        check_comparison_compatibility(
            {"dataset_id": "a", "split_sha256": "1", "metric_name": "f1"},
            {"dataset_id": "a", "split_sha256": "1", "metric_name": "f1"},
        ).compatible
        is True
    )
    assert (
        check_comparison_compatibility(
            {"dataset_id": "a", "split_sha256": "1", "metric_name": "f1"},
            {"dataset_id": "b", "split_sha256": "2", "metric_name": "f1"},
        ).compatible
        is False
    )


def test_claim_verification_contradictions_integrity_and_benchmark() -> None:
    assert decompose_compound_claim("A is faster and B is accurate.") == (
        "A is faster",
        "B is accurate",
    )

    c_num = ScientificClaim(
        text="acc=0.95", category=ClaimCategory.QUANTITATIVE, context={"ds": "bc"}
    )
    assert (
        verify_numerical_claim(c_num, observed_value=0.95, claimed_value=0.95).status
        == ClaimStatus.SUPPORTED
    )
    assert (
        verify_numerical_claim(c_num, observed_value=0.90, claimed_value=0.95).status
        == ClaimStatus.CONTRADICTED
    )
    assert (
        verify_numerical_claim(c_num, observed_value=None, claimed_value=0.95).status
        == ClaimStatus.INSUFFICIENT_EVIDENCE
    )

    c_cmp = ScientificClaim(text="A > B", category=ClaimCategory.COMPARATIVE)
    assert (
        verify_comparative_claim(c_cmp, value_a=0.9, value_b=0.8, direction="greater").status
        == ClaimStatus.SUPPORTED
    )
    assert (
        verify_comparative_claim(c_cmp, value_a=0.8, value_b=0.9, direction="greater").status
        == ClaimStatus.CONTRADICTED
    )

    c_stat = ScientificClaim(text="sig", category=ClaimCategory.STATISTICAL_SIGNIFICANCE)
    assert (
        verify_statistical_claim(c_stat, p_value=None, test_performed=False).status
        == ClaimStatus.INSUFFICIENT_EVIDENCE
    )
    assert verify_statistical_claim(c_stat, p_value=0.01).status == ClaimStatus.SUPPORTED

    c_rep = ScientificClaim(text="repro", category=ClaimCategory.REPRODUCIBILITY)
    assert (
        verify_reproducibility_claim(
            c_rep, config_match=True, split_match=True, predictions_match=True, metrics_match=True
        ).status
        == ClaimStatus.SUPPORTED
    )
    assert (
        verify_reproducibility_claim(
            c_rep, config_match=True, split_match=True, predictions_match=False, metrics_match=True
        ).status
        == ClaimStatus.PARTIALLY_SUPPORTED
    )

    c_cau = ScientificClaim(text="causes", category=ClaimCategory.CAUSAL)
    assert (
        verify_causal_or_novelty_claim(c_cau).status
        == ClaimStatus.NOT_TESTABLE_WITH_AVAILABLE_EVIDENCE
    )

    # Contradiction vs contextual difference
    c_other_ctx = ScientificClaim(
        text="acc=0.8", category=ClaimCategory.QUANTITATIVE, context={"ds": "wine"}
    )
    con_true = detect_numerical_contradiction(c_num, 0.95, c_num, 0.80)
    assert con_true is not None and con_true.same_context is True
    con_ctx = detect_numerical_contradiction(c_num, 0.95, c_other_ctx, 0.80)
    assert con_ctx is not None and con_ctx.same_context is False

    # Lexical verifier baseline
    lex = DeterministicLexicalVerifier()
    assert lex.verify("accuracy 0.95", "The model achieved accuracy 0.95.") == ClaimStatus.SUPPORTED
    assert lex.verify("novel", "Standard logistic regression.") == ClaimStatus.INSUFFICIENT_EVIDENCE

    # Integrity audit
    findings = audit_scientific_integrity(
        affected_ref="s1",
        overlap_count=2,
        has_baseline=False,
        n_seeds=1,
        has_failed_runs_reported=False,
        has_uncertainty=False,
        test_set_used_for_tuning=True,
    )
    assert any(f.severity == IntegritySeverity.CRITICAL for f in findings)
    assert len(findings) == 6

    # Frozen 60-case benchmark
    bench = evaluate_verifier_benchmark()
    assert bench["total_cases"] == 60
    assert bench["accuracy"] == 1.0
    assert bench["false_support_rate"] == 0.0
    assert bench["false_contradiction_rate"] == 0.0
