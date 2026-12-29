"""Typed domain contracts for Phase 8 persistent research memory & reproducibility."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field

from researchforge.core.models import DomainModel, new_id, utc_now


class MemoryType(StrEnum):
    WORKING = "WORKING"
    EPISODIC = "EPISODIC"
    SEMANTIC = "SEMANTIC"
    PROCEDURAL = "PROCEDURAL"
    FAILURE = "FAILURE"
    LITERATURE = "LITERATURE"
    DECISION = "DECISION"
    REPRODUCIBILITY = "REPRODUCIBILITY"
    NEGATIVE_RESULT = "NEGATIVE_RESULT"
    PROJECT = "PROJECT"


class MemoryScope(StrEnum):
    WORKFLOW = "WORKFLOW"
    EXPERIMENT = "EXPERIMENT"
    PROJECT = "PROJECT"
    SHARED_COLLECTION = "SHARED_COLLECTION"
    PLATFORM = "PLATFORM"


class MemoryStatus(StrEnum):
    PROPOSED = "PROPOSED"
    VALIDATING = "VALIDATING"
    ACTIVE = "ACTIVE"
    CONFLICTED = "CONFLICTED"
    SUPERSEDED = "SUPERSEDED"
    STALE = "STALE"
    QUARANTINED = "QUARANTINED"
    ARCHIVED = "ARCHIVED"
    TOMBSTONED = "TOMBSTONED"


class MemoryEpistemicLevel(StrEnum):
    INDEPENDENTLY_VERIFIED = "INDEPENDENTLY_VERIFIED"
    EXECUTION_OBSERVED = "EXECUTION_OBSERVED"
    DETERMINISTIC_VERIFIED = "DETERMINISTIC_VERIFIED"
    HUMAN_REVIEWED = "HUMAN_REVIEWED"
    LITERATURE_REPORTED = "LITERATURE_REPORTED"
    SYNTHETIC_FIXTURE = "SYNTHETIC_FIXTURE"
    MOCK_REASONING = "MOCK_REASONING"
    UNVERIFIED_HYPOTHESIS = "UNVERIFIED_HYPOTHESIS"


class MemoryProvenance(DomainModel):
    source_type: str
    source_id: str
    source_version: str = "1.0.0"
    artifact_sha256: str | None = None
    project_id: str = "default"
    epistemic_level: MemoryEpistemicLevel = MemoryEpistemicLevel.EXECUTION_OBSERVED
    is_synthetic: bool = False
    is_mock: bool = False
    human_reviewed: bool = False
    privacy_level: str = "project_private"
    license_tag: str = "internal"
    created_at: datetime = Field(default_factory=utc_now)


class MemoryRecord(DomainModel):
    memory_id: str = Field(default_factory=new_id, min_length=1)
    memory_type: MemoryType
    scope: MemoryScope = MemoryScope.PROJECT
    project_id: str = "default"
    status: MemoryStatus = MemoryStatus.PROPOSED
    title: str = Field(min_length=1, max_length=240)
    content: str = Field(min_length=1)
    dataset_id: str | None = None
    model_id: str | None = None
    failure_signature: str | None = None
    tags: tuple[str, ...] = Field(default=())
    metadata: dict[str, Any] = Field(default_factory=dict)
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    version: int = Field(default=1, ge=1)
    supersedes_id: str | None = None
    provenance: MemoryProvenance
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class MemoryQuery(DomainModel):
    query_id: str = Field(default_factory=new_id, min_length=1)
    query_text: str = ""
    project_id: str = "default"
    allow_platform_scope: bool = True
    allow_cross_project: bool = False
    memory_types: tuple[MemoryType, ...] = Field(default=())
    dataset_id: str | None = None
    model_id: str | None = None
    failure_signature: str | None = None
    include_conflicts: bool = True
    include_negative_results: bool = True
    include_synthetic: bool = False
    limit: int = Field(default=10, ge=1, le=50)
    max_chars: int = Field(default=8000, ge=100, le=50000)


class MemoryRetrievalItem(DomainModel):
    memory_id: str
    memory_type: MemoryType
    title: str
    score: float
    match_reasons: tuple[str, ...] = Field(default=())
    epistemic_level: MemoryEpistemicLevel
    status: MemoryStatus
    is_synthetic: bool = False


class MemoryRetrievalTrace(DomainModel):
    query_id: str
    project_id: str
    total_candidates: int = Field(ge=0)
    returned_count: int = Field(ge=0)
    excluded_cross_project: int = Field(ge=0)
    excluded_synthetic: int = Field(ge=0)
    duration_ms: float = Field(ge=0.0)
    items: tuple[MemoryRetrievalItem, ...] = Field(default=())
    recorded_at: datetime = Field(default_factory=utc_now)


class MemoryConflict(DomainModel):
    conflict_id: str = Field(default_factory=new_id, min_length=1)
    memory_a_id: str
    memory_b_id: str
    same_context: bool
    description: str
    resolved: bool = False
    recorded_at: datetime = Field(default_factory=utc_now)


class MemoryFeedback(DomainModel):
    feedback_id: str = Field(default_factory=new_id, min_length=1)
    memory_id: str
    used: bool
    rejected_reason: str = ""
    outcome_note: str = ""
    recorded_at: datetime = Field(default_factory=utc_now)


class ReproducibilityManifest(DomainModel):
    manifest_id: str = Field(default_factory=new_id, min_length=1)
    source_run_id: str
    dataset_id: str
    model_id: str
    config_sha256: str
    split_sha256: str | None = None
    image_id: str
    predictions_sha256: str | None = None
    reproducibility_level: str = "metric_reproducible"
    limitations: str = ""
    created_at: datetime = Field(default_factory=utc_now)


class ProjectSnapshot(DomainModel):
    snapshot_id: str = Field(default_factory=new_id, min_length=1)
    project_id: str
    memory_count: int = Field(ge=0)
    memory_ids: tuple[str, ...] = Field(default=())
    schema_version: str = "8.0.0"
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: datetime = Field(default_factory=utc_now)
