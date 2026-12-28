"""Explicitly labeled synthetic controlled failure fixtures (WP6.12, WP6.49)."""

from __future__ import annotations

from dataclasses import dataclass

from researchforge.debugging.contracts import FailureCategory, FailureRecord
from researchforge.debugging.diagnosis import (
    build_failure_signature,
    collect_failure_evidence,
    diagnose_failure,
)


@dataclass(frozen=True, slots=True)
class SyntheticFailureFixture:
    fixture_id: str
    expected_category: FailureCategory
    record: FailureRecord


def build_synthetic_failure_fixtures() -> tuple[SyntheticFailureFixture, ...]:
    """Return 12 benign synthetic failure fixtures for offline diagnosis evaluation."""
    specs: list[tuple[str, FailureCategory, str, int | None, str, dict[str, float]]] = [
        (
            "syn-syntax",
            FailureCategory.SOURCE_CODE,
            "Syntax error in script",
            1,
            "SyntaxError: invalid syntax at line 12",
            {},
        ),
        (
            "syn-name",
            FailureCategory.SOURCE_CODE,
            "Undefined identifier",
            1,
            "NameError: name 'x_train' is not defined",
            {},
        ),
        (
            "syn-import",
            FailureCategory.SOURCE_CODE,
            "Missing module",
            1,
            "ModuleNotFoundError: No module named 'torch'",
            {},
        ),
        (
            "syn-config",
            FailureCategory.CONFIGURATION,
            "Bad hyperparameter",
            1,
            "Unsupported hyperparameter 'bad_k' for 'svm'",
            {},
        ),
        (
            "syn-shape",
            FailureCategory.SCIENTIFIC_DATA,
            "Shape mismatch",
            1,
            "ValueError: Found input variables with inconsistent numbers of samples",
            {},
        ),
        (
            "syn-labels",
            FailureCategory.SCIENTIFIC_DATA,
            "Insufficient class samples",
            1,
            "ValueError: The least populated class in y has only 1 member",
            {},
        ),
        (
            "syn-nan",
            FailureCategory.NUMERICAL,
            "Non-finite values",
            1,
            "ValueError: Input contains NaN or non-finite values",
            {},
        ),
        (
            "syn-prob",
            FailureCategory.NUMERICAL,
            "Invalid probability row",
            1,
            "ValueError: Probability row 0 sums to 0.720000 (expected ~1.0)",
            {},
        ),
        (
            "syn-timeout",
            FailureCategory.EXECUTION_TIMEOUT,
            "Wall timeout exceeded",
            None,
            "Exceeded wall_timeout_seconds=60",
            {},
        ),
        (
            "syn-oom",
            FailureCategory.EXECUTION_MEMORY,
            "Possible OOM kill",
            137,
            "Process killed (MemoryError / OOM)",
            {},
        ),
        (
            "syn-artifact",
            FailureCategory.EVALUATION,
            "Missing artifact",
            1,
            "FileNotFoundError: missing artifact predictions.csv",
            {},
        ),
        (
            "syn-metric",
            FailureCategory.EVALUATION,
            "Metric mismatch",
            0,
            "Metric mismatch detected against host recomputation",
            {"accuracy": 0.15},
        ),
    ]
    out: list[SyntheticFailureFixture] = []
    for fid, cat, summary, rc, stderr, disc in specs:
        ev = collect_failure_evidence(
            exit_code=rc,
            stderr=stderr,
            metric_discrepancies=disc,
            telemetry={"oom_killed": True} if fid == "syn-oom" else {},
        )
        sig = build_failure_signature(cat, ev, summary=summary)
        rec = FailureRecord(
            failure_id=fid,
            category=cat,
            summary=summary,
            evidence=ev,
            signature=sig,
            is_synthetic=True,
        )
        out.append(SyntheticFailureFixture(fixture_id=fid, expected_category=cat, record=rec))
    return tuple(out)


def evaluate_diagnosis_benchmark() -> dict[str, object]:
    """Evaluate deterministic rule diagnosis strictly on synthetic labeled fixtures."""
    fixtures = build_synthetic_failure_fixtures()
    correct = 0
    abstained = 0
    details: list[dict[str, object]] = []
    for fx in fixtures:
        diag = diagnose_failure(fx.record)
        hit = diag.primary_category == fx.expected_category
        if hit:
            correct += 1
        if diag.abstained:
            abstained += 1
        details.append(
            {
                "fixture_id": fx.fixture_id,
                "expected": str(fx.expected_category),
                "predicted": str(diag.primary_category),
                "confidence": str(diag.overall_confidence),
                "correct": hit,
                "abstained": diag.abstained,
            }
        )
    total = len(fixtures)
    return {
        "benchmark_type": "synthetic_offline_fixtures_only",
        "total_fixtures": total,
        "correct_count": correct,
        "abstained_count": abstained,
        "category_accuracy": round(correct / total, 4) if total else 0.0,
        "details": details,
    }
