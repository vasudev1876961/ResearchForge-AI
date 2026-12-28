"""CodeDraftAgent, CodeReviewAgent, and bounded revision loop (WP4.9-WP4.11)."""

from __future__ import annotations

import json

from researchforge.agents.contracts import ExperimentPlanOutput
from researchforge.agents.prompts import PromptTemplate, wrap_untrusted_evidence
from researchforge.codegen.contracts import (
    CodeReviewResult,
    CodeRevision,
    CodeValidationResult,
    GeneratedProject,
)
from researchforge.codegen.static_analysis import validate_generated_project
from researchforge.llm.accounting import BudgetTracker
from researchforge.llm.contracts import ChatMessage, LLMProvider, LLMRequest, MessageRole
from researchforge.llm.structured import generate_structured

CODE_DRAFT_PROMPT = PromptTemplate(
    prompt_id="code_draft",
    version="1.0.0",
    system_prompt=(
        "You are the ResearchForge CodeDraftAgent. Produce a structured GeneratedProject JSON "
        "implementing ONLY the approved experiment plan using allowlisted packages and fixed "
        "random seeds. Separate train/test splits. Do NOT emit shell scripts, network calls, "
        "subprocess calls, pickle, eval/exec, or credential access."
    ),
    user_template="Plan ID: {plan_id}\nApproved Plan:\n{plan_block}\nRevision Notes: {notes}",
)

CODE_REVIEW_PROMPT = PromptTemplate(
    prompt_id="code_review",
    version="1.0.0",
    system_prompt=(
        "You are the ResearchForge CodeReviewAgent. Review the untrusted generated Python "
        "project for scientific correctness, data leakage, seed handling, and unsafe patterns. "
        "Return ONLY valid CodeReviewResult JSON. You CANNOT authorize execution."
    ),
    user_template="Project SHA-256: {sha}\nStatic Findings: {static}\n{code_block}",
)


class CodeDraftAgent:
    """Drafts structured GeneratedProject artifacts (never executes its own code)."""

    def draft(
        self,
        *,
        plan: ExperimentPlanOutput,
        plan_id: str,
        provider: LLMProvider,
        model_id: str,
        budget: BudgetTracker,
        revision_notes: str = "Initial draft",
    ) -> GeneratedProject:
        budget.check_can_request(provider=provider.name, model_id=model_id)
        req = LLMRequest(
            messages=(
                ChatMessage(role=MessageRole.SYSTEM, content=CODE_DRAFT_PROMPT.system_prompt),
                ChatMessage(
                    role=MessageRole.USER,
                    content=CODE_DRAFT_PROMPT.render_user(
                        plan_id=plan_id,
                        plan_block=wrap_untrusted_evidence("approved_plan", plan.model_dump_json()),
                        notes=revision_notes,
                    ),
                ),
            ),
            model_id=model_id,
            response_schema=GeneratedProject.model_json_schema(),
        )
        proj, resps = generate_structured(provider, req, GeneratedProject, max_repair_attempts=2)
        for r in resps:
            budget.record_response(r)
        return proj.model_copy(update={"is_mock_generated": provider.is_mock, "is_trusted": False})


class CodeReviewAgent:
    """Reviews generated projects (findings remain distinct from AST checks)."""

    def review(
        self,
        *,
        project: GeneratedProject,
        validation: CodeValidationResult,
        provider: LLMProvider,
        model_id: str,
        budget: BudgetTracker,
    ) -> CodeReviewResult:
        budget.check_can_request(provider=provider.name, model_id=model_id)
        files_blob = json.dumps([f.model_dump(mode="json") for f in project.files])
        static_blob = json.dumps([f.model_dump(mode="json") for f in validation.findings])
        req = LLMRequest(
            messages=(
                ChatMessage(role=MessageRole.SYSTEM, content=CODE_REVIEW_PROMPT.system_prompt),
                ChatMessage(
                    role=MessageRole.USER,
                    content=CODE_REVIEW_PROMPT.render_user(
                        sha=project.project_sha256,
                        static=static_blob,
                        code_block=wrap_untrusted_evidence("generated_code", files_blob),
                    ),
                ),
            ),
            model_id=model_id,
            response_schema=CodeReviewResult.model_json_schema(),
        )
        rev, resps = generate_structured(provider, req, CodeReviewResult, max_repair_attempts=2)
        for r in resps:
            budget.record_response(r)
        return rev.model_copy(update={"is_mock_review": provider.is_mock})


def run_bounded_revision(
    *,
    plan: ExperimentPlanOutput,
    plan_id: str,
    provider: LLMProvider,
    model_id: str,
    budget: BudgetTracker,
    max_revisions: int = 2,
) -> tuple[GeneratedProject, CodeValidationResult, list[CodeRevision]]:
    """Generate and deterministically revalidate up to `max_revisions` times."""
    drafter = CodeDraftAgent()
    revisions: list[CodeRevision] = []
    notes = "Initial draft"
    project: GeneratedProject | None = None
    validation: CodeValidationResult | None = None

    for rev_num in range(1, max_revisions + 2):
        project = drafter.draft(
            plan=plan,
            plan_id=plan_id,
            provider=provider,
            model_id=model_id,
            budget=budget,
            revision_notes=notes,
        ).model_copy(update={"revision": rev_num})
        validation = validate_generated_project(project)
        revisions.append(
            CodeRevision(
                revision_number=rev_num,
                project_id=project.project_id,
                project_sha256=project.project_sha256,
                reason=notes,
            )
        )
        if not validation.has_blocking_findings:
            break
        notes = "; ".join(f.message for f in validation.findings if f.blocking)[:500]

    assert project is not None and validation is not None
    return project, validation, revisions
