"""Lightweight synchronous typed internal event bus (WP1.9).

Delivery Semantics:
- Synchronous, in-process, best-effort fan-out in registration order.
- Does NOT provide durable delivery, exactly-once delivery, or distributed messaging.
- Subscriber errors are captured explicitly (never silently dropped) and returned
  or raised according to `raise_on_error`.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import Field, field_validator

from researchforge.core.models import DomainModel, new_id, utc_now


class DomainEvent(DomainModel):
    """Base typed event carried on the internal EventBus."""

    event_id: str = Field(default_factory=new_id, min_length=1)
    event_type: str = Field(min_length=1, max_length=120)
    occurred_at: datetime = Field(default_factory=utc_now)
    correlation_id: str = Field(default_factory=new_id, min_length=1)
    causation_id: str | None = Field(default=None)
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("occurred_at")
    @classmethod
    def _ensure_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Event timestamp must be timezone-aware UTC.")
        return value


EventHandler = Callable[[DomainEvent], None]


@dataclass(frozen=True, slots=True)
class SubscriberFailure:
    """Explicit record of an exception raised by an event subscriber."""

    event_id: str
    event_type: str
    handler_name: str
    error_type: str
    error_message: str


class EventBus:
    """In-process synchronous publish/subscribe event bus."""

    def __init__(self, *, raise_on_error: bool = False) -> None:
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)
        self._wildcard_handlers: list[EventHandler] = []
        self._raise_on_error = raise_on_error

    def subscribe(self, event_type: str, handler: EventHandler) -> None:
        """Register `handler` for a specific `event_type` (or '*' for all events)."""
        if event_type == "*":
            if handler not in self._wildcard_handlers:
                self._wildcard_handlers.append(handler)
            return
        if handler not in self._handlers[event_type]:
            self._handlers[event_type].append(handler)

    def unsubscribe(self, event_type: str, handler: EventHandler) -> bool:
        """Remove a previously registered handler. Returns True if removed."""
        if event_type == "*":
            if handler in self._wildcard_handlers:
                self._wildcard_handlers.remove(handler)
                return True
            return False
        handlers = self._handlers.get(event_type, [])
        if handler in handlers:
            handlers.remove(handler)
            return True
        return False

    def publish(self, event: DomainEvent) -> list[SubscriberFailure]:
        """Synchronously dispatch `event` to matching subscribers."""
        failures: list[SubscriberFailure] = []
        targets = [*self._handlers.get(event.event_type, ()), *self._wildcard_handlers]
        for handler in targets:
            try:
                handler(event)
            except Exception as exc:
                failure = SubscriberFailure(
                    event_id=event.event_id,
                    event_type=event.event_type,
                    handler_name=getattr(handler, "__qualname__", repr(handler)),
                    error_type=type(exc).__name__,
                    error_message=str(exc),
                )
                failures.append(failure)
                if self._raise_on_error:
                    raise
        return failures
