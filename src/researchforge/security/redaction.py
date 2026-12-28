"""Secret and credential redaction utilities (WP1.13)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

REDACTED = "[REDACTED]"

_SENSITIVE_KEY_PATTERN = re.compile(
    r"(api[_-]?key|secret|token|password|passwd|credential|authorization|private[_-]?key|bearer)",
    re.IGNORECASE,
)

_SECRET_VALUE_PATTERNS: tuple[re.Pattern[str], ...] = (
    # OpenAI / Anthropic / generic sk-* style tokens
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    # GitHub tokens
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    # Hugging Face tokens
    re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"),
    # AWS access keys
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    # Bearer headers
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{12,}"),
    # Key=value inline assignments in logs/URLs
    re.compile(
        r"(?i)\b(api[_-]?key|token|secret|password|passwd)\s*([=:])\s*['\"]?([^\s'\"&,;]{6,})['\"]?"
    ),
)


def redact_text(text: str) -> str:
    """Redact known secret patterns from arbitrary text."""
    result = text
    for idx, pattern in enumerate(_SECRET_VALUE_PATTERNS):
        if idx == len(_SECRET_VALUE_PATTERNS) - 1:
            result = pattern.sub(rf"\1\2{REDACTED}", result)
        elif pattern.pattern.startswith("(?i)\\bBearer"):
            result = pattern.sub(f"Bearer {REDACTED}", result)
        else:
            result = pattern.sub(REDACTED, result)
    return result


def redact_mapping(data: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively redact sensitive keys and secret-looking string values."""
    sanitized: dict[str, Any] = {}
    for key, value in data.items():
        if _SENSITIVE_KEY_PATTERN.search(str(key)):
            sanitized[str(key)] = REDACTED
        else:
            sanitized[str(key)] = redact_value(value)
    return sanitized


def redact_value(value: Any) -> Any:
    """Recursively redact secrets in strings, mappings, and sequences."""
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, Mapping):
        return redact_mapping(value)
    if isinstance(value, list):
        return [redact_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_value(item) for item in value)
    return value
