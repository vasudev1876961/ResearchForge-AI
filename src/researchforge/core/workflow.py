"""Deterministic workflow lifecycle state machine (WP1.7)."""

from __future__ import annotations

from collections.abc import Mapping

from researchforge.core.contracts import TERMINAL_WORKFLOW_STATES, WorkflowState
from researchforge.core.errors import WorkflowTransitionError
from researchforge.core.models import ResearchWorkflow, WorkflowTransition, utc_now

ALLOWED_TRANSITIONS: Mapping[WorkflowState, frozenset[WorkflowState]] = {
    WorkflowState.CREATED: frozenset(
        {
            WorkflowState.PLANNING,
            WorkflowState.CANCELLED,
            WorkflowState.FAILED,
        }
    ),
    WorkflowState.PLANNING: frozenset(
        {
            WorkflowState.READY,
            WorkflowState.AWAITING_APPROVAL,
            WorkflowState.PAUSED,
            WorkflowState.CANCELLED,
            WorkflowState.FAILED,
            WorkflowState.BUDGET_EXCEEDED,
        }
    ),
    WorkflowState.READY: frozenset(
        {
            WorkflowState.AWAITING_APPROVAL,
            WorkflowState.RUNNING,
            WorkflowState.PAUSED,
            WorkflowState.CANCELLED,
            WorkflowState.FAILED,
        }
    ),
    WorkflowState.AWAITING_APPROVAL: frozenset(
        {
            WorkflowState.RUNNING,
            WorkflowState.READY,
            WorkflowState.PAUSED,
            WorkflowState.CANCELLED,
            WorkflowState.FAILED,
        }
    ),
    WorkflowState.RUNNING: frozenset(
        {
            WorkflowState.AWAITING_APPROVAL,
            WorkflowState.PAUSED,
            WorkflowState.COMPLETED,
            WorkflowState.FAILED,
            WorkflowState.CANCELLED,
            WorkflowState.BUDGET_EXCEEDED,
        }
    ),
    WorkflowState.PAUSED: frozenset(
        {
            WorkflowState.PLANNING,
            WorkflowState.READY,
            WorkflowState.AWAITING_APPROVAL,
            WorkflowState.RUNNING,
            WorkflowState.CANCELLED,
            WorkflowState.FAILED,
        }
    ),
    # Terminal states cannot transition anywhere.
    WorkflowState.COMPLETED: frozenset(),
    WorkflowState.FAILED: frozenset(),
    WorkflowState.CANCELLED: frozenset(),
    WorkflowState.BUDGET_EXCEEDED: frozenset(),
}


def is_terminal_state(state: WorkflowState) -> bool:
    """Return True if the workflow state is terminal and immutable."""
    return state in TERMINAL_WORKFLOW_STATES


def can_transition(from_state: WorkflowState, to_state: WorkflowState) -> bool:
    """Return True if moving from `from_state` to `to_state` is legal."""
    return to_state in ALLOWED_TRANSITIONS[from_state]


def validate_transition(from_state: WorkflowState, to_state: WorkflowState) -> None:
    """Raise WorkflowTransitionError if the transition is prohibited."""
    if is_terminal_state(from_state):
        raise WorkflowTransitionError(
            f"Cannot transition out of terminal state {from_state} to {to_state}."
        )
    if not can_transition(from_state, to_state):
        raise WorkflowTransitionError(f"Illegal workflow transition: {from_state} -> {to_state}.")


def transition_workflow(
    workflow: ResearchWorkflow,
    to_state: WorkflowState,
    *,
    reason: str,
    actor: str = "system",
    failure_detail: str | None = None,
) -> tuple[ResearchWorkflow, WorkflowTransition]:
    """Validate and apply a state transition, returning updated workflow + record."""
    if not reason.strip():
        raise WorkflowTransitionError("Transition reason must not be empty.")
    validate_transition(workflow.state, to_state)
    now = utc_now()
    transition = WorkflowTransition(
        workflow_id=workflow.workflow_id,
        from_state=workflow.state,
        to_state=to_state,
        reason=reason.strip(),
        actor=actor,
        correlation_id=workflow.correlation_id,
        occurred_at=now,
        failure_detail=failure_detail,
    )
    updated_failure = workflow.failure_reason
    if to_state in {WorkflowState.FAILED, WorkflowState.BUDGET_EXCEEDED}:
        updated_failure = failure_detail or reason.strip()
    updated = workflow.model_copy(
        update={
            "state": to_state,
            "updated_at": now,
            "failure_reason": updated_failure,
        }
    )
    return updated, transition
