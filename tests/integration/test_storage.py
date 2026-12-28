"""Integration tests for SQLite metadata DB, CAS artifact store, and end-to-end flow."""

from __future__ import annotations

from pathlib import Path

import pytest

from researchforge.core.contracts import (
    ApprovalStatus,
    ProvenanceCategory,
    RiskTier,
    TrainingEligibility,
    WorkflowState,
)
from researchforge.core.errors import (
    ArtifactIntegrityError,
    ArtifactNotFoundError,
    DuplicateRecordError,
    PathSecurityError,
    RecordNotFoundError,
    StorageError,
)
from researchforge.core.logging import AuditLogWriter
from researchforge.core.models import (
    ApprovalDecision,
    ApprovalRequest,
    AuditEvent,
    ProvenanceRecord,
    ResearchProject,
    ResearchWorkflow,
)
from researchforge.core.provenance import apply_eligibility_decision
from researchforge.storage.artifacts import ContentAddressedStore
from researchforge.storage.database import DB_SCHEMA_VERSION, MetadataDatabase

pytestmark = pytest.mark.integration


def test_end_to_end_foundation_persistence(tmp_path: Path) -> None:
    db_path = tmp_path / "db" / "researchforge.sqlite"
    art_dir = tmp_path / "artifacts"
    audit_path = tmp_path / "logs" / "audit.jsonl"

    db = MetadataDatabase(db_path)
    cas = ContentAddressedStore(art_dir)
    audit = AuditLogWriter(audit_path)
    db.initialize()
    cas.initialize()
    assert db.get_schema_version() == DB_SCHEMA_VERSION

    # 1. Create project & verify duplicate rejection
    project = ResearchProject(name="Foundation E2E", domain="ml")
    db.create_project(project)
    with pytest.raises(DuplicateRecordError):
        db.create_project(project)

    # 2. Foreign key enforcement: unknown project_id fails
    with pytest.raises(StorageError):
        db.create_workflow(ResearchWorkflow(project_id="nonexistent", objective_statement="Fail"))

    # 3. Create workflow & execute legal transitions
    wf = ResearchWorkflow(project_id=project.project_id, objective_statement="Run baseline study")
    db.create_workflow(wf)
    db.apply_workflow_transition(wf.workflow_id, WorkflowState.PLANNING, reason="Begin planning")
    db.apply_workflow_transition(wf.workflow_id, WorkflowState.READY, reason="Plan finalized")

    # 4. Approval lifecycle
    req = ApprovalRequest(
        workflow_id=wf.workflow_id,
        action="run_experiment",
        scope="local_template",
        risk_tier=RiskTier.LOW,
    )
    db.create_approval_request(req)
    assert db.get_approval_status(req.approval_id) == (ApprovalStatus.PENDING, RiskTier.LOW)
    db.resolve_approval(
        ApprovalDecision(
            approval_id=req.approval_id,
            status=ApprovalStatus.APPROVED,
            decided_by="researcher",
        )
    )
    assert db.get_approval_status(req.approval_id) == (ApprovalStatus.APPROVED, RiskTier.LOW)

    # 5. Ingest artifact & verify deduplication + integrity
    sample = tmp_path / "metrics.bin"
    sample.write_bytes(b"\x00\x01\x02researchforge-artifact" * 20)
    ref1, dedup1 = cas.ingest_file(
        sample, kind="metrics", project_id=project.project_id, workflow_id=wf.workflow_id
    )
    ref2, dedup2 = cas.ingest_file(sample, kind="metrics", project_id=project.project_id)
    assert dedup1 is False
    assert dedup2 is True
    assert ref1.sha256 == ref2.sha256
    db.register_artifact(ref1)
    assert cas.verify_digest(ref1.sha256) is True

    # 6. Provenance
    prov = apply_eligibility_decision(
        ProvenanceRecord(
            source_id=ref1.sha256,
            source_type="artifact",
            category=ProvenanceCategory.EXECUTION_VERIFIED,
            is_verified=True,
            verification_method="sha256_check",
            workflow_id=wf.workflow_id,
            data_origin="local_run",
        )
    )
    assert prov.training_eligibility == TrainingEligibility.ELIGIBLE
    db.record_provenance(prov)

    # 7. Audit event
    audit_evt = AuditEvent(
        event_type="foundation.e2e",
        actor="test",
        action="verify",
        outcome="success",
        project_id=project.project_id,
        workflow_id=wf.workflow_id,
    )
    db.record_audit_event(audit_evt)
    audit.write(audit_evt)

    # 8. Restart DB connection and verify persistence
    db.close()
    db2 = MetadataDatabase(db_path)
    db2.initialize()
    try:
        assert db2.get_project(project.project_id).name == "Foundation E2E"
        assert db2.get_workflow(wf.workflow_id).state == WorkflowState.READY
        assert len(db2.list_workflow_transitions(wf.workflow_id)) == 2
        assert len(db2.list_artifacts(project_id=project.project_id)) == 1
        assert (
            db2.get_provenance(prov.provenance_id).training_eligibility
            == TrainingEligibility.ELIGIBLE
        )
        assert len(db2.list_audit_events()) == 1
        assert len(audit.read_all()) == 1
        with pytest.raises(RecordNotFoundError):
            db2.get_project("missing-id")
    finally:
        db2.close()


def test_cas_empty_large_and_corruption_detection(tmp_path: Path) -> None:
    cas = ContentAddressedStore(tmp_path / "cas")
    empty = tmp_path / "empty.bin"
    empty.write_bytes(b"")
    ref_empty, _ = cas.ingest_file(empty)
    assert ref_empty.size_bytes == 0
    assert cas.verify_digest(ref_empty.sha256) is True

    # Streaming large file (> 2 * chunk_size)
    large = tmp_path / "large.bin"
    large.write_bytes(b"A" * 2500)
    ref_large, _ = cas.ingest_file(large, chunk_size=1024)
    assert ref_large.size_bytes == 2500
    assert ref_large.sha256 != ref_empty.sha256

    # Invalid digest rejected
    with pytest.raises(PathSecurityError):
        cas.blob_path("../../etc/passwd")

    # Missing artifact
    with pytest.raises(ArtifactNotFoundError):
        cas.verify_digest("0" * 64)

    # Corrupt stored blob and ensure integrity error
    blob = cas.retrieve_path(ref_large.sha256)
    blob.write_bytes(b"B" * 2500)
    with pytest.raises(ArtifactIntegrityError):
        cas.verify_digest(ref_large.sha256)
