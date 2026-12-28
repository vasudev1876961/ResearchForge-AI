"""Structured output validation and bounded repair helper (WP3.11)."""

from __future__ import annotations

import json
import re
from typing import TypeVar

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from researchforge.llm.contracts import (
    ChatMessage,
    LLMErrorCategory,
    LLMProvider,
    LLMProviderError,
    LLMRequest,
    LLMResponse,
    MessageRole,
)

T = TypeVar("T", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


def extract_json_object(raw: str) -> str:
    """Strip optional markdown code fences and return the JSON payload string."""
    stripped = raw.strip()
    match = _CODE_FENCE_RE.search(stripped)
    if match:
        return match.group(1).strip()
    return stripped


def parse_structured_output[T: BaseModel](raw: str, schema: type[T]) -> T:
    """Strictly parse and validate JSON text into a Pydantic model."""
    payload = extract_json_object(raw)
    try:
        parsed = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed JSON output: {exc}") from exc
    return schema.model_validate(parsed)


def generate_structured[T: BaseModel](
    provider: LLMProvider,
    request: LLMRequest,
    schema: type[T],
    *,
    max_repair_attempts: int = 2,
) -> tuple[T, list[LLMResponse]]:
    """Invoke `provider` and validate against `schema` with bounded repair attempts."""
    responses: list[LLMResponse] = []
    current_req = request
    last_error = ""

    for attempt in range(max_repair_attempts + 1):
        resp = provider.generate(current_req)
        responses.append(resp)
        try:
            validated = parse_structured_output(resp.content, schema)
            return validated, responses
        except (ValueError, PydanticValidationError) as exc:
            last_error = str(exc)
            if attempt >= max_repair_attempts:
                break
            repair_msg = ChatMessage(
                role=MessageRole.USER,
                content=(
                    f"Your previous output failed JSON schema validation: {last_error[:600]}. "
                    "Return ONLY a valid JSON object matching the required schema."
                ),
            )
            current_req = current_req.model_copy(
                update={
                    "messages": (
                        *current_req.messages,
                        ChatMessage(role=MessageRole.ASSISTANT, content=resp.content),
                        repair_msg,
                    )
                }
            )

    raise LLMProviderError(
        f"Structured output failed validation after {max_repair_attempts + 1} attempts: "
        f"{last_error[:400]}",
        category=LLMErrorCategory.INVALID_RESPONSE,
        provider=provider.name,
        retryable=False,
    )
