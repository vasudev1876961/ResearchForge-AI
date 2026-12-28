"""Base agent contracts & Phase 3 structured output schemas (WP3.18-WP3.25)."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from pydantic import Field

from researchforge.core.contracts import EpistemicStatus
from researchforge.core.models import DomainModel, new_id, utc_now


class AgentDefinition(DomainModel):
    agent_id: str = Field(min_length=1, max_length=80)
    version: str = Field(default="1.0.0")
    responsibility: str = Field(min_length=1, max_length=500)
    allowed_tools: tuple[str, ...] = Field(default=())
    allowed_providers: tuple[str, ...] = Field(default=("mock",))
    max_iterations: int = Field(default=3, ge=1, le=10)
    max_repair_attempts: int = Field(default=2, ge=0, le=5)


class ObjectiveInterpretation(DomainModel):
    raw_objective: str = Field(min_length=1)
    domain: str = Field(default="general")
    target_task: str = Field(default="unspecified")
    candidate_methods: tuple[str, ...] = Field(default=())
    candidate_datasets: tuple[str, ...] = Field(default=())
    evaluation_metrics: tuple[str, ...] = Field(default=())
    constraints: tuple[str, ...] = Field(default=())
    ambiguities: tuple[str, ...] = Field(default=())
    clarification_needed: bool = False
    is_mock: bool = False


class PaperAnalysisOutput(DomainModel):
    paper_id: str = Field(min_length=1)
    analysis_scope: str = Field(pattern=r"^(abstract_only|full_text|metadata_only)$")
    research_problem: str = Field(min_length=1)
    methodology: str = Field(default="")
    algorithms: tuple[str, ...] = Field(default=())
    datasets: tuple[str, ...] = Field(default=())
    metrics: tuple[str, ...] = Field(default=())
    reported_findings: tuple[str, ...] = Field(default=())
    reported_limitations: tuple[str, ...] = Field(default=())
    evidence_ids: tuple[str, ...] = Field(default=())
    uncertainty_notes: tuple[str, ...] = Field(default=())
    epistemic_status: EpistemicStatus = EpistemicStatus.SUGGESTION


class ProposedHypothesis(DomainModel):
    hypothesis_id: str = Field(default_factory=new_id, min_length=1)
    statement: str = Field(min_length=5)
    null_hypothesis: str | None = None
    independent_variables: tuple[str, ...] = Field(default=())
    dependent_variables: tuple[str, ...] = Field(default=())
    control_variables: tuple[str, ...] = Field(default=())
    confounders: tuple[str, ...] = Field(default=())
    supporting_evidence_ids: tuple[str, ...] = Field(default=())
    feasibility: str = Field(default="medium", pattern=r"^(low|medium|high)$")
    epistemic_status: EpistemicStatus = EpistemicStatus.HYPOTHESIS


class GapHypothesisOutput(DomainModel):
    documented_limitations: tuple[str, ...] = Field(default=())
    inferred_gaps: tuple[str, ...] = Field(default=())
    hypotheses: tuple[ProposedHypothesis, ...] = Field(default=())
    alternative_explanations: tuple[str, ...] = Field(default=())
    novelty_disclaimer: str = Field(
        default=(
            "Limited literature retrieval cannot establish universal novelty; "
            "gaps are provisional pending exhaustive review."
        )
    )
    epistemic_status: EpistemicStatus = EpistemicStatus.HYPOTHESIS


class ExperimentPlanOutput(DomainModel):
    title: str = Field(min_length=1)
    objective: str = Field(min_length=1)
    hypothesis_ids: tuple[str, ...] = Field(default=())
    baselines: tuple[str, ...] = Field(default=())
    proposed_methods: tuple[str, ...] = Field(default=())
    dataset_requirements: tuple[str, ...] = Field(default=())
    split_strategy: str = Field(min_length=1)
    metrics: tuple[str, ...] = Field(default=())
    statistical_tests: tuple[str, ...] = Field(default=())
    seeds: tuple[int, ...] = Field(default=(42, 43, 44))
    ablations: tuple[str, ...] = Field(default=())
    estimated_ram_mb: int = Field(default=1024, ge=64)
    estimated_wall_seconds: int = Field(default=300, ge=1)
    requires_gpu: bool = False
    expected_artifacts: tuple[str, ...] = Field(default=("metrics.parquet", "repro_manifest.json"))
    risks_and_assumptions: tuple[str, ...] = Field(default=())
    epistemic_status: EpistemicStatus = EpistemicStatus.PREDICTED


class PlanValidationReport(DomainModel):
    valid: bool
    critical_issues: tuple[str, ...] = Field(default=())
    warnings: tuple[str, ...] = Field(default=())
    suggested_corrections: tuple[str, ...] = Field(default=())
    requires_human_approval: bool = True
    disclaimer: str = Field(
        default="Structural validation does not guarantee scientific optimality."
    )


class AgentExecutionRecord(DomainModel):
    record_id: str = Field(default_factory=new_id, min_length=1)
    workflow_id: str
    agent_id: str
    prompt_id: str
    prompt_version: str
    prompt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    provider: str
    model_id: str
    is_mock: bool = False
    succeeded: bool
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    latency_ms: float = Field(default=0.0, ge=0.0)
    attempts: int = Field(default=1, ge=1)
    error: str | None = None
    occurred_at: datetime = Field(default_factory=utc_now)


# --- Future Agent Protocols (Contracts ONLY; NOT implemented in Phase 3) ---


class FutureCodeDraftAgentProtocol(Protocol):
    def draft(self, plan: ExperimentPlanOutput) -> str: ...


class FutureCodeReviewAgentProtocol(Protocol):
    def review(self, code: str) -> PlanValidationReport: ...


class FutureDebugRepairAgentProtocol(Protocol):
    def propose_repair(self, code: str, traceback: str) -> str: ...


class FutureReportNarrativeAgentProtocol(Protocol):
    def draft_narrative(self, verified_claims: tuple[str, ...]) -> str: ...
