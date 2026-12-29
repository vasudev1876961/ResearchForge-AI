"""Typed domain contracts for Phase 10.2.5 annotation workbench & checkpoint import."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import Field

from researchforge.core.models import DomainModel, new_id, utc_now


class AnnotationLabel(StrEnum):
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    IRRELEVANT_DOCUMENT = "IRRELEVANT_DOCUMENT"
    AMBIGUOUS = "AMBIGUOUS"
    NEEDS_EXPERT_REVIEW = "NEEDS_EXPERT_REVIEW"
    SKIP = "SKIP"


class ReviewStatus(StrEnum):
    UNREVIEWED = "UNREVIEWED"
    REVIEWED = "REVIEWED"
    FLAGGED = "FLAGGED"
    EXPERT_REVIEW = "EXPERT_REVIEW"
    SKIPPED = "SKIPPED"


class AdjudicationStatus(StrEnum):
    NOT_REQUIRED = "NOT_REQUIRED"
    PENDING = "PENDING"
    ADJUDICATED = "ADJUDICATED"


class AnnotationRecord(DomainModel):
    annotation_id: str = Field(default_factory=new_id, min_length=1)
    dataset_version: str = "scifact-v2-bm25-full-abstract"
    record_id: str = Field(min_length=1)
    claim_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    claim_text_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_text_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    reviewer_id: str = Field(min_length=1)
    reviewer_type: str = "human"
    original_label_origin: str = "WEAK_NEGATIVE_UNREVIEWED"
    assigned_label: AnnotationLabel
    selected_sentence_ids: list[int] = Field(default_factory=list)
    confidence: int = Field(default=3, ge=1, le=5)
    rationale: str = ""
    notes: str = ""
    review_duration_seconds: float = Field(default=0.0, ge=0.0)
    revision_number: int = Field(default=1, ge=1)
    review_status: ReviewStatus = ReviewStatus.REVIEWED
    adjudication_status: AdjudicationStatus = AdjudicationStatus.NOT_REQUIRED
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class CheckpointImportManifest(DomainModel):
    """Contract for importing externally GPU-trained safetensors checkpoints safely."""

    checkpoint_id: str = Field(min_length=1)
    base_model_id: str = Field(min_length=1)
    architecture: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    dataset_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    label_mapping: dict[str, int]
    file_hashes: dict[str, str]
    trust_remote_code: bool = False
    primary_metric_name: str = "val_macro_f1"
    primary_metric_value: float
