"""Deterministic claim verification, contradiction detection & integrity audit (WP7.31-WP7.48)."""

from __future__ import annotations

import math
import re
from abc import ABC, abstractmethod

from researchforge.evaluation.contracts import (
    ClaimCategory,
    ClaimStatus,
    ClaimVerificationResult,
    ContradictionRecord,
    EvidenceRef,
    IntegritySeverity,
    ScientificClaim,
    ScientificIntegrityFinding,
)
from researchforge.evaluation.ml_eval import check_comparison_compatibility

_SPLIT_CONJ_RE = re.compile(r"\s+\band\b\s+", re.IGNORECASE)


def decompose_compound_claim(statement: str) -> tuple[str, ...]:
    """Deterministically split a simple compound 'A and B' statement into atomic claims."""
    parts = [p.strip().rstrip(".") for p in _SPLIT_CONJ_RE.split(statement.strip()) if p.strip()]
    return tuple(parts) if parts else (statement.strip(),)


def verify_numerical_claim(
    claim: ScientificClaim,
    *,
    observed_value: float | None,
    claimed_value: float,
    tolerance: float = 1e-4,
    evidence_refs: tuple[EvidenceRef, ...] = (),
) -> ClaimVerificationResult:
    """Verify a quantitative numerical claim against observed experimental evidence."""
    if observed_value is None or not math.isfinite(observed_value):
        return ClaimVerificationResult(
            claim_id=claim.claim_id,
            status=ClaimStatus.INSUFFICIENT_EVIDENCE,
            rationale="No valid finite observed metric value available.",
            expected_value=claimed_value,
            tolerance=tolerance,
            evidence_refs=evidence_refs,
        )
    diff = abs(observed_value - claimed_value)
    status = ClaimStatus.SUPPORTED if diff <= tolerance else ClaimStatus.CONTRADICTED
    return ClaimVerificationResult(
        claim_id=claim.claim_id,
        status=status,
        rationale=f"abs(observed={observed_value:.6f} - claimed={claimed_value:.6f}) = {diff:.6f}.",
        observed_value=observed_value,
        expected_value=claimed_value,
        tolerance=tolerance,
        evidence_refs=evidence_refs,
    )


def verify_comparative_claim(
    claim: ScientificClaim,
    *,
    value_a: float | None,
    value_b: float | None,
    direction: str = "greater",
    meta_a: dict[str, object] | None = None,
    meta_b: dict[str, object] | None = None,
    tolerance: float = 1e-6,
    evidence_refs: tuple[EvidenceRef, ...] = (),
) -> ClaimVerificationResult:
    """Verify comparative claims only when dataset/split/metric compatibility holds."""
    if meta_a is not None and meta_b is not None:
        compat = check_comparison_compatibility(meta_a, meta_b)
        if not compat.compatible:
            return ClaimVerificationResult(
                claim_id=claim.claim_id,
                status=ClaimStatus.INCOMPATIBLE_EVIDENCE,
                rationale="; ".join(compat.mismatches),
                evidence_refs=evidence_refs,
            )
    if value_a is None or value_b is None:
        return ClaimVerificationResult(
            claim_id=claim.claim_id,
            status=ClaimStatus.INSUFFICIENT_EVIDENCE,
            rationale="Missing metric for one or both compared configurations.",
            evidence_refs=evidence_refs,
        )
    diff = value_a - value_b
    if direction == "greater":
        status = ClaimStatus.SUPPORTED if diff > tolerance else ClaimStatus.CONTRADICTED
    elif direction == "less":
        status = ClaimStatus.SUPPORTED if diff < -tolerance else ClaimStatus.CONTRADICTED
    elif direction == "equal":
        status = ClaimStatus.SUPPORTED if abs(diff) <= tolerance else ClaimStatus.CONTRADICTED
    else:
        return ClaimVerificationResult(
            claim_id=claim.claim_id,
            status=ClaimStatus.NOT_TESTABLE_WITH_AVAILABLE_EVIDENCE,
            rationale=f"Unsupported comparison direction: {direction!r}.",
            evidence_refs=evidence_refs,
        )
    return ClaimVerificationResult(
        claim_id=claim.claim_id,
        status=status,
        rationale=f"value_a={value_a:.6f}, value_b={value_b:.6f}, diff={diff:.6f} ({direction}).",
        observed_value=round(diff, 6),
        tolerance=tolerance,
        evidence_refs=evidence_refs,
    )


def verify_statistical_claim(
    claim: ScientificClaim,
    *,
    p_value: float | None,
    alpha: float = 0.05,
    test_performed: bool = True,
) -> ClaimVerificationResult:
    """Reject significance claims lacking a valid statistical test."""
    if not test_performed or p_value is None or not math.isfinite(p_value):
        return ClaimVerificationResult(
            claim_id=claim.claim_id,
            status=ClaimStatus.INSUFFICIENT_EVIDENCE,
            rationale="Statistical significance claim requires a valid executed test p-value.",
        )
    status = ClaimStatus.SUPPORTED if p_value < alpha else ClaimStatus.CONTRADICTED
    return ClaimVerificationResult(
        claim_id=claim.claim_id,
        status=status,
        rationale=f"p_value={p_value:.6f} vs alpha={alpha}.",
        observed_value=p_value,
        expected_value=alpha,
    )


