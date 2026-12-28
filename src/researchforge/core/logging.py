"""Structured JSON application logging and separate audit log writer (WP1.14).

NOTE: Local append-only JSONL audit logs provide operational traceability and
redaction, NOT cryptographic tamper-proofing against a host administrator.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from researchforge.core.errors import AuditError
from researchforge.core.models import AuditEvent
from researchforge.security.redaction import redact_mapping, redact_text


class JsonLogFormatter(logging.Formatter):
    """Format log records as single-line structured JSON with secret redaction."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "component": record.name,
            "message": redact_text(record.getMessage()),
        }
        for attr in ("event_type", "correlation_id", "workflow_id", "project_id"):
            val = getattr(record, attr, None)
            if val is not None:
                payload[attr] = val
        extra_details = getattr(record, "details", None)
        if isinstance(extra_details, dict):
            payload["details"] = redact_mapping(extra_details)
        if record.exc_info:
            payload["error"] = redact_text(self.formatException(record.exc_info))
        return json.dumps(payload, sort_keys=True, ensure_ascii=False)


def configure_logging(
    *,
    log_path: Path,
    level: str = "INFO",
    max_bytes: int = 5 * 1024 * 1024,
    backup_count: int = 3,
    logger_name: str = "researchforge",
) -> logging.Logger:
    """Configure a rotating structured JSON logger."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(logger_name)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False

    # Close and clear existing handlers to avoid duplicate records on reload.
    for existing in list(logger.handlers):
        existing.close()
        logger.removeHandler(existing)

    handler = RotatingFileHandler(
        filename=str(log_path),
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    handler.setFormatter(JsonLogFormatter())
    logger.addHandler(handler)
    return logger


class AuditLogWriter:
    """Append-only redacted JSONL writer for consequential audit events."""

    def __init__(self, path: Path, *, enabled: bool = True) -> None:
        self._path = path
        self._enabled = enabled

    @property
    def path(self) -> Path:
        return self._path

    def write(self, event: AuditEvent) -> None:
        """Persist an audit event; raise AuditError loudly on write failure."""
        if not self._enabled:
            return
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            serialized = event.model_dump(mode="json")
            serialized["details"] = redact_mapping(serialized.get("details", {}))
            line = json.dumps(serialized, sort_keys=True, ensure_ascii=False) + "\n"
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(line)
                fh.flush()
        except OSError as exc:
            raise AuditError(f"Failed to append audit event to '{self._path}': {exc}") from exc

    def read_all(self) -> list[AuditEvent]:
        """Load all persisted audit events (returns empty list if file missing)."""
        if not self._path.exists():
            return []
        events: list[AuditEvent] = []
        try:
            with self._path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    stripped = line.strip()
                    if stripped:
                        events.append(AuditEvent.model_validate_json(stripped))
        except (OSError, ValueError) as exc:
            raise AuditError(f"Failed to read audit log '{self._path}': {exc}") from exc
        return events
