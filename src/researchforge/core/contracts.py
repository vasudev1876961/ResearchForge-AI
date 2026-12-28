"""Shared domain enums, constants, and structural contracts (WP1.6, WP1.7, WP1.8)."""

from __future__ import annotations

from enum import StrEnum

SCHEMA_VERSION = "1.0.0"


class WorkflowState(StrEnum):
    """Foundational workflow lifecycle states (WP1.7)."""

    CREATED = "CREATED"
    PLANNING = "PLANNING"
    READY = "READY"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"


TERMINAL_WORKFLOW_STATES: frozenset[WorkflowState] = frozenset(
    {
        WorkflowState.COMPLETED,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
        WorkflowState.BUDGET_EXCEEDED,
    }
)


class EpistemicStatus(StrEnum):
    """Approved Phase 0 epistemic status taxonomy (WP1.8)."""

    OBSERVED = "OBSERVED"
    LITERATURE_VERIFIED = "LITERATURE_VERIFIED"
    PREDICTED = "PREDICTED"
    HYPOTHESIS = "HYPOTHESIS"
    SUGGESTION = "SUGGESTION"
    VERIFIED_CONCLUSION = "VERIFIED_CONCLUSION"
    UNVERIFIED = "UNVERIFIED"
    CONTRADICTED = "CONTRADICTED"


class ProvenanceCategory(StrEnum):
    """Approved training-data provenance categories (WP1.12)."""

    HUMAN_VERIFIED = "HUMAN_VERIFIED"
    EXECUTION_VERIFIED = "EXECUTION_VERIFIED"
    AUTHORITATIVE_SOURCE = "AUTHORITATIVE_SOURCE"
    SYNTHETIC_DRAFT = "SYNTHETIC_DRAFT"


class SensitivityLevel(StrEnum):
    """Data sensitivity classification for provenance records."""

    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    RESTRICTED = "RESTRICTED"
    CONFIDENTIAL = "CONFIDENTIAL"


class TrainingEligibility(StrEnum):
    """Explicit training-data eligibility decision."""

    ELIGIBLE = "ELIGIBLE"
    INELIGIBLE = "INELIGIBLE"
    PENDING_REVIEW = "PENDING_REVIEW"


class ApprovalStatus(StrEnum):
    """Human-in-the-loop approval request lifecycle."""

    PENDING = "PENDING"
    APPROVED = "APPROVED"
    DENIED = "DENIED"
    EXPIRED = "EXPIRED"


class RiskTier(StrEnum):
    """Risk classification for tools, requests, and approvals."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ModelLineage(StrEnum):
    """Distinction between pretrained, custom-trained, and fine-tuned models."""

    PRETRAINED = "PRETRAINED"
    CUSTOM_TRAINED = "CUSTOM_TRAINED"
    FINE_TUNED = "FINE_TUNED"


class VerificationOutcome(StrEnum):
    """Outcome emitted by claim verification checks."""

    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class RunStatus(StrEnum):
    """Status of an individual experiment run record."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    TIMEOUT = "TIMEOUT"
    RESOURCE_LIMIT_EXCEEDED = "RESOURCE_LIMIT_EXCEEDED"
