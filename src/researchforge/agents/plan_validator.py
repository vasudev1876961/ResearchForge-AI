"""Deterministic experiment plan validator and objective interpreter (WP3.20, WP3.24)."""

from __future__ import annotations

from researchforge.agents.contracts import (
    ExperimentPlanOutput,
    ObjectiveInterpretation,
    PlanValidationReport,
)
from researchforge.core.models import ResourceBudget
from researchforge.literature.query_builder import (
    DOMAIN_ARXIV_CATEGORIES,
    StructuredLiteratureQuery,
)


def interpret_objective_deterministic(raw_objective: str) -> ObjectiveInterpretation:
    """Deterministic baseline objective interpretation without fabricating requirements."""
    text = raw_objective.strip()
    lower = text.lower()
    domain = "general"
    for cand in DOMAIN_ARXIV_CATEGORIES:
        if cand.replace("_", " ") in lower:
            domain = cand
            break
    if domain == "general":
        if any(w in lower for w in ("optimizer", "adamw", "soap", "muon", "convergence")):
            domain = "optimization"
        elif any(w in lower for w in ("classification", "classifier", "tabular", "random forest")):
            domain = "machine_learning"
        elif any(w in lower for w in ("convnext", "image", "vision", "emotion")):
            domain = "computer_vision"
        elif any(w in lower for w in ("retrieval", "embedding", "bm25", "language model")):
            domain = "nlp"

    ambiguities = list(StructuredLiteratureQuery(raw_text=text).ambiguous_terms_detected)
    methods = tuple(
        m
        for m in (
            "logistic regression",
            "random forest",
            "gradient boosting",
            "mlp",
            "adamw",
            "soap",
            "muon",
            "convnext",
        )
        if m in lower
    )
    metrics = tuple(
        m
        for m in (
            "calibration",
            "brier",
            "ece",
            "roc-auc",
            "f1",
            "accuracy",
            "runtime",
            "convergence",
        )
        if m in lower
    )
    return ObjectiveInterpretation(
        raw_objective=text,
        domain=domain,
        target_task="comparative_experiment" if "compar" in lower else "investigation",
        candidate_methods=methods,
        evaluation_metrics=metrics,
        ambiguities=tuple(ambiguities),
        clarification_needed=len(text.split()) < 6,
        is_mock=False,
    )


def validate_experiment_plan(
    plan: ExperimentPlanOutput,
    *,
    budget: ResourceBudget,
    has_gpu: bool = False,
) -> PlanValidationReport:
    """Deterministically validate structural, methodological, and resource invariants."""
    critical: list[str] = []
    warnings: list[str] = []
    suggestions: list[str] = []

    if not plan.baselines:
        critical.append("Experiment plan must include at least one baseline method.")
        suggestions.append("Add a simple deterministic or standard reference baseline.")
    if not plan.proposed_methods:
        critical.append("Experiment plan must specify at least one proposed/treatment method.")
    if not plan.metrics:
        critical.append("Experiment plan must specify at least one evaluation metric.")
    if not plan.statistical_tests:
        warnings.append("No statistical significance/uncertainty test specified.")
        suggestions.append("Include paired t-test/Wilcoxon and bootstrap 95% CI.")
    if len(plan.seeds) < 3:
        warnings.append(f"Only {len(plan.seeds)} random seed(s) specified; recommend >= 3.")
    split_lower = plan.split_strategy.lower()
    if "test" not in split_lower or "train" not in split_lower:
        critical.append("split_strategy must clearly separate train and held-out test sets.")
    if "val" not in split_lower and "cv" not in split_lower and "cross" not in split_lower:
        warnings.append("No validation or cross-validation split noted for tuning/early stopping.")
    if plan.estimated_ram_mb > budget.max_memory_mb:
        critical.append(
            f"Estimated RAM ({plan.estimated_ram_mb} MB) exceeds "
            f"budget ({budget.max_memory_mb} MB)."
        )
    if plan.estimated_wall_seconds > budget.max_wall_seconds:
        critical.append(
            f"Estimated wall time ({plan.estimated_wall_seconds}s) exceeds budget "
            f"({budget.max_wall_seconds}s)."
        )
    if plan.requires_gpu and not has_gpu:
        critical.append("Plan requires GPU, but no local CUDA GPU is available on this host.")
        suggestions.append("Select a CPU-feasible model/dataset or configure a remote GPU backend.")
    if "repro_manifest.json" not in plan.expected_artifacts:
        warnings.append("repro_manifest.json missing from expected_artifacts.")

    return PlanValidationReport(
        valid=len(critical) == 0,
        critical_issues=tuple(critical),
        warnings=tuple(warnings),
        suggested_corrections=tuple(suggestions),
        requires_human_approval=True,
    )
