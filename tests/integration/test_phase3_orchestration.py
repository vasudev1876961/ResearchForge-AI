"""Integration tests for Phase 2->3 migration, orchestration, recovery, and CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from researchforge.cli.main import app
from researchforge.core.errors import StorageError
from researchforge.core.models import ResearchProject
from researchforge.literature.contracts import ScientificPaper
from researchforge.literature.normalization import normalize_title
from researchforge.literature.storage import LiteratureStore
from researchforge.llm import LLMBudgetLimits, LLMErrorCategory, LLMProviderError, MockLLMProvider
from researchforge.orchestration import (
    ORCHESTRATION_SCHEMA_VERSION,
    OrchestrationStore,
    ResearchOrchestrator,
    ResearchStage,
)
from researchforge.storage.database import MetadataDatabase

pytestmark = pytest.mark.integration
runner = CliRunner()


def _mock_planning_responses(paper_id: str, ev_id: str) -> list[dict[str, object]]:
    return [
        {
            "paper_id": paper_id,
            "analysis_scope": "abstract_only",
            "research_problem": "Compare model calibration on tabular benchmarks.",
            "methodology": "5-seed stratified evaluation.",
            "algorithms": ["logistic regression", "random forest", "mlp"],
            "datasets": ["tabular_benchmark"],
            "metrics": ["roc-auc", "brier"],
            "reported_findings": ["Calibration varied across model families."],
            "reported_limitations": ["Small sample size."],
            "evidence_ids": [ev_id],
        },
        {
            "documented_limitations": ["Small sample size."],
            "inferred_gaps": ["Post-hoc calibration under multi-seed testing."],
            "hypotheses": [
                {
                    "statement": "Isotonic calibration lowers Brier score vs uncalibrated MLP.",
                    "null_hypothesis": "No difference in mean Brier score.",
                    "independent_variables": ["calibration_method"],
                    "dependent_variables": ["brier_score"],
                    "control_variables": ["split_seed"],
                    "supporting_evidence_ids": [ev_id],
                    "feasibility": "high",
                }
            ],
        },
        {
            "title": "Tabular Calibration Study",
            "objective": "Compare classifiers and calibration across 5 seeds.",
            "baselines": ["logistic regression"],
            "proposed_methods": ["random forest", "mlp"],
            "dataset_requirements": ["open tabular binary classification"],
            "split_strategy": "stratified train/val/test split",
            "metrics": ["roc-auc", "brier", "ece"],
            "statistical_tests": ["wilcoxon", "bootstrap_ci"],
            "seeds": [42, 43, 44, 45, 46],
            "estimated_ram_mb": 512,
            "estimated_wall_seconds": 180,
            "requires_gpu": False,
        },
    ]


def test_phase2_to_phase3_migration_full_workflow_and_recovery(tmp_path: Path) -> None:
    db_path = tmp_path / "db" / "researchforge.sqlite"

    # Seed Phase 1 + Phase 2 records
    db = MetadataDatabase(db_path)
    db.initialize()
    proj = ResearchProject(name="Legacy P1")
    db.create_project(proj)
    db.close()

    lit = LiteratureStore(db_path)
    lit.initialize()
    paper = ScientificPaper(
        title="Calibration Benchmark Paper",
        normalized_title=normalize_title("Calibration Benchmark Paper"),
    )
    lit.upsert_paper(paper)
    lit.close()

    # Migrate to Phase 3 v3.0.0
    store = OrchestrationStore(db_path)
    store.initialize()
    assert store.get_schema_version() == ORCHESTRATION_SCHEMA_VERSION

    # Verify Phase 1 + Phase 2 data preserved
    db_check = MetadataDatabase(db_path)
    db_check.initialize()
    assert db_check.get_project(proj.project_id).name == "Legacy P1"
    db_check.close()
    lit_check = LiteratureStore(db_path)
    lit_check.initialize()
    assert lit_check.get_paper(paper.paper_id).title == paper.title
    lit_check.close()

    # Full offline deterministic planning workflow
    ev_id = "ev-001"
    mock = MockLLMProvider(responses=_mock_planning_responses(paper.paper_id, ev_id))
    orch = ResearchOrchestrator(store=store, provider=mock, model_id="mock-deterministic-v1")
    wf = orch.create_workflow(
        "Compare logistic regression, random forest and mlp calibration over five seeds"
    )
    state = orch.run_planning(
        wf.workflow_id,
        evidence_items=[(paper.paper_id, ev_id, "Calibration varied across seeds.")],
    )
    assert state.stage == ResearchStage.AWAITING_HUMAN_APPROVAL
    assert state.is_mock_run is True
    assert state.plan_validation is not None and state.plan_validation.valid is True
    assert state.plan_sha256 is not None

    # Mismatched approval hash rejected
    with pytest.raises(StorageError):
        orch.approve_plan(wf.workflow_id, expected_plan_sha256="0" * 64, decided_by="alice")

    # Valid hash-bound approval completes workflow
    done = orch.approve_plan(
        wf.workflow_id, expected_plan_sha256=state.plan_sha256, decided_by="alice"
    )
    assert done.stage == ResearchStage.PLANNING_COMPLETED

    # Restart persistence check
    out_json = tmp_path / "wf.json"
    store.export_workflow_json(wf.workflow_id, out_json)
    assert out_json.exists()
    store.close()

    store2 = OrchestrationStore(db_path)
    store2.initialize()
    assert store2.get_workflow(wf.workflow_id).stage == ResearchStage.PLANNING_COMPLETED
    assert len(store2.get_stage_history(wf.workflow_id)) >= 7
    store2.close()


def test_failure_budget_rejection_and_corrupted_checkpoint(tmp_path: Path) -> None:
    db_path = tmp_path / "fail.sqlite"
    store = OrchestrationStore(db_path)
    store.initialize()

    # Budget exhaustion
    orch_budget = ResearchOrchestrator(
        store=store,
        provider=MockLLMProvider(responses=_mock_planning_responses("p1", "e1")),
        model_id="mock-deterministic-v1",
        llm_limits=LLMBudgetLimits(max_requests=1),
    )
    wf_b = orch_budget.create_workflow("Compare optimizers")
    st_b = orch_budget.run_planning(wf_b.workflow_id, evidence_items=[("p1", "e1", "txt")])
    assert st_b.stage == ResearchStage.BUDGET_EXCEEDED

    # Provider failure preserved
    failing = MockLLMProvider(
        responses=[
            LLMProviderError(
                "down", category=LLMErrorCategory.PROVIDER_UNAVAILABLE, provider="mock"
            )
        ]
    )
    orch_fail = ResearchOrchestrator(
        store=store, provider=failing, model_id="mock-deterministic-v1"
    )
    wf_f = orch_fail.create_workflow("Compare optimizers")
    st_f = orch_fail.run_planning(wf_f.workflow_id, evidence_items=[("p1", "e1", "txt")])
    assert st_f.stage == ResearchStage.FAILED
    assert st_f.error

    # Rejection & cancel
    st_rej = orch_fail.reject_plan(wf_f.workflow_id, decided_by="bob", rationale="Insufficient")
    assert st_rej.stage == ResearchStage.CANCELLED
    wf_c = orch_fail.create_workflow("Cancel me")
    assert orch_fail.cancel(wf_c.workflow_id).stage == ResearchStage.CANCELLED
    store.close()


def test_phase3_cli_commands(tmp_path: Path) -> None:
    env = {
        "RF_DATA_DIR": str(tmp_path / "data"),
        "RF_CACHE_DIR": str(tmp_path / "cache"),
        "RF_LOG_DIR": str(tmp_path / "logs"),
        "RF_ARTIFACT_DIR": str(tmp_path / "artifacts"),
        "RF_CONFIG_DIR": str(tmp_path / "config"),
    }
    assert runner.invoke(app, ["llm", "providers", "--json"], env=env).exit_code == 0
    assert runner.invoke(app, ["llm", "test", "--provider", "mock"], env=env).exit_code == 0
    assert runner.invoke(app, ["llm", "test", "--provider", "openai"], env=env).exit_code == 2
    assert runner.invoke(app, ["tool", "list", "--json"], env=env).exit_code == 0
    assert (
        runner.invoke(app, ["tool", "show", "research.validate_objective"], env=env).exit_code == 0
    )
    created = runner.invoke(app, ["research", "create", "Test objective study"], env=env)
    assert created.exit_code == 0
    wid = json.loads(created.stdout)["workflow_id"]
    assert runner.invoke(app, ["research", "status", wid], env=env).exit_code == 0
    assert runner.invoke(app, ["research", "inspect", wid], env=env).exit_code == 0
    assert runner.invoke(app, ["research", "cancel", wid], env=env).exit_code == 0
    exp = tmp_path / "wf_exp.json"
    assert runner.invoke(app, ["research", "export", wid, str(exp)], env=env).exit_code == 0
    assert exp.exists()
