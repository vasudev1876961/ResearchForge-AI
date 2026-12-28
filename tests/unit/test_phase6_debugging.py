"""Unit tests for Phase 6 failure diagnosis, signatures, repair agent & safe patching."""

from __future__ import annotations

from pathlib import Path

import pytest

from researchforge.core.errors import WorkflowTransitionError
from researchforge.debugging import (
    DebugRepairAgent,
    DiagnosisConfidence,
    FailureCategory,
    FailureRecord,
    RepairBudget,
    RepairOutcomeClass,
    RepairPolicyClass,
    RepairStatus,
    apply_patch_in_workspace,
    build_failure_signature,
    collect_failure_evidence,
    diagnose_failure,
    evaluate_diagnosis_benchmark,
    is_repeated_signature,
    permitted_actions_for_category,
    sha256_text,
    validate_repair_proposal,
    validate_repair_transition,
    verify_repair_outcome,
)

pytestmark = pytest.mark.unit


def test_evidence_redaction_and_signature_stability() -> None:
    ev1 = collect_failure_evidence(
        exit_code=1,
        stderr=(
            "api_key=sk-secret12345678901234567890\n"
            'File "C:\\tmp\\run1\\script.py", line 12, in main\n'
            "NameError: name 'x' is not defined"
        ),
    )
    ev2 = collect_failure_evidence(
        exit_code=1,
        stderr=(
            "File \"/mnt/c/other/script.py\", line 99, in main\nNameError: name 'x' is not defined"
        ),
    )
    assert "sk-secret" not in ev1.stderr_excerpt
    s1 = build_failure_signature(FailureCategory.SOURCE_CODE, ev1)
    s2 = build_failure_signature(FailureCategory.SOURCE_CODE, ev2)
    assert s1.signature_sha256 == s2.signature_sha256
    assert is_repeated_signature(s2, [s1], max_repeats=1) is True
    assert is_repeated_signature(s2, [], max_repeats=1) is False


def test_diagnosis_benchmark_abstention_and_security_fail_closed() -> None:
    bench = evaluate_diagnosis_benchmark()
    assert bench["benchmark_type"] == "synthetic_offline_fixtures_only"
    assert bench["total_fixtures"] == 12
    assert bench["category_accuracy"] == 1.0

    # Insufficient evidence abstains cleanly
    empty = FailureRecord(summary="Unexplained silent failure")
    diag_empty = diagnose_failure(empty)
    assert diag_empty.abstained is True
    assert diag_empty.primary_category == FailureCategory.INSUFFICIENT_EVIDENCE
    assert diag_empty.overall_confidence == DiagnosisConfidence.INSUFFICIENT

    # Exit code 137 without explicit OOM confirmation reports MEDIUM confidence + missing evidence
    sigkill = FailureRecord(
        summary="Process stopped",
        evidence=collect_failure_evidence(exit_code=137, stderr=""),
    )
    diag_137 = diagnose_failure(sigkill)
    assert diag_137.primary_category == FailureCategory.EXECUTION_MEMORY
    assert diag_137.overall_confidence == DiagnosisConfidence.MEDIUM
    assert diag_137.candidates[0].missing_evidence

    # Security policy fails closed
    assert permitted_actions_for_category(FailureCategory.SECURITY_POLICY) == ("stop_execution",)
    sec = FailureRecord(
        category=FailureCategory.SECURITY_POLICY,
        summary="Symlink escape blocked by sandbox",
    )
    diag_sec = diagnose_failure(sec)
    assert diag_sec.primary_category == FailureCategory.SECURITY_POLICY
    agent = DebugRepairAgent()
    assert (
        agent.propose_repair(
            failure=sec,
            diagnosis=diag_sec,
            target_file="run.py",
            original_content="x=1\n",
            proposed_content="x=2\n",
        )
        is None
    )


