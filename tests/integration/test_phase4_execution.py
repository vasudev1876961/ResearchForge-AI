"""Integration & security tests for execution backends, approvals, DB v4, and CLI."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from researchforge.cli.main import app
from researchforge.codegen import EntrypointSpecification, GeneratedFile, GeneratedProject
from researchforge.core.errors import SecurityError, WorkflowTransitionError
from researchforge.core.models import ResearchProject, utc_now
from researchforge.execution import (
    EXECUTION_SCHEMA_VERSION,
    DockerExecutionBackend,
    ExecutionApprovalDecision,
    ExecutionManifest,
    ExecutionRequest,
    ExecutionResourceLimits,
    ExecutionStatus,
    ExecutionStore,
    MockExecutionBackend,
    ResultClassification,
    validate_execution_transition,
    verify_execution_approval,
)
from researchforge.llm import MockLLMProvider
from researchforge.orchestration import OrchestrationStore, ResearchOrchestrator
from researchforge.storage.database import MetadataDatabase

pytestmark = pytest.mark.integration
runner = CliRunner()


def _sample_req() -> ExecutionRequest:
    h = "a" * 64
    return ExecutionRequest(
        workflow_id="wf-1",
        plan_sha256=h,
        project_id="proj-1",
        project_sha256="b" * 64,
        file_manifest_sha256="c" * 64,
        dependency_manifest_sha256="d" * 64,
        image_digest="python:3.12-slim@sha256:" + "1" * 64,
        entrypoint="train.py",
        arguments=("--seed", "42"),
    )


def _valid_approval(req: ExecutionRequest) -> ExecutionApprovalDecision:
    return ExecutionApprovalDecision(
        execution_id=req.execution_id,
        workflow_id=req.workflow_id,
        plan_sha256=req.plan_sha256,
        project_sha256=req.project_sha256,
        file_manifest_sha256=req.file_manifest_sha256,
        dependency_manifest_sha256=req.dependency_manifest_sha256,
        image_digest=req.image_digest,
        entrypoint=req.entrypoint,
        arguments=req.arguments,
        limits=req.limits,
        network_disabled=req.limits.network_disabled,
        mount_policy=req.mount_policy,
        approved=True,
        is_mock_approval=False,
        approved_by="researcher",
        expires_at=utc_now() + timedelta(minutes=10),
    )


def test_execution_approval_enforcement_and_transitions() -> None:
    req = _sample_req()
    appr = _valid_approval(req)

    # Valid approval passes once, replay blocked
    verify_execution_approval(req, appr, consumed_approval_ids=set())
    with pytest.raises(SecurityError):
        verify_execution_approval(req, appr, consumed_approval_ids={appr.approval_id})

    # Missing, denied, mock, expired, tampered hash all blocked
    for bad in (
        None,
        appr.model_copy(update={"approved": False}),
        appr.model_copy(update={"is_mock_approval": True}),
        appr.model_copy(update={"expires_at": utc_now() - timedelta(seconds=5)}),
        appr.model_copy(update={"project_sha256": "f" * 64}),
        appr.model_copy(update={"arguments": ("--evil",)}),
        appr.model_copy(update={"image_digest": "other:tag"}),
    ):
        with pytest.raises(SecurityError):
            verify_execution_approval(req, bad)

    # Lifecycle transitions
    validate_execution_transition(ExecutionStatus.CREATED, ExecutionStatus.VALIDATING)
    validate_execution_transition(ExecutionStatus.RUNNING, ExecutionStatus.COMPLETED)
    with pytest.raises(WorkflowTransitionError):
        validate_execution_transition(ExecutionStatus.COMPLETED, ExecutionStatus.RUNNING)


def test_docker_hardened_argv_and_fail_closed(tmp_path: Path) -> None:
    req = _sample_req()
    docker = DockerExecutionBackend(docker_executable="nonexistent_docker_xyz")
    assert docker.health().available is False
    assert docker.health().execution_enabled is False

    src = tmp_path / "src"
    out = tmp_path / "out"
    src.mkdir()
    out.mkdir()
    argv = docker.build_run_command(req, source_dir=src, output_dir=out)
    assert "--read-only" in argv
    assert "--cap-drop=ALL" in argv
    assert "--security-opt=no-new-privileges" in argv
    assert "--user=65534:65534" in argv
    assert "--network=none" in argv
    assert "--ipc=none" in argv
    assert "--privileged" not in argv

    # Network enabled rejected
    net_req = req.model_copy(update={"limits": ExecutionResourceLimits(network_disabled=False)})
    with pytest.raises(SecurityError):
        docker.build_run_command(net_req, source_dir=src, output_dir=out)

    # Real execution fails closed
    with pytest.raises(SecurityError):
        docker.execute(req)

    # Mock backend never executes & stays classified MOCK_EXECUTION
    mock = MockExecutionBackend()
    res = mock.execute(req)
    assert res.is_mock is True
    assert res.classification == ResultClassification.MOCK_EXECUTION


def test_phase3_to_phase4_migration_and_cli(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "db" / "researchforge.sqlite"
    p1 = MetadataDatabase(db_path)
    p1.initialize()
    proj = ResearchProject(name="Survives v4")
    p1.create_project(proj)
    p1.close()

    p3 = OrchestrationStore(db_path)
    p3.initialize()
    wf = ResearchOrchestrator(
        store=p3, provider=MockLLMProvider(), model_id="mock-deterministic-v1"
    ).create_workflow("Plan objective")
    p3.close()

    store = ExecutionStore(db_path)
    store.initialize()
    assert store.get_schema_version() == EXECUTION_SCHEMA_VERSION

    # Phase 1 & Phase 3 rows intact
    p1_check = MetadataDatabase(db_path)
    p1_check.initialize()
    assert p1_check.get_project(proj.project_id).name == "Survives v4"
    p1_check.close()
    p3_check = OrchestrationStore(db_path)
    p3_check.initialize()
    assert p3_check.get_workflow(wf.workflow_id).objective == "Plan objective"
    p3_check.close()

    gp = GeneratedProject(
        plan_id="plan-1",
        workflow_id=wf.workflow_id,
        files=(GeneratedFile(path="train.py", content="import json\nprint(json.dumps({}))\n"),),
        entrypoint=EntrypointSpecification(file_path="train.py"),
    )
    store.save_project(gp)
    assert store.get_project(gp.project_id).project_sha256 == gp.project_sha256

    req = _sample_req()
    store.save_approval(_valid_approval(req))
    res = MockExecutionBackend().execute(req)
    store.save_execution_result(workflow_id=wf.workflow_id, project_id=gp.project_id, result=res)
    store.record_transition(req.execution_id, ExecutionStatus.CREATED, ExecutionStatus.VALIDATING)
    assert store.get_execution_result(req.execution_id).is_mock is True

    manifest = ExecutionManifest(
        execution_id=req.execution_id,
        workflow_id=req.workflow_id,
        project_sha256=req.project_sha256,
        file_manifest_sha256=req.file_manifest_sha256,
        dependency_manifest_sha256=req.dependency_manifest_sha256,
        image_digest=req.image_digest,
        entrypoint=req.entrypoint,
        limits=req.limits,
    )
    assert manifest.entrypoint == "train.py"
    store.close()

    # CLI commands
    env = {
        "RF_DATA_DIR": str(tmp_path / "data"),
        "RF_CACHE_DIR": str(tmp_path / "cache"),
        "RF_LOG_DIR": str(tmp_path / "logs"),
        "RF_ARTIFACT_DIR": str(tmp_path / "artifacts"),
        "RF_CONFIG_DIR": str(tmp_path / "config"),
    }
    assert runner.invoke(app, ["sandbox", "status", "--json"], env=env).exit_code == 0
    assert runner.invoke(app, ["sandbox", "capabilities", "--json"], env=env).exit_code == 0
    gp_file = tmp_path / "gp.json"
    gp_file.write_text(gp.model_dump_json(), encoding="utf-8")
    assert runner.invoke(app, ["code", "validate", str(gp_file)], env=env).exit_code == 0
    ex = runner.invoke(app, ["execution", "status", req.execution_id], env=env)
    assert ex.exit_code == 0
    assert json.loads(ex.stdout)["is_mock"] is True
