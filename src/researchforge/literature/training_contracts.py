"""Future training-data contracts for embeddings & scientific verifier (WP2.26).

Contract definitions ONLY. No relevance labels are fabricated and no models are
trained during Phase 2.
"""

from __future__ import annotations

from pydantic import Field

from researchforge.core.contracts import ProvenanceCategory, VerificationOutcome
from researchforge.core.models import DomainModel, new_id


class QueryDocumentRelevance(DomainModel):
    judgment_id: str = Field(default_factory=new_id, min_length=1)
    query: str = Field(min_length=1)
    paper_id: str = Field(min_length=1)
    relevance_grade: int = Field(ge=0, le=3)
    provenance: ProvenanceCategory
    annotator: str = Field(min_length=1)


class QueryPassageRelevance(DomainModel):
    judgment_id: str = Field(default_factory=new_id, min_length=1)
    query: str = Field(min_length=1)
    chunk_id: str = Field(min_length=1)
    is_positive: bool
    is_hard_negative: bool = False
    provenance: ProvenanceCategory
    annotator: str = Field(min_length=1)


class ClaimEvidenceTrainingExample(DomainModel):
    example_id: str = Field(default_factory=new_id, min_length=1)
    claim_text: str = Field(min_length=1)
    evidence_chunk_id: str | None = None
    evidence_text: str | None = None
    label: VerificationOutcome
    provenance: ProvenanceCategory
    source_license: str | None = None
