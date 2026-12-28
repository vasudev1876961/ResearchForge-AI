"""Training-data provenance and explicit eligibility policy (WP1.12)."""

from __future__ import annotations

from researchforge.core.contracts import (
    ProvenanceCategory,
    SensitivityLevel,
    TrainingEligibility,
)
from researchforge.core.models import ProvenanceRecord


def evaluate_training_eligibility(
    record: ProvenanceRecord,
    *,
    allow_restricted: bool = False,
) -> tuple[TrainingEligibility, str]:
    """Explicitly evaluate whether a provenance record may enter supervised training.

    A provenance category alone NEVER automatically grants eligibility.
    """
    if record.category == ProvenanceCategory.SYNTHETIC_DRAFT:
        return (
            TrainingEligibility.INELIGIBLE,
            "SYNTHETIC_DRAFT records cannot become supervised ground-truth labels.",
        )

    if record.sensitivity == SensitivityLevel.CONFIDENTIAL:
        return (
            TrainingEligibility.INELIGIBLE,
            "CONFIDENTIAL records are blocked from training datasets.",
        )

    if record.sensitivity == SensitivityLevel.RESTRICTED and not allow_restricted:
        return (
            TrainingEligibility.PENDING_REVIEW,
            "RESTRICTED records require explicit approval before training use.",
        )

    if not record.is_verified:
        return (
            TrainingEligibility.PENDING_REVIEW,
            "Record lacks explicit verification (is_verified=False).",
        )

    if not record.verification_method:
        return (
            TrainingEligibility.PENDING_REVIEW,
            "Record must declare a verification_method before becoming eligible.",
        )

    if record.category == ProvenanceCategory.AUTHORITATIVE_SOURCE and not record.license_tag:
        return (
            TrainingEligibility.PENDING_REVIEW,
            "AUTHORITATIVE_SOURCE records require license_tag metadata.",
        )

    return (
        TrainingEligibility.ELIGIBLE,
        f"Verified {record.category} record via {record.verification_method}.",
    )


def apply_eligibility_decision(
    record: ProvenanceRecord,
    *,
    allow_restricted: bool = False,
) -> ProvenanceRecord:
    """Return a copy of `record` with evaluated training_eligibility and reason."""
    eligibility, reason = evaluate_training_eligibility(record, allow_restricted=allow_restricted)
    return record.model_copy(
        update={
            "training_eligibility": eligibility,
            "eligibility_reason": reason,
        }
    )
