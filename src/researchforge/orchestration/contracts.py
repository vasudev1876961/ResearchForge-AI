"""Research orchestration stages, checkpoints, approvals, and training contracts."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field

from researchforge.agents.contracts import (
    AgentExecutionRecord,
    ExperimentPlanOutput,
    GapHypothesisOutput,
    ObjectiveInterpretation,
    PaperAnalysisOutput,
    PlanValidationReport,
)
from researchforge.core.contracts import ApprovalStatus, ProvenanceCategory, SensitivityLevel
from researchforge.core.models import DomainModel, new_id, utc_now


class ResearchStage(StrEnum):
    """Research-specific workflow stages (distinct from operational WorkflowState)."""

    OBJECTIVE_RECEIVED = "OBJECTIVE_RECEIVED"
    OBJECTIVE_VALIDATED = "OBJECTIVE_VALIDATED"
    SEARCH_PLANNED = "SEARCH_PLANNED"
    LITERATURE_RETRIEVED = "LITERATURE_RETRIEVED"
    EVIDENCE_COLLECTED = "EVIDENCE_COLLECTED"
    PAPERS_ANALYZED = "PAPERS_ANALYZED"
    GAPS_IDENTIFIED = "GAPS_IDENTIFIED"
    HYPOTHESES_PROPOSED = "HYPOTHESES_PROPOSED"
    EXPERIMENT_PLANNED = "EXPERIMENT_PLANNED"
    PLAN_VALIDATED = "PLAN_VALIDATED"
    AWAITING_HUMAN_APPROVAL = "AWAITING_HUMAN_APPROVAL"
    PLAN_APPROVED = "PLAN_APPROVED"
    PLANNING_COMPLETED = "PLANNING_COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"


class WorkflowCheckpoint(DomainModel):
    checkpoint_id: str = Field(default_factory=new_id, min_length=1)
    workflow_id: str
    stage: ResearchStage
    state_json: str
    state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: datetime = Field(default_factory=utc_now)


class ResearchApprovalRecord(DomainModel):
    approval_id: str = Field(default_factory=new_id, min_length=1)
    workflow_id: str
    operation: str = Field(default="experiment_plan_approval")
    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: ApprovalStatus
    decided_by: str = Field(min_length=1)
    rationale: str = Field(default="")
    decided_at: datetime = Field(default_factory=utc_now)


class ResearchWorkflowState(DomainModel):
    workflow_id: str = Field(default_factory=new_id, min_length=1)
    objective: str = Field(min_length=1)
    stage: ResearchStage = ResearchStage.OBJECTIVE_RECEIVED
    provider_name: str = "mock"
    model_id: str = "mock-deterministic-v1"
    is_mock_run: bool = False
    interpretation: ObjectiveInterpretation | None = None
    search_queries: dict[str, str] = Field(default_factory=dict)
    paper_ids: tuple[str, ...] = Field(default=())
    evidence_ids: tuple[str, ...] = Field(default=())
    analyses: tuple[PaperAnalysisOutput, ...] = Field(default=())
    gaps_and_hypotheses: GapHypothesisOutput | None = None
    experiment_plan: ExperimentPlanOutput | None = None
    plan_validation: PlanValidationReport | None = None
    plan_sha256: str | None = None
    completed_stages: tuple[str, ...] = Field(default=())
    token_usage_summary: dict[str, Any] = Field(default_factory=dict)
    agent_records: tuple[AgentExecutionRecord, ...] = Field(default=())
    error: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


# --- Future Training Contracts (WP3.38, WP3.39, WP3.40; NO training in Phase 3) ---


class RouterDecisionRecord(DomainModel):
    record_id: str = Field(default_factory=new_id, min_length=1)
    workflow_id: str
    domain: str
    stage: ResearchStage
    selected_agent: str
    selected_provider: str
    candidates: tuple[str, ...] = Field(default=())
    succeeded: bool
    latency_ms: float = Field(ge=0.0)
    total_tokens: int = Field(default=0, ge=0)
    provenance: ProvenanceCategory = ProvenanceCategory.SYNTHETIC_DRAFT


class ScientificLLMTrainingExample(DomainModel):
    example_id: str = Field(default_factory=new_id, min_length=1)
    task_type: str = Field(min_length=1)
    prompt_version: str
    model_id: str
    input_text: str
    output_text: str
    human_reviewed: bool = False
    provenance: ProvenanceCategory
    sensitivity: SensitivityLevel = SensitivityLevel.INTERNAL
    license_tag: str | None = None
    training_eligible: bool = False
