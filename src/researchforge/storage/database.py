"""SQLAlchemy 2.x SQLite operational metadata store (WP1.10)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from researchforge.core.contracts import (
    ApprovalStatus,
    ProvenanceCategory,
    RiskTier,
    SensitivityLevel,
    TrainingEligibility,
    WorkflowState,
)
from researchforge.core.errors import (
    DuplicateRecordError,
    RecordNotFoundError,
    StorageError,
)
from researchforge.core.models import (
    ApprovalDecision,
    ApprovalRequest,
    ArtifactReference,
    AuditEvent,
    ProvenanceRecord,
    ResearchProject,
    ResearchWorkflow,
    ResourceBudget,
    WorkflowTransition,
    utc_now,
)
from researchforge.core.workflow import transition_workflow
from researchforge.security.redaction import redact_mapping
from researchforge.storage.schema import (
    ApprovalRow,
    ArtifactRow,
    AuditEventRow,
    Base,
    ProjectRow,
    ProvenanceRow,
    SchemaMetaRow,
    WorkflowRow,
    WorkflowTransitionRow,
)

DB_SCHEMA_VERSION = "1.0.0"


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _configure_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA busy_timeout=5000;")
        cursor.close()


class MetadataDatabase:
    """SQLite-backed operational metadata repository."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._engine: Engine | None = None
        self._session_factory: sessionmaker[Session] | None = None

    @property
    def db_path(self) -> Path:
        return self._db_path

    def initialize(self) -> None:
        """Create database directory, tables, pragmas, and schema_meta version."""
        try:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            url = f"sqlite:///{self._db_path.resolve().as_posix()}"
            self._engine = create_engine(url, future=True, pool_pre_ping=True)
            event.listen(self._engine, "connect", _configure_sqlite_pragmas)
            Base.metadata.create_all(self._engine)
            self._session_factory = sessionmaker(bind=self._engine, expire_on_commit=False)
            with self.session() as sess:
                existing = sess.get(SchemaMetaRow, "schema_version")
                if existing is None:
                    sess.add(
                        SchemaMetaRow(
                            key="schema_version",
                            value=DB_SCHEMA_VERSION,
                            updated_at=utc_now(),
                        )
                    )
        except (OSError, SQLAlchemyError) as exc:
            raise StorageError(f"Failed to initialize database '{self._db_path}': {exc}") from exc

    def close(self) -> None:
        """Dispose engine connections cleanly."""
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None
            self._session_factory = None

    @contextmanager
    def session(self) -> Iterator[Session]:
        if self._session_factory is None:
            raise StorageError("Database has not been initialized. Call initialize() first.")
        sess = self._session_factory()
        try:
            yield sess
            sess.commit()
        except IntegrityError as exc:
            sess.rollback()
            msg = str(exc.orig or exc)
            if "UNIQUE constraint failed" in msg:
                raise DuplicateRecordError(f"Duplicate record conflict: {msg}") from exc
            raise StorageError(f"Database integrity constraint failed: {msg}") from exc
        except SQLAlchemyError as exc:
            sess.rollback()
            raise StorageError(f"Database operation failed: {exc}") from exc
        except Exception:
            sess.rollback()
            raise
        finally:
            sess.close()

    def get_schema_version(self) -> str:
        with self.session() as sess:
            row = sess.get(SchemaMetaRow, "schema_version")
            if row is None:
                raise StorageError("schema_version metadata missing.")
            return row.value

    # --- Projects ---

    def create_project(self, project: ResearchProject) -> ResearchProject:
        with self.session() as sess:
            sess.add(
                ProjectRow(
                    project_id=project.project_id,
                    name=project.name,
                    description=project.description,
                    domain=project.domain,
                    tags_json=json.dumps(list(project.tags)),
                    schema_version=project.schema_version,
                    created_at=project.created_at,
                )
            )
        return project

    def get_project(self, project_id: str) -> ResearchProject:
        with self.session() as sess:
            row = sess.get(ProjectRow, project_id)
            if row is None:
                raise RecordNotFoundError(f"Project not found: {project_id}")
            return self._project_from_row(row)

    def list_projects(self) -> list[ResearchProject]:
        with self.session() as sess:
            rows = sess.scalars(select(ProjectRow).order_by(ProjectRow.created_at.desc())).all()
            return [self._project_from_row(r) for r in rows]

    @staticmethod
    def _project_from_row(row: ProjectRow) -> ResearchProject:
        return ResearchProject(
            project_id=row.project_id,
            name=row.name,
            description=row.description,
            domain=row.domain,
            tags=tuple(json.loads(row.tags_json)),
            schema_version=row.schema_version,
            created_at=_as_utc(row.created_at),
        )

    # --- Workflows & Transitions ---

    def create_workflow(self, workflow: ResearchWorkflow) -> ResearchWorkflow:
        with self.session() as sess:
            sess.add(
                WorkflowRow(
                    workflow_id=workflow.workflow_id,
                    project_id=workflow.project_id,
                    objective_statement=workflow.objective_statement,
                    state=str(workflow.state),
                    correlation_id=workflow.correlation_id,
                    max_steps=workflow.budget.max_steps,
                    max_wall_seconds=workflow.budget.max_wall_seconds,
                    max_memory_mb=workflow.budget.max_memory_mb,
                    min_free_disk_gb=workflow.budget.min_free_disk_gb,
                    max_tokens=workflow.budget.max_tokens,
                    max_cost_usd=workflow.budget.max_cost_usd,
                    failure_reason=workflow.failure_reason,
                    schema_version=workflow.schema_version,
                    created_at=workflow.created_at,
                    updated_at=workflow.updated_at,
                )
            )
        return workflow

    def get_workflow(self, workflow_id: str) -> ResearchWorkflow:
        with self.session() as sess:
            row = sess.get(WorkflowRow, workflow_id)
            if row is None:
                raise RecordNotFoundError(f"Workflow not found: {workflow_id}")
            return self._workflow_from_row(row)

    def apply_workflow_transition(
        self,
        workflow_id: str,
        to_state: WorkflowState,
        *,
        reason: str,
        actor: str = "system",
        failure_detail: str | None = None,
    ) -> tuple[ResearchWorkflow, WorkflowTransition]:
        with self.session() as sess:
            row = sess.get(WorkflowRow, workflow_id)
            if row is None:
                raise RecordNotFoundError(f"Workflow not found: {workflow_id}")
            current = self._workflow_from_row(row)
            updated, transition = transition_workflow(
                current,
                to_state,
                reason=reason,
                actor=actor,
                failure_detail=failure_detail,
            )
            row.state = str(updated.state)
            row.updated_at = updated.updated_at
            row.failure_reason = updated.failure_reason
            sess.add(
                WorkflowTransitionRow(
                    transition_id=transition.transition_id,
                    workflow_id=transition.workflow_id,
                    from_state=str(transition.from_state),
                    to_state=str(transition.to_state),
                    reason=transition.reason,
                    actor=transition.actor,
                    correlation_id=transition.correlation_id,
                    failure_detail=transition.failure_detail,
                    schema_version=transition.schema_version,
                    occurred_at=transition.occurred_at,
                )
            )
            return updated, transition

    def list_workflow_transitions(self, workflow_id: str) -> list[WorkflowTransition]:
        with self.session() as sess:
            stmt = (
                select(WorkflowTransitionRow)
                .where(WorkflowTransitionRow.workflow_id == workflow_id)
                .order_by(WorkflowTransitionRow.occurred_at.asc())
            )
            rows = sess.scalars(stmt).all()
            return [
                WorkflowTransition(
                    transition_id=r.transition_id,
                    workflow_id=r.workflow_id,
                    from_state=WorkflowState(r.from_state),
                    to_state=WorkflowState(r.to_state),
                    reason=r.reason,
                    actor=r.actor,
                    correlation_id=r.correlation_id,
                    failure_detail=r.failure_detail,
                    schema_version=r.schema_version,
                    occurred_at=_as_utc(r.occurred_at),
                )
                for r in rows
            ]

    @staticmethod
    def _workflow_from_row(row: WorkflowRow) -> ResearchWorkflow:
        return ResearchWorkflow(
            workflow_id=row.workflow_id,
            project_id=row.project_id,
            objective_statement=row.objective_statement,
            state=WorkflowState(row.state),
            correlation_id=row.correlation_id,
            budget=ResourceBudget(
                max_steps=row.max_steps,
                max_wall_seconds=row.max_wall_seconds,
                max_memory_mb=row.max_memory_mb,
                min_free_disk_gb=row.min_free_disk_gb,
                max_tokens=row.max_tokens,
                max_cost_usd=row.max_cost_usd,
            ),
            failure_reason=row.failure_reason,
            schema_version=row.schema_version,
            created_at=_as_utc(row.created_at),
            updated_at=_as_utc(row.updated_at),
        )

    # --- Artifacts ---

    def register_artifact(self, artifact: ArtifactReference) -> ArtifactReference:
        with self.session() as sess:
            sess.add(
                ArtifactRow(
                    artifact_id=artifact.artifact_id,
                    sha256=artifact.sha256,
                    size_bytes=artifact.size_bytes,
                    media_type=artifact.media_type,
                    original_name=artifact.original_name,
                    kind=artifact.kind,
                    project_id=artifact.project_id,
                    workflow_id=artifact.workflow_id,
                    schema_version=artifact.schema_version,
                    created_at=artifact.created_at,
                )
            )
        return artifact

    def list_artifacts(self, *, project_id: str | None = None) -> list[ArtifactReference]:
        with self.session() as sess:
            stmt = select(ArtifactRow).order_by(ArtifactRow.created_at.desc())
            if project_id is not None:
                stmt = stmt.where(ArtifactRow.project_id == project_id)
            rows = sess.scalars(stmt).all()
            return [
                ArtifactReference(
                    artifact_id=r.artifact_id,
                    sha256=r.sha256,
                    size_bytes=r.size_bytes,
                    media_type=r.media_type,
                    original_name=r.original_name,
                    kind=r.kind,
                    project_id=r.project_id,
                    workflow_id=r.workflow_id,
                    schema_version=r.schema_version,
                    created_at=_as_utc(r.created_at),
                )
                for r in rows
            ]

    # --- Provenance ---

    def record_provenance(self, record: ProvenanceRecord) -> ProvenanceRecord:
        with self.session() as sess:
            sess.add(
                ProvenanceRow(
                    provenance_id=record.provenance_id,
                    source_id=record.source_id,
                    source_type=record.source_type,
                    category=str(record.category),
                    is_verified=record.is_verified,
                    verification_method=record.verification_method,
                    workflow_id=record.workflow_id,
                    experiment_id=record.experiment_id,
                    data_origin=record.data_origin,
                    license_tag=record.license_tag,
                    sensitivity=str(record.sensitivity),
                    training_eligibility=str(record.training_eligibility),
                    eligibility_reason=record.eligibility_reason,
                    schema_version=record.schema_version,
                    collected_at=record.collected_at,
                )
            )
        return record

    def get_provenance(self, provenance_id: str) -> ProvenanceRecord:
        with self.session() as sess:
            r = sess.get(ProvenanceRow, provenance_id)
            if r is None:
                raise RecordNotFoundError(f"Provenance record not found: {provenance_id}")
            return ProvenanceRecord(
                provenance_id=r.provenance_id,
                source_id=r.source_id,
                source_type=r.source_type,
                category=ProvenanceCategory(r.category),
                is_verified=r.is_verified,
                verification_method=r.verification_method,
                workflow_id=r.workflow_id,
                experiment_id=r.experiment_id,
                data_origin=r.data_origin,
                license_tag=r.license_tag,
                sensitivity=SensitivityLevel(r.sensitivity),
                training_eligibility=TrainingEligibility(r.training_eligibility),
                eligibility_reason=r.eligibility_reason,
                schema_version=r.schema_version,
                collected_at=_as_utc(r.collected_at),
            )

    # --- Approvals ---

    def create_approval_request(self, request: ApprovalRequest) -> ApprovalRequest:
        with self.session() as sess:
            sess.add(
                ApprovalRow(
                    approval_id=request.approval_id,
                    workflow_id=request.workflow_id,
                    action=request.action,
                    scope=request.scope,
                    risk_tier=str(request.risk_tier),
                    status=str(ApprovalStatus.PENDING),
                    requested_by=request.requested_by,
                    requested_at=request.requested_at,
                    rationale=request.rationale,
                    schema_version=request.schema_version,
                )
            )
        return request

    def resolve_approval(self, decision: ApprovalDecision) -> ApprovalDecision:
        with self.session() as sess:
            row = sess.get(ApprovalRow, decision.approval_id)
            if row is None:
                raise RecordNotFoundError(f"Approval request not found: {decision.approval_id}")
            if row.status != str(ApprovalStatus.PENDING):
                raise StorageError(
                    f"Approval {decision.approval_id} already resolved: {row.status}"
                )
            row.status = str(decision.status)
            row.decided_by = decision.decided_by
            row.decided_at = decision.decided_at
            row.rationale = decision.rationale or row.rationale
        return decision

    def get_approval_status(self, approval_id: str) -> tuple[ApprovalStatus, RiskTier]:
        with self.session() as sess:
            row = sess.get(ApprovalRow, approval_id)
            if row is None:
                raise RecordNotFoundError(f"Approval request not found: {approval_id}")
            return ApprovalStatus(row.status), RiskTier(row.risk_tier)

    # --- Audit Events ---

    def record_audit_event(self, event_record: AuditEvent) -> AuditEvent:
        sanitized_details = redact_mapping(event_record.details)
        with self.session() as sess:
            sess.add(
                AuditEventRow(
                    audit_id=event_record.audit_id,
                    event_type=event_record.event_type,
                    actor=event_record.actor,
                    action=event_record.action,
                    outcome=event_record.outcome,
                    correlation_id=event_record.correlation_id,
                    workflow_id=event_record.workflow_id,
                    project_id=event_record.project_id,
                    details_json=json.dumps(sanitized_details, sort_keys=True),
                    schema_version=event_record.schema_version,
                    occurred_at=event_record.occurred_at,
                )
            )
        return event_record

    def list_audit_events(self) -> list[AuditEvent]:
        with self.session() as sess:
            rows = sess.scalars(
                select(AuditEventRow).order_by(AuditEventRow.occurred_at.asc())
            ).all()
            return [
                AuditEvent(
                    audit_id=r.audit_id,
                    event_type=r.event_type,
                    actor=r.actor,
                    action=r.action,
                    outcome=r.outcome,
                    correlation_id=r.correlation_id,
                    workflow_id=r.workflow_id,
                    project_id=r.project_id,
                    details=json.loads(r.details_json),
                    schema_version=r.schema_version,
                    occurred_at=_as_utc(r.occurred_at),
                )
                for r in rows
            ]
