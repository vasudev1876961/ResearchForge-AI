"""Phase 3 production agents: PaperAnalysis, GapHypothesis, ExperimentPlanner (WP3.21-WP3.23)."""

from __future__ import annotations

import json

from researchforge.agents.contracts import (
    AgentDefinition,
    AgentExecutionRecord,
    ExperimentPlanOutput,
    GapHypothesisOutput,
    PaperAnalysisOutput,
)
from researchforge.agents.prompts import (
    EXPERIMENT_PLANNER_PROMPT,
    GAP_HYPOTHESIS_PROMPT,
    PAPER_ANALYSIS_PROMPT,
    wrap_untrusted_evidence,
)
from researchforge.core.models import ResourceBudget
from researchforge.llm.accounting import BudgetTracker
from researchforge.llm.contracts import (
    ChatMessage,
    LLMErrorCategory,
    LLMProvider,
    LLMProviderError,
    LLMRequest,
    MessageRole,
)
from researchforge.llm.structured import generate_structured


class PaperAnalysisAgent:
    definition = AgentDefinition(
        agent_id="paper_analysis",
        responsibility=(
            "Extract structured findings, methods, and limitations grounded in evidence."
        ),
        allowed_tools=("literature.retrieve_local",),
        allowed_providers=("mock", "ollama", "openai_compatible"),
    )

    def run(
        self,
        *,
        workflow_id: str,
        objective: str,
        paper_id: str,
        evidence_text: str,
        valid_evidence_ids: set[str],
        analysis_scope: str,
        provider: LLMProvider,
        model_id: str,
        budget: BudgetTracker,
    ) -> tuple[PaperAnalysisOutput, AgentExecutionRecord]:
        budget.check_can_request(provider=provider.name, model_id=model_id)
        user_msg = PAPER_ANALYSIS_PROMPT.render_user(
            objective=objective,
            paper_id=paper_id,
            scope=analysis_scope,
            valid_ids=json.dumps(sorted(valid_evidence_ids)),
            evidence_block=wrap_untrusted_evidence(paper_id, evidence_text),
        )
        req = LLMRequest(
            messages=(
                ChatMessage(role=MessageRole.SYSTEM, content=PAPER_ANALYSIS_PROMPT.system_prompt),
                ChatMessage(role=MessageRole.USER, content=user_msg),
            ),
            model_id=model_id,
            response_schema=PaperAnalysisOutput.model_json_schema(),
            correlation_id=workflow_id,
        )
        output, responses = generate_structured(
            provider,
            req,
            PaperAnalysisOutput,
            max_repair_attempts=self.definition.max_repair_attempts,
        )
        for r in responses:
            budget.record_response(r)

        # Reject fabricated/nonexistent evidence IDs strictly!
        invalid_refs = set(output.evidence_ids) - valid_evidence_ids
        if invalid_refs:
            raise LLMProviderError(
                f"PaperAnalysisAgent cited nonexistent evidence IDs: {sorted(invalid_refs)}",
                category=LLMErrorCategory.INVALID_RESPONSE,
                provider=provider.name,
            )

        rec = AgentExecutionRecord(
            workflow_id=workflow_id,
            agent_id=self.definition.agent_id,
            prompt_id=PAPER_ANALYSIS_PROMPT.prompt_id,
            prompt_version=PAPER_ANALYSIS_PROMPT.version,
            prompt_sha256=PAPER_ANALYSIS_PROMPT.sha256,
            provider=provider.name,
            model_id=model_id,
            is_mock=provider.is_mock,
            succeeded=True,
            input_tokens=sum(r.usage.input_tokens for r in responses),
            output_tokens=sum(r.usage.output_tokens for r in responses),
            latency_ms=sum(r.latency_ms for r in responses),
            attempts=len(responses),
        )
        return output, rec


