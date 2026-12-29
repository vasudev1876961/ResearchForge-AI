"""Deterministic annotation assistance & review prioritization (Phase 10.2.6)."""

from researchforge.annotation.assistance.engine import (
    ASSISTANCE_VERSION,
    AssistanceReport,
    RankedSentence,
    analyze_claim_evidence,
)
from researchforge.annotation.assistance.prioritization import (
    ActiveLearningStrategy,
    build_stratified_pilot,
    prioritize_queue,
)

__all__ = [
    "ASSISTANCE_VERSION",
    "ActiveLearningStrategy",
    "AssistanceReport",
    "RankedSentence",
    "analyze_claim_evidence",
    "build_stratified_pilot",
    "prioritize_queue",
]
