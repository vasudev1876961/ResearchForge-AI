"""Frozen CV winner selection guard for final-fitting commands (Phase 10.2.3)."""

from __future__ import annotations

from dataclasses import dataclass

from researchforge.core.errors import SecurityError


@dataclass(frozen=True)
class SelectionGuardResult:
    selected_candidate: str
    cv_winner: str
    override_used: bool
    override_reason: str | None


def validate_final_selection(
    *,
    selected_candidate: str,
    cv_winner: str,
    override_reason: str | None = None,
) -> SelectionGuardResult:
    """Prevent accidental final fitting of a non-winning CV candidate."""
    if selected_candidate == cv_winner:
        return SelectionGuardResult(
            selected_candidate=selected_candidate,
            cv_winner=cv_winner,
            override_used=False,
            override_reason=None,
        )
    reason = (override_reason or "").strip()
    if not reason:
        raise SecurityError(
            f"Final candidate {selected_candidate!r} does not match CV winner {cv_winner!r}. "
            "Provide an explicit --override-reason to justify selecting a different candidate."
        )
    return SelectionGuardResult(
        selected_candidate=selected_candidate,
        cv_winner=cv_winner,
        override_used=True,
        override_reason=reason,
    )
