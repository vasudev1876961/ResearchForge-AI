"""Provider-independent LLM contracts (WP3.6)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol

from pydantic import Field, field_validator

from researchforge.core.errors import ResearchForgeError
from researchforge.core.models import DomainModel, new_id, utc_now


class MessageRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class FinishReason(StrEnum):
    STOP = "stop"
    LENGTH = "length"
    TOOL_CALLS = "tool_calls"
    CONTENT_FILTER = "content_filter"
    ERROR = "error"


class LLMErrorCategory(StrEnum):
    AUTH_FAILURE = "AUTH_FAILURE"
    RATE_LIMITED = "RATE_LIMITED"
    TIMEOUT = "TIMEOUT"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    UNSUPPORTED_CAPABILITY = "UNSUPPORTED_CAPABILITY"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    MISSING_CREDENTIALS = "MISSING_CREDENTIALS"
    DATA_TRANSFER_BLOCKED = "DATA_TRANSFER_BLOCKED"


class LLMProviderError(ResearchForgeError):
    """Structured error raised by LLM providers."""

    def __init__(
        self,
        message: str,
        *,
        category: LLMErrorCategory,
        provider: str,
        status_code: int | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.category = category
        self.provider = provider
        self.status_code = status_code
        self.retryable = retryable


class ChatMessage(DomainModel):
    role: MessageRole
    content: str
    name: str | None = None
    tool_call_id: str | None = None


class ToolCallRequest(DomainModel):
    call_id: str = Field(default_factory=new_id, min_length=1)
    tool_name: str = Field(min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)


class ModelCapabilities(DomainModel):
    provider: str
    model_id: str
    supports_structured_output: bool = False
    supports_tool_calling: bool = False
    supports_system_message: bool = True
    max_context_tokens: int = Field(default=8192, ge=256)
    is_local: bool = False
    is_mock: bool = False


class GenerationConfig(DomainModel):
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_output_tokens: int = Field(default=1024, ge=1, le=65536)
    timeout_seconds: float = Field(default=30.0, gt=0.0, le=300.0)


class RetryPolicy(DomainModel):
    max_retries: int = Field(default=2, ge=0, le=6)
    base_delay_seconds: float = Field(default=0.25, ge=0.0, le=10.0)


class TokenUsage(DomainModel):
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)
    is_estimated: bool = False


class CostEstimate(DomainModel):
    amount_usd: float | None = Field(default=None, ge=0.0)
    pricing_version: str | None = None
    is_known: bool = False


class LLMRequest(DomainModel):
    request_id: str = Field(default_factory=new_id, min_length=1)
    messages: tuple[ChatMessage, ...] = Field(min_length=1)
    model_id: str = Field(min_length=1)
    generation: GenerationConfig = Field(default_factory=GenerationConfig)
    response_schema: dict[str, Any] | None = None
    tool_specs: tuple[dict[str, Any], ...] = Field(default=())
    correlation_id: str | None = None


class LLMResponse(DomainModel):
    request_id: str
    provider: str
    model_id: str
    content: str
    finish_reason: FinishReason = FinishReason.STOP
    tool_calls: tuple[ToolCallRequest, ...] = Field(default=())
    usage: TokenUsage
    cost: CostEstimate = Field(default_factory=CostEstimate)
    latency_ms: float = Field(default=0.0, ge=0.0)
    is_mock: bool = False
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("created_at")
    @classmethod
    def _utc_ts(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamps must be timezone-aware UTC.")
        return value


class ProviderHealth(DomainModel):
    provider: str
    available: bool
    is_mock: bool = False
    credentials_configured: bool = False
    live_verified: bool = False
    detail: str = ""


class LLMProvider(Protocol):
    """Provider-independent LLM adapter interface."""

    @property
    def name(self) -> str: ...

    @property
    def is_mock(self) -> bool: ...

    @property
    def is_local(self) -> bool: ...

    def capabilities(self, model_id: str | None = None) -> ModelCapabilities: ...

    def health(self) -> ProviderHealth: ...

    def generate(self, request: LLMRequest) -> LLMResponse: ...
