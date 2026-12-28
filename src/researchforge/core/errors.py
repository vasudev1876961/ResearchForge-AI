"""Domain exception hierarchy for ResearchForge AI."""

from __future__ import annotations


class ResearchForgeError(Exception):
    """Base exception for all ResearchForge AI domain errors."""


class ConfigurationError(ResearchForgeError):
    """Raised when configuration values or files are invalid."""


class ValidationError(ResearchForgeError):
    """Raised when domain invariants or inputs fail validation."""


class WorkflowTransitionError(ResearchForgeError):
    """Raised when an illegal workflow state transition is attempted."""


class SecurityError(ResearchForgeError):
    """Raised when a security boundary or path constraint is violated."""


class PathSecurityError(SecurityError):
    """Raised when a path escapes configured roots or uses unsafe syntax."""


class StorageError(ResearchForgeError):
    """Raised when metadata or artifact storage operations fail."""


class ArtifactNotFoundError(StorageError):
    """Raised when a requested artifact digest does not exist."""


class ArtifactIntegrityError(StorageError):
    """Raised when an artifact's computed SHA-256 does not match its digest."""


class RecordNotFoundError(StorageError):
    """Raised when a requested database record does not exist."""


class DuplicateRecordError(StorageError):
    """Raised when attempting to insert a record with a conflicting unique key."""


class AuditError(ResearchForgeError):
    """Raised when an audit event cannot be durably written."""


class ProvenanceError(ResearchForgeError):
    """Raised when provenance or training-eligibility invariants fail."""
