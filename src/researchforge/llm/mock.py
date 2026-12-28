"""Deterministic mock LLM provider for development and CI tests (WP3.7).

Always sets `is_mock=True` so mock outputs are never misrepresented as real LLM inference.
"""

from __future__ import annotations

import json
from collections import deque
from typing import Any

from researchforge.llm.contracts import (
    CostEstimate,
    FinishReason,
    LLMErrorCategory,
    LLMProviderError,
    LLMRequest,
    LLMResponse,
    ModelCapabilities,
    ProviderHealth,
    TokenUsage,
    ToolCallRequest,
)


def estimate_tokens(text: str) -> int:
    """Conservative whitespace/char-based local token estimate (flagged is_estimated=True)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


class MockLLMProvider:
    """Deterministic queue-backed mock LLM provider."""

    def __init__(
        self,
        responses: list[str | dict[str, Any] | Exception] | None = None,
        *,
        default_response: str = '{"status": "mock_ok"}',
        model_id: str = "mock-deterministic-v1",
        tool_calls: list[ToolCallRequest] | None = None,
    ) -> None:
        self._queue: deque[str | dict[str, Any] | Exception] = deque(responses or [])
        self._default = default_response
        self._model_id = model_id
        self._tool_calls = tuple(tool_calls or ())
        self.recorded_requests: list[LLMRequest] = []

    @property
    def name(self) -> str:
        return "mock"

    @property
    def is_mock(self) -> bool:
        return True

    @property
    def is_local(self) -> bool:
        return True

    def enqueue(self, item: str | dict[str, Any] | Exception) -> None:
        self._queue.append(item)

    def capabilities(self, model_id: str | None = None) -> ModelCapabilities:
        return ModelCapabilities(
            provider=self.name,
            model_id=model_id or self._model_id,
            supports_structured_output=True,
            supports_tool_calling=True,
            supports_system_message=True,
            max_context_tokens=32768,
            is_local=True,
            is_mock=True,
        )

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            provider=self.name,
            available=True,
            is_mock=True,
            credentials_configured=True,
            live_verified=False,
            detail="Deterministic mock provider (NOT real LLM inference).",
        )

    def generate(self, request: LLMRequest) -> LLMResponse:
        self.recorded_requests.append(request)
        item = self._queue.popleft() if self._queue else self._default

        if isinstance(item, Exception):
            if isinstance(item, LLMProviderError):
                raise item
            raise LLMProviderError(
                str(item),
                category=LLMErrorCategory.PROVIDER_UNAVAILABLE,
                provider=self.name,
                retryable=False,
            )

        content = item if isinstance(item, str) else json.dumps(item, sort_keys=True)
        in_tok = sum(estimate_tokens(m.content) for m in request.messages)
        out_tok = estimate_tokens(content)
        finish = FinishReason.TOOL_CALLS if self._tool_calls else FinishReason.STOP
        return LLMResponse(
            request_id=request.request_id,
            provider=self.name,
            model_id=request.model_id or self._model_id,
            content=content,
            finish_reason=finish,
            tool_calls=self._tool_calls,
            usage=TokenUsage(
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=in_tok + out_tok,
                is_estimated=True,
            ),
            cost=CostEstimate(amount_usd=0.0, pricing_version="mock-free", is_known=True),
            latency_ms=0.1,
            is_mock=True,
        )
