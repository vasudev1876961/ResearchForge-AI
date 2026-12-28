"""Frozen 60-case controlled verifier evaluation benchmark (WP7.56-WP7.59)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from researchforge.evaluation.contracts import (
    ClaimCategory,
    ClaimStatus,
    ScientificClaim,
)
from researchforge.evaluation.verification import (
    verify_causal_or_novelty_claim,
    verify_comparative_claim,
    verify_numerical_claim,
    verify_reproducibility_claim,
    verify_statistical_claim,
)


@dataclass(frozen=True, slots=True)
class VerifierCase:
    case_id: str
    category: ClaimCategory
    expected: ClaimStatus
    kind: str
    kwargs: dict[str, Any]


def build_frozen_verifier_benchmark() -> tuple[VerifierCase, ...]:
    """Build 60 deterministic, frozen labeled verification cases across 6 families."""
    cases: list[VerifierCase] = []
    # 10 supported numerical
    for i in range(10):
        v = round(0.80 + 0.01 * i, 4)
        cases.append(
            VerifierCase(
                case_id=f"num-sup-{i}",
                category=ClaimCategory.QUANTITATIVE,
                expected=ClaimStatus.SUPPORTED,
                kind="numerical",
                kwargs={"observed_value": v, "claimed_value": v, "tolerance": 1e-4},
            )
        )
    # 10 contradicted numerical
    for i in range(10):
        v = round(0.70 + 0.01 * i, 4)
        cases.append(
            VerifierCase(
                case_id=f"num-con-{i}",
                category=ClaimCategory.QUANTITATIVE,
                expected=ClaimStatus.CONTRADICTED,
                kind="numerical",
                kwargs={
                    "observed_value": v,
                    "claimed_value": round(v + 0.05, 4),
                    "tolerance": 1e-4,
                },
            )
        )
    # 10 comparative (5 supported, 5 incompatible)
    for i in range(5):
        cases.append(
            VerifierCase(
                case_id=f"cmp-sup-{i}",
                category=ClaimCategory.COMPARATIVE,
                expected=ClaimStatus.SUPPORTED,
                kind="comparative",
                kwargs={
                    "value_a": 0.95,
                    "value_b": 0.90,
                    "direction": "greater",
                    "meta_a": {"dataset_id": "bc", "split_sha256": "aaa", "metric_name": "acc"},
                    "meta_b": {"dataset_id": "bc", "split_sha256": "aaa", "metric_name": "acc"},
                },
            )
        )
    for i in range(5):
        cases.append(
            VerifierCase(
                case_id=f"cmp-inc-{i}",
                category=ClaimCategory.COMPARATIVE,
                expected=ClaimStatus.INCOMPATIBLE_EVIDENCE,
                kind="comparative",
                kwargs={
                    "value_a": 0.95,
                    "value_b": 0.90,
                    "direction": "greater",
                    "meta_a": {"dataset_id": "bc", "split_sha256": "aaa", "metric_name": "acc"},
                    "meta_b": {"dataset_id": "wine", "split_sha256": "bbb", "metric_name": "acc"},
                },
            )
        )
    # 10 statistical (5 supported p<0.05, 5 insufficient missing p-value)
    for i in range(5):
        cases.append(
            VerifierCase(
                case_id=f"stat-sup-{i}",
                category=ClaimCategory.STATISTICAL_SIGNIFICANCE,
                expected=ClaimStatus.SUPPORTED,
                kind="statistical",
                kwargs={"p_value": 0.01 + 0.005 * i, "alpha": 0.05, "test_performed": True},
            )
        )
    for i in range(5):
        cases.append(
            VerifierCase(
                case_id=f"stat-ins-{i}",
                category=ClaimCategory.STATISTICAL_SIGNIFICANCE,
                expected=ClaimStatus.INSUFFICIENT_EVIDENCE,
                kind="statistical",
                kwargs={"p_value": None, "alpha": 0.05, "test_performed": False},
            )
        )
    # 10 reproducibility (5 supported, 5 partially supported)
    for i in range(5):
        cases.append(
            VerifierCase(
                case_id=f"rep-sup-{i}",
                category=ClaimCategory.REPRODUCIBILITY,
                expected=ClaimStatus.SUPPORTED,
                kind="repro",
                kwargs={
                    "config_match": True,
                    "split_match": True,
                    "predictions_match": True,
                    "metrics_match": True,
                },
            )
        )
    for i in range(5):
        cases.append(
            VerifierCase(
                case_id=f"rep-part-{i}",
                category=ClaimCategory.REPRODUCIBILITY,
                expected=ClaimStatus.PARTIALLY_SUPPORTED,
                kind="repro",
                kwargs={
                    "config_match": True,
                    "split_match": True,
                    "predictions_match": False,
                    "metrics_match": True,
                },
            )
        )
    # 10 causal/novelty safeguards (all NOT_TESTABLE_WITH_AVAILABLE_EVIDENCE)
    for i in range(5):
        cases.append(
            VerifierCase(
                case_id=f"causal-{i}",
                category=ClaimCategory.CAUSAL,
                expected=ClaimStatus.NOT_TESTABLE_WITH_AVAILABLE_EVIDENCE,
                kind="causal_novelty",
                kwargs={},
            )
        )
    for i in range(5):
        cases.append(
            VerifierCase(
                case_id=f"novelty-{i}",
                category=ClaimCategory.NOVELTY,
                expected=ClaimStatus.NOT_TESTABLE_WITH_AVAILABLE_EVIDENCE,
                kind="causal_novelty",
                kwargs={},
            )
        )
    return tuple(cases)


def evaluate_verifier_benchmark() -> dict[str, Any]:
    """Run deterministic verifier on the frozen 60-case synthetic benchmark."""
    cases = build_frozen_verifier_benchmark()
    correct = 0
    false_support = 0
    false_contradict = 0
    abstained = 0
    rows: list[dict[str, Any]] = []
    abstain_set = {
        ClaimStatus.INSUFFICIENT_EVIDENCE,
        ClaimStatus.NOT_TESTABLE_WITH_AVAILABLE_EVIDENCE,
        ClaimStatus.INCOMPATIBLE_EVIDENCE,
    }
    for c in cases:
        claim = ScientificClaim(claim_id=c.case_id, text=c.case_id, category=c.category)
        if c.kind == "numerical":
            res = verify_numerical_claim(claim, **c.kwargs)
        elif c.kind == "comparative":
            res = verify_comparative_claim(claim, **c.kwargs)
        elif c.kind == "statistical":
            res = verify_statistical_claim(claim, **c.kwargs)
        elif c.kind == "repro":
            res = verify_reproducibility_claim(claim, **c.kwargs)
        else:
            res = verify_causal_or_novelty_claim(claim)

        hit = res.status == c.expected
        if hit:
            correct += 1
        if res.status == ClaimStatus.SUPPORTED and c.expected != ClaimStatus.SUPPORTED:
            false_support += 1
        if res.status == ClaimStatus.CONTRADICTED and c.expected != ClaimStatus.CONTRADICTED:
            false_contradict += 1
        if res.status in abstain_set:
            abstained += 1
        rows.append(
            {
                "case_id": c.case_id,
                "expected": str(c.expected),
                "predicted": str(res.status),
                "correct": hit,
            }
        )
    total = len(cases)
    return {
        "benchmark_type": "frozen_controlled_synthetic_60",
        "total_cases": total,
        "correct_count": correct,
        "accuracy": round(correct / total, 4) if total else 0.0,
        "false_support_count": false_support,
        "false_support_rate": round(false_support / total, 4) if total else 0.0,
        "false_contradiction_count": false_contradict,
        "false_contradiction_rate": round(false_contradict / total, 4) if total else 0.0,
        "abstention_count": abstained,
        "abstention_rate": round(abstained / total, 4) if total else 0.0,
        "details": rows,
    }
