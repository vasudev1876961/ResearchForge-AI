"""HTTP-based OpenAI-compatible, Ollama, Anthropic, and Gemini adapters (WP3.8, WP3.9).

Uses `httpx` directly (zero extra provider SDKs). No live paid requests are sent
without explicit user authorization and configured environment credentials.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any

import httpx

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
from researchforge.llm.mock import estimate_tokens
from researchforge.security.redaction import redact_text


def _map_http_error(status: int, provider: str, body: str) -> LLMProviderError:
    safe_body = redact_text(body[:300])
    if status in {401, 403}:
        return LLMProviderError(
            f"Authentication error (HTTP {status}): {safe_body}",
            category=LLMErrorCategory.AUTH_FAILURE,
            provider=provider,
            status_code=status,
        )
    if status == 429:
        return LLMProviderError(
            f"Rate limited (HTTP 429): {safe_body}",
            category=LLMErrorCategory.RATE_LIMITED,
            provider=provider,
            status_code=status,
            retryable=True,
        )
    if status >= 500:
        return LLMProviderError(
            f"Provider unavailable (HTTP {status}): {safe_body}",
            category=LLMErrorCategory.PROVIDER_UNAVAILABLE,
            provider=provider,
            status_code=status,
            retryable=True,
        )
    return LLMProviderError(
        f"Provider request failed (HTTP {status}): {safe_body}",
        category=LLMErrorCategory.INVALID_RESPONSE,
        provider=provider,
        status_code=status,
    )


class OpenAICompatibleProvider:
    """Configurable OpenAI-compatible `/chat/completions` provider."""

    def __init__(
        self,
        *,
        name: str = "openai_compatible",
        base_url: str = "https://api.openai.com/v1",
        api_key_env: str = "OPENAI_API_KEY",
        default_model: str = "gpt-4o-mini",
        is_local: bool = False,
        require_api_key: bool = True,
        client: httpx.Client | None = None,
    ) -> None:
        self._name = name
        self._base_url = base_url.rstrip("/")
        self._api_key_env = api_key_env
        self._default_model = default_model
        self._is_local = is_local
        self._require_api_key = require_api_key
        self._client = client

    @property
    def name(self) -> str:
        return self._name

    @property
    def is_mock(self) -> bool:
        return False

    @property
    def is_local(self) -> bool:
        return self._is_local

    def _api_key(self) -> str | None:
        return os.getenv(self._api_key_env) if self._api_key_env else None

    def capabilities(self, model_id: str | None = None) -> ModelCapabilities:
        return ModelCapabilities(
            provider=self._name,
            model_id=model_id or self._default_model,
            supports_structured_output=True,
            supports_tool_calling=True,
            supports_system_message=True,
            max_context_tokens=16384,
            is_local=self._is_local,
            is_mock=False,
        )

    def health(self) -> ProviderHealth:
        has_key = bool(self._api_key()) or not self._require_api_key
        return ProviderHealth(
            provider=self._name,
            available=has_key and self._client is not None,
            is_mock=False,
            credentials_configured=has_key,
            live_verified=False,
            detail=(
                "Credentials configured (live inference NOT verified)."
                if has_key
                else f"Missing API key env var: {self._api_key_env}"
            ),
        )

    def generate(self, request: LLMRequest) -> LLMResponse:
        key = self._api_key()
        if self._require_api_key and not key:
            raise LLMProviderError(
                f"Missing API key environment variable: {self._api_key_env}",
                category=LLMErrorCategory.MISSING_CREDENTIALS,
                provider=self._name,
            )
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"

        payload: dict[str, Any] = {
            "model": request.model_id or self._default_model,
            "messages": [{"role": str(m.role), "content": m.content} for m in request.messages],
            "temperature": request.generation.temperature,
            "max_tokens": request.generation.max_output_tokens,
        }
        if request.response_schema is not None:
            payload["response_format"] = {"type": "json_object"}
        if request.tool_specs:
            payload["tools"] = [
                {"type": "function", "function": spec} for spec in request.tool_specs
            ]

        client = self._client or httpx.Client(
            timeout=request.generation.timeout_seconds, trust_env=False
        )
        owns = self._client is None
        start = time.monotonic()
        try:
            resp = client.post(
                f"{self._base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=request.generation.timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise LLMProviderError(
                f"Request timed out: {exc}",
                category=LLMErrorCategory.TIMEOUT,
                provider=self._name,
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise LLMProviderError(
                f"Provider network error: {redact_text(str(exc))}",
                category=LLMErrorCategory.PROVIDER_UNAVAILABLE,
                provider=self._name,
                retryable=True,
            ) from exc
        finally:
            if owns:
                client.close()

        latency_ms = (time.monotonic() - start) * 1000.0
        if resp.status_code >= 400:
            raise _map_http_error(resp.status_code, self._name, resp.text)

        try:
            data = json.loads(resp.content.decode("utf-8"))
            choice = data["choices"][0]
            msg = choice["message"]
            content = str(msg.get("content") or "")
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMProviderError(
                f"Invalid provider response structure: {exc}",
                category=LLMErrorCategory.INVALID_RESPONSE,
                provider=self._name,
            ) from exc

        tool_calls: list[ToolCallRequest] = []
        for tc in msg.get("tool_calls") or []:
            if not isinstance(tc, dict):
                continue
            fn_raw = tc.get("function")
            fn: dict[str, Any] = fn_raw if isinstance(fn_raw, dict) else {}
            raw_args = fn.get("arguments", "{}")
            try:
                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except (TypeError, ValueError):
                parsed_args = {}
            tool_calls.append(
                ToolCallRequest(
                    call_id=str(tc.get("id") or "call"),
                    tool_name=str(fn.get("name") or ""),
                    arguments=parsed_args if isinstance(parsed_args, dict) else {},
                )
            )

        raw_usage_obj = data.get("usage")
        raw_usage: dict[str, Any] | None = (
            raw_usage_obj if isinstance(raw_usage_obj, dict) else None
        )
        if raw_usage:
            in_t = int(raw_usage.get("prompt_tokens", 0))
            out_t = int(raw_usage.get("completion_tokens", 0))
            usage = TokenUsage(
                input_tokens=in_t,
                output_tokens=out_t,
                total_tokens=int(raw_usage.get("total_tokens", in_t + out_t)),
                is_estimated=False,
            )
        else:
            in_t = sum(estimate_tokens(m.content) for m in request.messages)
            out_t = estimate_tokens(content)
            usage = TokenUsage(
                input_tokens=in_t,
                output_tokens=out_t,
                total_tokens=in_t + out_t,
                is_estimated=True,
            )

        finish_raw = str(choice.get("finish_reason") or "stop").lower()
        finish = (
            FinishReason.TOOL_CALLS
            if tool_calls
            else FinishReason.LENGTH
            if finish_raw == "length"
            else FinishReason.STOP
        )
        return LLMResponse(
            request_id=request.request_id,
            provider=self._name,
            model_id=str(data.get("model") or request.model_id),
            content=content,
            finish_reason=finish,
            tool_calls=tuple(tool_calls),
            usage=usage,
            cost=CostEstimate(amount_usd=None, pricing_version=None, is_known=False),
            latency_ms=latency_ms,
            is_mock=False,
        )


def build_ollama_provider(
    *,
    base_url: str = "http://localhost:11434/v1",
    default_model: str = "qwen2.5:1.5b",
    client: httpx.Client | None = None,
) -> OpenAICompatibleProvider:
    """Optional Ollama adapter (OpenAI-compatible endpoint; NOT installed by default)."""
    return OpenAICompatibleProvider(
        name="ollama",
        base_url=base_url,
        api_key_env="",
        default_model=default_model,
        is_local=True,
        require_api_key=False,
        client=client,
    )