def test_repair_proposal_validation_safe_patch_and_outcomes(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    src = ws / "exp.py"
    orig = "def f():\n    return y\n"
    src.write_text(orig, encoding="utf-8")

    ev = collect_failure_evidence(exit_code=1, stderr="NameError: name 'y' is not defined")
    rec = FailureRecord(category=FailureCategory.SOURCE_CODE, summary="Undefined y", evidence=ev)
    diag = diagnose_failure(rec)
    agent = DebugRepairAgent()
    prop = agent.propose_repair(
        failure=rec,
        diagnosis=diag,
        target_file="exp.py",
        original_content=orig,
        proposed_content="def f():\n    y = 1\n    return y\n",
    )
    assert prop is not None
    assert prop.policy_class == RepairPolicyClass.MECHANICAL_PATCH

    # Apply valid patch
    res = apply_patch_in_workspace(prop, workspace_dir=ws)
    assert res.valid is True
    assert "y = 1" in src.read_text(encoding="utf-8")
    assert "+    y = 1" in res.diff_text

    # Re-applying stale patch rejected
    stale = validate_repair_proposal(prop, workspace_dir=ws)
    assert stale.valid is False
    assert any("Stale patch" in b for b in stale.blocking_issues)

    # Blocked path rejected (platform code)
    bad_path = prop.model_copy(update={"target_file": "src/researchforge/core/config.py"})
    assert validate_repair_proposal(bad_path, workspace_dir=ws).valid is False

    # Disallowed import rejected
    bad_imp_content = "import subprocess\n"
    bad_imp = prop.model_copy(
        update={
            "original_sha256": sha256_text(src.read_text(encoding="utf-8")),
            "proposed_content": bad_imp_content,
            "proposed_sha256": sha256_text(bad_imp_content),
        }
    )
    assert validate_repair_proposal(bad_imp, workspace_dir=ws).valid is False

    # Oversized patch rejected
    assert (
        validate_repair_proposal(
            prop, workspace_dir=ws, budget=RepairBudget(max_patch_bytes=1024)
        ).valid
        is False
    )

    # Invalid syntax rejected
    bad_syn = "def f(:\n"
    bad_syn_prop = prop.model_copy(
        update={
            "original_sha256": sha256_text(src.read_text(encoding="utf-8")),
            "proposed_content": bad_syn,
            "proposed_sha256": sha256_text(bad_syn),
        }
    )
    assert validate_repair_proposal(bad_syn_prop, workspace_dir=ws).valid is False

    # Lifecycle transitions
    validate_repair_transition(RepairStatus.FAILURE_OBSERVED, RepairStatus.EVIDENCE_COLLECTED)
    with pytest.raises(WorkflowTransitionError):
        validate_repair_transition(RepairStatus.REPAIR_VERIFIED, RepairStatus.RETRY_RUNNING)

    # Outcome classification
    assert (
        verify_repair_outcome(
            original_signature_sha256="a",
            retry_succeeded=True,
            metrics_verified=True,
        )
        == RepairOutcomeClass.VERIFIED_REPAIR
    )
    assert (
        verify_repair_outcome(
            original_signature_sha256="a",
            retry_succeeded=True,
            metrics_verified=False,
        )
        == RepairOutcomeClass.EXECUTION_RECOVERED_BUT_SCIENTIFIC_VALIDATION_FAILED
    )
    assert (
        verify_repair_outcome(
            original_signature_sha256="a",
            retry_succeeded=True,
            metrics_verified=True,
            introduced_regression=True,
        )
        == RepairOutcomeClass.REPAIR_INTRODUCED_REGRESSION
    )
    assert (
        verify_repair_outcome(
            original_signature_sha256="a",
            retry_succeeded=False,
            metrics_verified=None,
            retry_signature_sha256="a",
        )
        == RepairOutcomeClass.ORIGINAL_FAILURE_PERSISTED
    )
    assert (
        verify_repair_outcome(
            original_signature_sha256="a",
            retry_succeeded=False,
            metrics_verified=None,
            retry_signature_sha256="b",
        )
        == RepairOutcomeClass.FAILURE_CHANGED
    )
