"""Unit tests for core config, domain models, workflow lifecycle, events, and logging."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

import pytest
from pydantic import ValidationError as PydanticValidationError

from researchforge.core.config import load_config
from researchforge.core.contracts import (
    EpistemicStatus,
    ModelLineage,
    ProvenanceCategory,
    SensitivityLevel,
    TrainingEligibility,
    VerificationOutcome,
    WorkflowState,
)
from researchforge.core.errors import (
    ConfigurationError,
    WorkflowTransitionError,
)
from researchforge.core.events import DomainEvent, EventBus
from researchforge.core.logging import AuditLogWriter, configure_logging
from researchforge.core.models import (
    ApprovalDecision,
    ApprovalStatus,
    AuditEvent,
    EvidenceReference,
    ExperimentPlan,
    ExperimentRun,
    ModelReference,
    ProvenanceRecord,
    ResearchObjective,
    ResearchProject,
    ResearchWorkflow,
    ResourceBudget,
    ScientificClaim,
    VerificationResult,
    is_valid_uuid,
)
from researchforge.core.provenance import apply_eligibility_decision, evaluate_training_eligibility
from researchforge.core.workflow import (
    ALLOWED_TRANSITIONS,
    can_transition,
    is_terminal_state,
    transition_workflow,
    validate_transition,
)

pytestmark = pytest.mark.unit


def test_config_precedence(tmp_path: Path) -> None:
    toml_file = tmp_path / "cfg.toml"
    toml_file.write_text('log_level = "WARNING"\n[budgets]\nmax_steps = 10\n', encoding="utf-8")

    cfg_file = load_config(config_file=toml_file, environ={})
    assert cfg_file.log_level == "WARNING"
    assert cfg_file.budgets.max_steps == 10

    cfg_env = load_config(
        config_file=toml_file,
        environ={"RF_LOG_LEVEL": "ERROR", "RF_DATA_DIR": str(tmp_path / "d")},
    )
    assert cfg_env.log_level == "ERROR"
    assert cfg_env.paths.data_dir == (tmp_path / "d").resolve()
    assert cfg_env.paths.artifact_dir == (tmp_path / "d" / "artifacts").resolve()

    cfg_override = load_config(
        config_file=toml_file,
        environ={"RF_LOG_LEVEL": "ERROR"},
        overrides={"log_level": "DEBUG"},
    )
    assert cfg_override.log_level == "DEBUG"


def test_config_rejects_invalid_and_untrusted(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError):
        load_config(config_file=tmp_path / "missing.toml", environ={})

    bad = tmp_path / "bad.toml"
    bad.write_text("not valid = [toml", encoding="utf-8")
    with pytest.raises(ConfigurationError):
        load_config(config_file=bad, environ={})

    with pytest.raises(ConfigurationError):
        load_config(overrides={"allow_untrusted_execution": True}, environ={})

    with pytest.raises(ConfigurationError):
        load_config(overrides={"budgets": {"max_steps": 0}}, environ={})

    with pytest.raises(ConfigurationError):
        load_config(overrides={"paths": {"data_dir": "C:relative"}}, environ={})


def test_domain_models_round_trip_and_validation() -> None:
    proj = ResearchProject(name="Test Study", domain="optimization", tags=("ml",))
    reloaded = ResearchProject.model_validate_json(proj.model_dump_json())
    assert reloaded == proj
    assert is_valid_uuid(proj.project_id)
    assert not is_valid_uuid("not-a-uuid")

    obj = ResearchObjective(project_id=proj.project_id, statement="Compare optimizers fairly.")
    assert obj.project_id == proj.project_id

    plan = ExperimentPlan(
        workflow_id="wf-1",
        title="Calibration study",
        hypothesis_statement="Platt improves Brier score.",
        metrics=("brier", "ece"),
    )
    run = ExperimentRun(plan_id=plan.plan_id, seed=42)
    assert run.seed == 42

    model = ModelReference(
        model_id="rf-router-v1",
        role="router",
        lineage=ModelLineage.CUSTOM_TRAINED,
        version="1.0.0",
    )
    assert model.lineage == ModelLineage.CUSTOM_TRAINED

    with pytest.raises(PydanticValidationError):
        ResearchProject(name="Bad", schema_version="v1")

    with pytest.raises(PydanticValidationError):
        ResearchProject(name="Naive", created_at=datetime(2026, 1, 1))

    with pytest.raises(PydanticValidationError):
        ApprovalDecision(
            approval_id="a1",
            status=ApprovalStatus.PENDING,
            decided_by="alice",
        )


def test_epistemic_claim_and_verification_rules() -> None:
    with pytest.raises(PydanticValidationError):
        ScientificClaim(
            statement="Observed 0.91 AUC",
            epistemic_status=EpistemicStatus.OBSERVED,
        )

    ev = EvidenceReference(source_kind="artifact", source_id="art-1", artifact_sha256="a" * 64)
    claim = ScientificClaim(
        statement="Observed 0.91 AUC",
        epistemic_status=EpistemicStatus.OBSERVED,
        evidence_refs=(ev,),
    )
    assert claim.epistemic_status == EpistemicStatus.OBSERVED

    # Suggestions and hypotheses may exist without evidence_refs.
    hyp = ScientificClaim(
        statement="SOAP converges faster.", epistemic_status=EpistemicStatus.HYPOTHESIS
    )
    assert hyp.evidence_refs == ()

    with pytest.raises(PydanticValidationError):
        VerificationResult(
            claim_id=claim.claim_id,
            outcome=VerificationOutcome.INSUFFICIENT_EVIDENCE,
            resulting_status=EpistemicStatus.VERIFIED_CONCLUSION,
            method="rule",
            rationale="invalid",
        )

    with pytest.raises(PydanticValidationError):
        VerificationResult(
            claim_id=claim.claim_id,
            outcome=VerificationOutcome.CONTRADICTED,
            resulting_status=EpistemicStatus.UNVERIFIED,
            method="rule",
            rationale="invalid",
        )


def test_workflow_all_allowed_and_prohibited_transitions() -> None:
    for src in WorkflowState:
        for dst in WorkflowState:
            expected = dst in ALLOWED_TRANSITIONS[src]
            assert can_transition(src, dst) is expected
            if expected:
                validate_transition(src, dst)
            else:
                with pytest.raises(WorkflowTransitionError):
                    validate_transition(src, dst)

    wf = ResearchWorkflow(project_id="p1", objective_statement="Study", budget=ResourceBudget())
    assert not is_terminal_state(wf.state)
    wf, tr1 = transition_workflow(wf, WorkflowState.PLANNING, reason="Start planning")
    assert tr1.from_state == WorkflowState.CREATED
    wf, _ = transition_workflow(wf, WorkflowState.FAILED, reason="Boom", failure_detail="OOM")
    assert is_terminal_state(wf.state)
    assert wf.failure_reason == "OOM"

    with pytest.raises(WorkflowTransitionError):
        transition_workflow(wf, WorkflowState.RUNNING, reason="Try reopen")

    with pytest.raises(WorkflowTransitionError):
        transition_workflow(
            ResearchWorkflow(project_id="p1", objective_statement="Study"),
            WorkflowState.PLANNING,
            reason="   ",
        )


def test_provenance_eligibility_policy() -> None:
    # Unverified human record -> PENDING_REVIEW (category alone never grants eligibility)
    r1 = ProvenanceRecord(
        source_id="s1",
        source_type="review",
        category=ProvenanceCategory.HUMAN_VERIFIED,
        data_origin="reviewer",
    )
    elig, _ = evaluate_training_eligibility(r1)
    assert elig == TrainingEligibility.PENDING_REVIEW

    # Verified human record with method -> ELIGIBLE
    r2 = r1.model_copy(update={"is_verified": True, "verification_method": "double_review"})
    r2 = apply_eligibility_decision(r2)
    assert r2.training_eligibility == TrainingEligibility.ELIGIBLE

    # Authoritative source without license -> PENDING_REVIEW
    r3 = ProvenanceRecord(
        source_id="s3",
        source_type="paper",
        category=ProvenanceCategory.AUTHORITATIVE_SOURCE,
        is_verified=True,
        verification_method="crossref",
        data_origin="openalex",
    )
    assert evaluate_training_eligibility(r3)[0] == TrainingEligibility.PENDING_REVIEW

    # Confidential -> INELIGIBLE
    r4 = r2.model_copy(update={"sensitivity": SensitivityLevel.CONFIDENTIAL})
    assert evaluate_training_eligibility(r4)[0] == TrainingEligibility.INELIGIBLE

    # Restricted without flag -> PENDING_REVIEW; with flag -> ELIGIBLE
    r5 = r2.model_copy(update={"sensitivity": SensitivityLevel.RESTRICTED})
    assert evaluate_training_eligibility(r5)[0] == TrainingEligibility.PENDING_REVIEW
    assert (
        evaluate_training_eligibility(r5, allow_restricted=True)[0] == TrainingEligibility.ELIGIBLE
    )


def test_event_bus_and_error_handling() -> None:
    bus = EventBus()
    received: list[str] = []

    def ok_handler(evt: DomainEvent) -> None:
        received.append(evt.event_type)

    def bad_handler(_evt: DomainEvent) -> None:
        raise RuntimeError("boom")

    bus.subscribe("workflow.created", ok_handler)
    bus.subscribe("workflow.created", bad_handler)
    bus.subscribe("*", ok_handler)

    failures = bus.publish(DomainEvent(event_type="workflow.created", payload={"id": "1"}))
    assert received == ["workflow.created", "workflow.created"]
    assert len(failures) == 1
    assert failures[0].error_type == "RuntimeError"

    assert bus.unsubscribe("workflow.created", bad_handler) is True
    assert bus.unsubscribe("workflow.created", bad_handler) is False
    assert bus.unsubscribe("*", ok_handler) is True

    strict_bus = EventBus(raise_on_error=True)
    strict_bus.subscribe("x", bad_handler)
    with pytest.raises(RuntimeError, match="boom"):
        strict_bus.publish(DomainEvent(event_type="x"))


def test_structured_logging_and_audit_writer(tmp_path: Path) -> None:
    log_file = tmp_path / "app.jsonl"
    logger = configure_logging(log_path=log_file, level="INFO", logger_name="rf_test_logger")
    logger.info(
        "Token sk-1234567890abcdefghijklmnop leaked",
        extra={"event_type": "test", "details": {"api_key": "secretvalue123"}},
    )
    for h in logger.handlers:
        h.flush()
    parsed = json.loads(log_file.read_text(encoding="utf-8").strip())
    assert "sk-123456" not in parsed["message"]
    assert parsed["details"]["api_key"] == "[REDACTED]"
    for h in list(logger.handlers):
        h.close()
        logger.removeHandler(h)

    audit_path = tmp_path / "audit.jsonl"
    writer = AuditLogWriter(audit_path)
    evt = AuditEvent(
        event_type="project.created",
        actor="tester",
        action="create",
        outcome="success",
        details={"token": "ghp_1234567890123456789012345"},
    )
    writer.write(evt)
    read_back = writer.read_all()
    assert len(read_back) == 1
    assert read_back[0].details["token"] == "[REDACTED]"
    logging.shutdown()
