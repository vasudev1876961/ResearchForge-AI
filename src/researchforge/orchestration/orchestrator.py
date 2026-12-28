"""Bounded deterministic multi-agent research orchestrator (WP3.28-WP3.32)."""

from __future__ import annotations

from researchforge.agents.contracts import AgentExecutionRecord, PaperAnalysisOutput
from researchforge.agents.plan_validator import (
    interpret_objective_deterministic,
    validate_experiment_plan,
)
from researchforge.agents.runners import (
    ExperimentPlannerAgent,
    GapHypothesisAgent,
    PaperAnalysisAgent,
)
from researchforge.core.contracts import ApprovalStatus
from researchforge.core.errors import ResearchForgeError, StorageError
from researchforge.core.models import ResourceBudget, utc_now
from researchforge.literature.query_builder import StructuredLiteratureQuery
from researchforge.llm.accounting import BudgetTracker, LLMBudgetLimits
from researchforge.llm.contracts import LLMErrorCategory, LLMProvider, LLMProviderError
from researchforge.orchestration.contracts import (
    ResearchApprovalRecord,
    ResearchStage,
    ResearchWorkflowState,
)
from researchforge.orchestration.storage import OrchestrationStore, sha256_text


class ResearchOrchestrator:
    """Executes the bounded Phase 3 planning pipeline with checkpoints & HITL gates."""

    def __init__(
        self,
        *,
        store: OrchestrationStore,
        provider: LLMProvider,
        model_id: str,
        llm_limits: LLMBudgetLimits | None = None,
        resource_budget: ResourceBudget | None = None,
        has_gpu: bool = False,
    ) -> None:
        self._store = store
        self._provider = provider
        self._model_id = model_id
        self._llm_limits = llm_limits or LLMBudgetLimits()
        self._resource_budget = resource_budget or ResourceBudget()
        self._has_gpu = has_gpu
        self._paper_agent = PaperAnalysisAgent()
        self._gap_agent = GapHypothesisAgent()
        self._planner_agent = ExperimentPlannerAgent()

    def create_workflow(self, objective: str) -> ResearchWorkflowState:
        state = ResearchWorkflowState(
            objective=objective.strip(),
            stage=ResearchStage.OBJECTIVE_RECEIVED,
            provider_name=self._provider.name,
            model_id=self._model_id,
            is_mock_run=self._provider.is_mock,
            completed_stages=(str(ResearchStage.OBJECTIVE_RECEIVED),),
        )
        self._store.save_workflow(state, detail="Workflow created")
        self._store.save_checkpoint(state)
        return state

    def run_planning(
        self,
        workflow_id: str,
        *,
        evidence_items: list[tuple[str, str, str]],
        analysis_scope: str = "abstract_only",
        resume_from_checkpoint: bool = False,
    ) -> ResearchWorkflowState:
        """Run bounded planning stages up to AWAITING_HUMAN_APPROVAL.

        `evidence_items`: list of `(paper_id, evidence_id, text)`.
        """
        state = (
            self._store.load_latest_checkpoint(workflow_id)
            if resume_from_checkpoint
            else self._store.get_workflow(workflow_id)
        )
        if state.stage in {
            ResearchStage.CANCELLED,
            ResearchStage.PLANNING_COMPLETED,
            ResearchStage.PLAN_APPROVED,
        }:
            return state

        tracker = BudgetTracker(limits=self._llm_limits)
        records: list[AgentExecutionRecord] = list(state.agent_records)
        completed: list[str] = list(state.completed_stages)

        def _commit(next_state: ResearchWorkflowState, detail: str) -> ResearchWorkflowState:
            updated = next_state.model_copy(
                update={
                    "updated_at": utc_now(),
                    "token_usage_summary": tracker.summary(),
                    "agent_records": tuple(records),
                }
            )
            self._store.save_workflow(updated, detail=detail)
            self._store.save_checkpoint(updated)
            return updated

        try:
            # 1. Objective interpretation
            if str(ResearchStage.OBJECTIVE_VALIDATED) not in completed:
                interp = interpret_objective_deterministic(state.objective)
                completed.append(str(ResearchStage.OBJECTIVE_VALIDATED))
                state = _commit(
                    state.model_copy(
                        update={
                            "stage": ResearchStage.OBJECTIVE_VALIDATED,
                            "interpretation": interp,
                            "completed_stages": tuple(completed),
                        }
                    ),
                    "Objective interpreted deterministically",
                )

            # 2. Structured query planning
            if str(ResearchStage.SEARCH_PLANNED) not in completed:
                domain = state.interpretation.domain if state.interpretation else None
                sq = StructuredLiteratureQuery(raw_text=state.objective, domain=domain)
                queries = {
                    "arxiv": sq.to_arxiv_query(),
                    "openalex": sq.to_openalex_query(),
                    "crossref": sq.to_crossref_query(),
                }
                completed.append(str(ResearchStage.SEARCH_PLANNED))
                state = _commit(
                    state.model_copy(
                        update={
                            "stage": ResearchStage.SEARCH_PLANNED,
                            "search_queries": queries,
                            "completed_stages": tuple(completed),
                        }
                    ),
                    "Structured domain-aware queries built",
                )

            # 3. Record retrieved evidence ids
            valid_ev_ids = {ev_id for _, ev_id, _ in evidence_items}
            if str(ResearchStage.EVIDENCE_COLLECTED) not in completed:
                paper_ids = tuple(dict.fromkeys(pid for pid, _, _ in evidence_items))
                completed.extend(
                    [str(ResearchStage.LITERATURE_RETRIEVED), str(ResearchStage.EVIDENCE_COLLECTED)]
                )
                state = _commit(
                    state.model_copy(
                        update={
                            "stage": ResearchStage.EVIDENCE_COLLECTED,
                            "paper_ids": paper_ids,
                            "evidence_ids": tuple(sorted(valid_ev_ids)),
                            "completed_stages": tuple(completed),
                        }
                    ),
                    f"Collected {len(evidence_items)} evidence item(s)",
                )

            # 4. Paper Analysis Agent
            analyses: list[PaperAnalysisOutput] = list(state.analyses)
            if str(ResearchStage.PAPERS_ANALYZED) not in completed:
                for pid, ev_id, text in evidence_items:
                    out, rec = self._paper_agent.run(
                        workflow_id=state.workflow_id,
                        objective=state.objective,
                        paper_id=pid,
                        evidence_text=text,
                        valid_evidence_ids={ev_id},
                        analysis_scope=analysis_scope,
                        provider=self._provider,
                        model_id=self._model_id,
                        budget=tracker,
                    )
                    analyses.append(out)
                    records.append(rec)
                    self._store.save_agent_record(rec)
                completed.append(str(ResearchStage.PAPERS_ANALYZED))
                state = _commit(
                    state.model_copy(
                        update={
                            "stage": ResearchStage.PAPERS_ANALYZED,
                            "analyses": tuple(analyses),
                            "completed_stages": tuple(completed),
                        }
                    ),
                    f"Analyzed {len(analyses)} paper(s)",
                )

            # 5. Gap & Hypothesis Agent
            gaps = state.gaps_and_hypotheses
            if str(ResearchStage.HYPOTHESES_PROPOSED) not in completed:
                gaps, rec = self._gap_agent.run(
                    workflow_id=state.workflow_id,
                    objective=state.objective,
                    analyses=analyses,
                    valid_evidence_ids=valid_ev_ids,
                    constraints=self._resource_budget.model_dump_json(),
                    provider=self._provider,
                    model_id=self._model_id,
                    budget=tracker,
                )
                records.append(rec)
                self._store.save_agent_record(rec)
                completed.extend(
                    [str(ResearchStage.GAPS_IDENTIFIED), str(ResearchStage.HYPOTHESES_PROPOSED)]
                )
                state = _commit(
                    state.model_copy(
                        update={
                            "stage": ResearchStage.HYPOTHESES_PROPOSED,
                            "gaps_and_hypotheses": gaps,
                            "completed_stages": tuple(completed),
                        }
                    ),
                    f"Proposed {len(gaps.hypotheses)} testable hypothesis/es",
                )

            # 6. Experiment Planner Agent
            plan = state.experiment_plan
            if str(ResearchStage.EXPERIMENT_PLANNED) not in completed and gaps is not None:
                plan, rec = self._planner_agent.run(
                    workflow_id=state.workflow_id,
                    objective=state.objective,
                    gaps=gaps,
                    resource_budget=self._resource_budget,
                    provider=self._provider,
                    model_id=self._model_id,
                    budget=tracker,
                )
                records.append(rec)
                self._store.save_agent_record(rec)
                completed.append(str(ResearchStage.EXPERIMENT_PLANNED))
                state = _commit(
                    state.model_copy(
                        update={
                            "stage": ResearchStage.EXPERIMENT_PLANNED,
                            "experiment_plan": plan,
                            "plan_sha256": sha256_text(plan.model_dump_json()),
                            "completed_stages": tuple(completed),
                        }
                    ),
                    "Experiment plan drafted",
                )

            # 7. Deterministic plan validation
            if str(ResearchStage.PLAN_VALIDATED) not in completed and plan is not None:
                report = validate_experiment_plan(
                    plan, budget=self._resource_budget, has_gpu=self._has_gpu
                )
                completed.append(str(ResearchStage.PLAN_VALIDATED))
                state = _commit(
                    state.model_copy(
                        update={
                            "stage": ResearchStage.AWAITING_HUMAN_APPROVAL,
                            "plan_validation": report,
                            "completed_stages": tuple(completed),
                        }
                    ),
                    "Plan validated; awaiting human approval",
                )
            return state

        except LLMProviderError as exc:
            term = (
                ResearchStage.BUDGET_EXCEEDED
                if exc.category == LLMErrorCategory.BUDGET_EXCEEDED
                else ResearchStage.FAILED
            )
            return _commit(state.model_copy(update={"stage": term, "error": str(exc)}), str(exc))
        except ResearchForgeError as exc:
            return _commit(
                state.model_copy(update={"stage": ResearchStage.FAILED, "error": str(exc)}),
                str(exc),
            )

    def approve_plan(
        self,
        workflow_id: str,
        *,
        expected_plan_sha256: str,
        decided_by: str,
        rationale: str = "",
    ) -> ResearchWorkflowState:
        """Hash-bound human approval; rejects stale or mismatched plan hashes."""
        state = self._store.get_workflow(workflow_id)
        if state.stage != ResearchStage.AWAITING_HUMAN_APPROVAL:
            raise StorageError(f"Workflow {workflow_id} is not awaiting approval ({state.stage}).")
        if not state.plan_sha256 or state.plan_sha256 != expected_plan_sha256:
            raise StorageError("Approval hash mismatch: plan changed or hash invalid.")
        self._store.save_approval(
            ResearchApprovalRecord(
                workflow_id=workflow_id,
                artifact_sha256=expected_plan_sha256,
                decision=ApprovalStatus.APPROVED,
                decided_by=decided_by,
                rationale=rationale,
            )
        )
        updated = state.model_copy(
            update={
                "stage": ResearchStage.PLANNING_COMPLETED,
                "completed_stages": (
                    *state.completed_stages,
                    str(ResearchStage.PLAN_APPROVED),
                    str(ResearchStage.PLANNING_COMPLETED),
                ),
                "updated_at": utc_now(),
            }
        )
        self._store.save_workflow(updated, detail=f"Plan approved by {decided_by}")
        self._store.save_checkpoint(updated)
        return updated

    def reject_plan(
        self, workflow_id: str, *, decided_by: str, rationale: str = ""
    ) -> ResearchWorkflowState:
        state = self._store.get_workflow(workflow_id)
        self._store.save_approval(
            ResearchApprovalRecord(
                workflow_id=workflow_id,
                artifact_sha256=state.plan_sha256 or sha256_text(state.objective),
                decision=ApprovalStatus.DENIED,
                decided_by=decided_by,
                rationale=rationale,
            )
        )
        updated = state.model_copy(
            update={"stage": ResearchStage.CANCELLED, "error": rationale, "updated_at": utc_now()}
        )
        self._store.save_workflow(updated, detail=f"Plan rejected by {decided_by}")
        return updated

    def cancel(
        self, workflow_id: str, *, reason: str = "Cancelled by user"
    ) -> ResearchWorkflowState:
        state = self._store.get_workflow(workflow_id)
        updated = state.model_copy(
            update={"stage": ResearchStage.CANCELLED, "error": reason, "updated_at": utc_now()}
        )
        self._store.save_workflow(updated, detail=reason)
        return updated
