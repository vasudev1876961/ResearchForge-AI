"""Phase 3 agent exports."""

from researchforge.agents.contracts import (
    AgentDefinition,
    AgentExecutionRecord,
    ExperimentPlanOutput,
    GapHypothesisOutput,
    ObjectiveInterpretation,
    PaperAnalysisOutput,
    PlanValidationReport,
    ProposedHypothesis,
)
from researchforge.agents.plan_validator import (
    interpret_objective_deterministic,
    validate_experiment_plan,
)
from researchforge.agents.prompts import (
    EXPERIMENT_PLANNER_PROMPT,
    GAP_HYPOTHESIS_PROMPT,
    PAPER_ANALYSIS_PROMPT,
    PromptTemplate,
    wrap_untrusted_evidence,
)
from researchforge.agents.runners import (
    ExperimentPlannerAgent,
    GapHypothesisAgent,
    PaperAnalysisAgent,
)

__all__ = [
    "EXPERIMENT_PLANNER_PROMPT",
    "GAP_HYPOTHESIS_PROMPT",
    "PAPER_ANALYSIS_PROMPT",
    "AgentDefinition",
    "AgentExecutionRecord",
    "ExperimentPlanOutput",
    "ExperimentPlannerAgent",
    "GapHypothesisAgent",
    "GapHypothesisOutput",
    "ObjectiveInterpretation",
    "PaperAnalysisAgent",
    "PaperAnalysisOutput",
    "PlanValidationReport",
    "PromptTemplate",
    "ProposedHypothesis",
    "interpret_objective_deterministic",
    "validate_experiment_plan",
    "wrap_untrusted_evidence",
]
