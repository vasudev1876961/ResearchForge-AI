# Event System (WP1.9)

Implemented in `researchforge.core.events` (`DomainEvent`, `EventBus`, `SubscriberFailure`).

- **Semantics:** Synchronous, in-process, best-effort fan-out in registration order.
- **No external broker:** Zero Kafka/Redis dependency. Does **not** provide durable or exactly-once delivery.
- **Metadata:** `event_id`, `event_type`, UTC `occurred_at`, `correlation_id`, optional `causation_id`, `schema_version`, `payload`.
- **Error Handling:** Exceptions raised by subscribers are captured explicitly as `SubscriberFailure` records (never silently dropped). Setting `raise_on_error=True` re-raises immediately for strict workflows/tests.
- **Subscriptions:** Supports exact `event_type` match, wildcard `"*"`, and `unsubscribe()`.
