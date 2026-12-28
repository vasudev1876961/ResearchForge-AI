# Workflow Lifecycle (WP1.7)

Implemented in `researchforge.core.workflow`.

## States
- Active: `CREATED`, `PLANNING`, `READY`, `AWAITING_APPROVAL`, `RUNNING`, `PAUSED`.
- Terminal (immutable): `COMPLETED`, `FAILED`, `CANCELLED`, `BUDGET_EXCEEDED`.

## Guarantees
- Illegal transitions raise `WorkflowTransitionError`.
- Empty transition reasons are rejected.
- Terminal states have zero outgoing transitions and cannot be reopened.
- Every transition produces an immutable `WorkflowTransition` preserving `from_state`, `to_state`, `reason`, `actor`, `correlation_id`, UTC `occurred_at`, and optional `failure_detail`.
- Persisted atomically alongside `workflows.state` in `MetadataDatabase.apply_workflow_transition()`.