def verify_reproducibility_claim(
    claim: ScientificClaim,
    *,
    config_match: bool,
    split_match: bool,
    predictions_match: bool,
    metrics_match: bool,
) -> ClaimVerificationResult:
    """Verify exact vs metric-level reproducibility claims transparently."""
    if config_match and split_match and predictions_match and metrics_match:
        return ClaimVerificationResult(
            claim_id=claim.claim_id,
            status=ClaimStatus.SUPPORTED,
            rationale=(
                "Exact artifact reproducibility verified (config, split, predictions, metrics)."
            ),
        )
    if config_match and split_match and metrics_match and not predictions_match:
        return ClaimVerificationResult(
            claim_id=claim.claim_id,
            status=ClaimStatus.PARTIALLY_SUPPORTED,
            rationale="Metrics matched, but prediction artifact hashes differed.",
        )
    return ClaimVerificationResult(
        claim_id=claim.claim_id,
        status=ClaimStatus.CONTRADICTED,
        rationale="Reproducibility check failed on config, split, or metric agreement.",
    )


def verify_causal_or_novelty_claim(claim: ScientificClaim) -> ClaimVerificationResult:
    """Safeguard: causal/novelty claims cannot be verified from simple benchmark diffs."""
    return ClaimVerificationResult(
        claim_id=claim.claim_id,
        status=ClaimStatus.NOT_TESTABLE_WITH_AVAILABLE_EVIDENCE,
        rationale=(
            f"Claim category '{claim.category}' requires dedicated causal identification "
            "or exhaustive literature review beyond deterministic benchmark evidence."
        ),
    )


def detect_numerical_contradiction(
    claim_a: ScientificClaim,
    val_a: float,
    claim_b: ScientificClaim,
    val_b: float,
    *,
    tolerance: float = 1e-4,
) -> ContradictionRecord | None:
    """Detect conflicting numerical claims; distinguish true contradictions from context diffs."""
    same_ctx = claim_a.context == claim_b.context
    if abs(val_a - val_b) <= tolerance:
        return None
    return ContradictionRecord(
        claim_a_id=claim_a.claim_id,
        claim_b_id=claim_b.claim_id,
        category="numerical_contradiction" if same_ctx else "contextual_difference",
        same_context=same_ctx,
        severity=IntegritySeverity.ERROR if same_ctx else IntegritySeverity.INFO,
        description=(
            f"Values differ ({val_a:.6f} vs {val_b:.6f}) under "
            f"{'identical' if same_ctx else 'different'} context."
        ),
    )


def audit_scientific_integrity(
    *,
    affected_ref: str,
    overlap_count: int = 0,
    has_baseline: bool = True,
    n_seeds: int = 3,
    has_failed_runs_reported: bool = True,
    has_uncertainty: bool = True,
    test_set_used_for_tuning: bool = False,
) -> list[ScientificIntegrityFinding]:
    """Transparent rule-based scientific integrity audit (no arbitrary composite score)."""
    findings: list[ScientificIntegrityFinding] = []
    if overlap_count > 0:
        findings.append(
            ScientificIntegrityFinding(
                code="DATA_LEAKAGE_OVERLAP",
                severity=IntegritySeverity.CRITICAL,
                affected_ref=affected_ref,
                description=f"Detected {overlap_count} overlapping train/evaluation sample(s).",
                recommended_action="Rebuild partitions with zero overlap and re-run evaluation.",
            )
        )
    if test_set_used_for_tuning:
        findings.append(
            ScientificIntegrityFinding(
                code="TEST_SET_TUNING_LEAKAGE",
                severity=IntegritySeverity.CRITICAL,
                affected_ref=affected_ref,
                description="Held-out test partition was accessed during hyperparameter tuning.",
                recommended_action="Freeze validation-only selection before final test evaluation.",
            )
        )
    if not has_baseline:
        findings.append(
            ScientificIntegrityFinding(
                code="MISSING_BASELINE",
                severity=IntegritySeverity.ERROR,
                affected_ref=affected_ref,
                description="Evaluation lacks a matched baseline configuration.",
                recommended_action="Add a matched default baseline under identical split protocol.",
            )
        )
    if not has_failed_runs_reported:
        findings.append(
            ScientificIntegrityFinding(
                code="UNREPORTED_FAILURES",
                severity=IntegritySeverity.ERROR,
                affected_ref=affected_ref,
                description="Failed runs were omitted from summary reporting.",
                recommended_action="Preserve and report all failed/timed-out runs.",
            )
        )
    if n_seeds < 3:
        findings.append(
            ScientificIntegrityFinding(
                code="LOW_REPETITION_COUNT",
                severity=IntegritySeverity.WARNING,
                affected_ref=affected_ref,
                description=f"Only {n_seeds} seed(s) evaluated; statistical power is limited.",
                recommended_action="Increase independent seeds before claiming generalization.",
            )
        )
    if not has_uncertainty:
        findings.append(
            ScientificIntegrityFinding(
                code="MISSING_UNCERTAINTY",
                severity=IntegritySeverity.WARNING,
                affected_ref=affected_ref,
                description="Point estimates reported without standard deviation or CI.",
                recommended_action="Include sample std or confidence intervals where n >= 2.",
            )
        )
    return findings


class SemanticVerifierInterface(ABC):
    """Provider-independent interface for future learned claim-evidence verification."""

    @abstractmethod
    def verify(self, claim_text: str, evidence_passage: str) -> ClaimStatus:
        """Return verification relation or abstain honestly."""


class DeterministicLexicalVerifier(SemanticVerifierInterface):
    """Honest lexical baseline (never claims neural semantic entailment)."""

    def verify(self, claim_text: str, evidence_passage: str) -> ClaimStatus:
        c = claim_text.strip().lower()
        e = evidence_passage.strip().lower()
        if not c or not e:
            return ClaimStatus.INSUFFICIENT_EVIDENCE
        if c in e:
            return ClaimStatus.SUPPORTED
        return ClaimStatus.INSUFFICIENT_EVIDENCE


def build_claim_with_category(text: str, category: ClaimCategory) -> ScientificClaim:
    return ScientificClaim(text=text, category=category)