class GapHypothesisAgent:
    definition = AgentDefinition(
        agent_id="gap_hypothesis",
        responsibility="Identify provisional research gaps and formulate testable hypotheses.",
        allowed_tools=("literature.retrieve_local",),
        allowed_providers=("mock", "ollama", "openai_compatible"),
    )

    def run(
        self,
        *,
        workflow_id: str,
        objective: str,
        analyses: list[PaperAnalysisOutput],
        valid_evidence_ids: set[str],
        constraints: str,
        provider: LLMProvider,
        model_id: str,
        budget: BudgetTracker,
    ) -> tuple[GapHypothesisOutput, AgentExecutionRecord]:
        budget.check_can_request(provider=provider.name, model_id=model_id)
        analyses_json = json.dumps([a.model_dump(mode="json") for a in analyses])
        user_msg = GAP_HYPOTHESIS_PROMPT.render_user(
            objective=objective,
            constraints=constraints,
            valid_ids=json.dumps(sorted(valid_evidence_ids)),
            analyses_block=wrap_untrusted_evidence("paper_analyses", analyses_json),
        )
        req = LLMRequest(
            messages=(
                ChatMessage(role=MessageRole.SYSTEM, content=GAP_HYPOTHESIS_PROMPT.system_prompt),
                ChatMessage(role=MessageRole.USER, content=user_msg),
            ),
            model_id=model_id,
            response_schema=GapHypothesisOutput.model_json_schema(),
            correlation_id=workflow_id,
        )
        output, responses = generate_structured(
            provider,
            req,
            GapHypothesisOutput,
            max_repair_attempts=self.definition.max_repair_attempts,
        )
        for r in responses:
            budget.record_response(r)

        for hyp in output.hypotheses:
            bad = set(hyp.supporting_evidence_ids) - valid_evidence_ids
            if bad:
                raise LLMProviderError(
                    f"GapHypothesisAgent cited nonexistent evidence IDs: {sorted(bad)}",
                    category=LLMErrorCategory.INVALID_RESPONSE,
                    provider=provider.name,
                )

        rec = AgentExecutionRecord(
            workflow_id=workflow_id,
            agent_id=self.definition.agent_id,
            prompt_id=GAP_HYPOTHESIS_PROMPT.prompt_id,
            prompt_version=GAP_HYPOTHESIS_PROMPT.version,
            prompt_sha256=GAP_HYPOTHESIS_PROMPT.sha256,
            provider=provider.name,
            model_id=model_id,
            is_mock=provider.is_mock,
            succeeded=True,
            input_tokens=sum(r.usage.input_tokens for r in responses),
            output_tokens=sum(r.usage.output_tokens for r in responses),
            latency_ms=sum(r.latency_ms for r in responses),
            attempts=len(responses),
        )
        return output, rec


class ExperimentPlannerAgent:
    definition = AgentDefinition(
        agent_id="experiment_planner",
        responsibility="Generate controlled, reproducible experiment plans within host budgets.",
        allowed_tools=("research.validate_objective",),
        allowed_providers=("mock", "ollama", "openai_compatible"),
    )

    def run(
        self,
        *,
        workflow_id: str,
        objective: str,
        gaps: GapHypothesisOutput,
        resource_budget: ResourceBudget,
        provider: LLMProvider,
        model_id: str,
        budget: BudgetTracker,
    ) -> tuple[ExperimentPlanOutput, AgentExecutionRecord]:
        budget.check_can_request(provider=provider.name, model_id=model_id)
        hyp_json = json.dumps(gaps.model_dump(mode="json"))
        user_msg = EXPERIMENT_PLANNER_PROMPT.render_user(
            objective=objective,
            budget=resource_budget.model_dump_json(),
            hypotheses_block=wrap_untrusted_evidence("hypotheses", hyp_json),
        )
        req = LLMRequest(
            messages=(
                ChatMessage(
                    role=MessageRole.SYSTEM, content=EXPERIMENT_PLANNER_PROMPT.system_prompt
                ),
                ChatMessage(role=MessageRole.USER, content=user_msg),
            ),
            model_id=model_id,
            response_schema=ExperimentPlanOutput.model_json_schema(),
            correlation_id=workflow_id,
        )
        output, responses = generate_structured(
            provider,
            req,
            ExperimentPlanOutput,
            max_repair_attempts=self.definition.max_repair_attempts,
        )
        for r in responses:
            budget.record_response(r)

        rec = AgentExecutionRecord(
            workflow_id=workflow_id,
            agent_id=self.definition.agent_id,
            prompt_id=EXPERIMENT_PLANNER_PROMPT.prompt_id,
            prompt_version=EXPERIMENT_PLANNER_PROMPT.version,
            prompt_sha256=EXPERIMENT_PLANNER_PROMPT.sha256,
            provider=provider.name,
            model_id=model_id,
            is_mock=provider.is_mock,
            succeeded=True,
            input_tokens=sum(r.usage.input_tokens for r in responses),
            output_tokens=sum(r.usage.output_tokens for r in responses),
            latency_ms=sum(r.latency_ms for r in responses),
            attempts=len(responses),
        )
        return output, rec
