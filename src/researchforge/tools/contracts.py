"""Typed tool registry contracts and permission scopes (WP3.13, WP3.17)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator

from researchforge.core.errors import ResearchForgeError
from researchforge.core.models import DomainModel, new_id, utc_now


class ToolPermission(StrEnum):
    READ_METADATA = "READ_METADATA"
    READ_LOCAL_ARTIFACT = "READ_LOCAL_ARTIFACT"
    NETWORK_RETRIEVAL = "NETWORK_RETRIEVAL"
    EXTERNAL_LLM_INFERENCE = "EXTERNAL_LLM_INFERENCE"
    DOCUMENT_ACQUISITION = "DOCUMENT_ACQUISITION"
    MODIFY_METADATA = "MODIFY_METADATA"
    MODIFY_COLLECTION = "MODIFY_COLLECTION"
    CREATE_ARTIFACT = "CREATE_ARTIFACT"
    # Reserved for future phases (never granted in Phase 3)
    CODE_EXECUTION = "CODE_EXECUTION"
    MODEL_TRAINING = "MODEL_TRAINING"


class ToolRiskLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    PROHIBITED = "PROHIBITED"


class ToolError(ResearchForgeError):
    """Raised on tool lookup, permission, validation, or execution failure."""


class ToolDefinition(DomainModel):
    name: str = Field(min_length=1, max_length=100, pattern=r"^[a-z][a-z0-9_.]*$")
    description: str = Field(min_length=1, max_length=500)
    permissions: tuple[ToolPermission, ...] = Field(default=())
    risk_level: ToolRiskLevel = Field(default=ToolRiskLevel.LOW)
    requires_approval: bool = Field(default=False)
    is_read_only: bool = Field(default=True)
    idempotent: bool = Field(default=True)
    timeout_seconds: float = Field(default=30.0, gt=0.0, le=300.0)


class ToolApprovalGrant(DomainModel):
    """Bound, expiring approval grant tied to a specific tool & argument hash."""

    grant_id: str = Field(default_factory=new_id, min_length=1)
    tool_name: str
    args_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    approved_by: str = Field(min_length=1)
    expires_at: datetime | None = None

    @field_validator("expires_at")
    @classmethod
    def _utc_opt(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Expiration timestamp must be timezone-aware UTC.")
        return value


class ToolExecutionContext(DomainModel):
    actor: str = Field(default="agent", min_length=1)
    workflow_id: str | None = None
    correlation_id: str = Field(default_factory=new_id, min_length=1)
    granted_permissions: frozenset[ToolPermission] = Field(default=frozenset())
    approval_grants: tuple[ToolApprovalGrant, ...] = Field(default=())


class ToolInvocationRecord(DomainModel):
    invocation_id: str = Field(default_factory=new_id, min_length=1)
    tool_name: str
    actor: str
    workflow_id: str | None = None
    correlation_id: str
    args_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    succeeded: bool
    error: str | None = None
    duration_ms: float = Field(ge=0.0)
    occurred_at: datetime = Field(default_factory=utc_now)


class RegisteredTool:
    """In-memory binding of ToolDefinition + typed schemas + Python callable."""

    def __init__(
        self,
        definition: ToolDefinition,
        input_schema: type[BaseModel],
        output_schema: type[BaseModel],
        handler: Callable[[Any], BaseModel],
    ) -> None:
        self.definition = definition
        self.input_schema = input_schema
        self.output_schema = output_schema
        self.handler = handler
