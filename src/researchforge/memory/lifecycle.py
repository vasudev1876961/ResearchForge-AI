"""Memory lifecycle transitions, secret-redacting admission & access control (WP8.9-WP8.15)."""

from __future__ import annotations

import hashlib
import json

from researchforge.core.errors import WorkflowTransitionError
from researchforge.memory.contracts import (
    MemoryEpistemicLevel,
    MemoryProvenance,
    MemoryRecord,
    MemoryScope,
    MemoryStatus,
    MemoryType,
)
from researchforge.security.redaction import redact_text

ALLOWED_MEMORY_TRANSITIONS: dict[MemoryStatus, frozenset[MemoryStatus]] = {
    MemoryStatus.PROPOSED: frozenset(
        {
            MemoryStatus.VALIDATING,
            MemoryStatus.ACTIVE,
            MemoryStatus.QUARANTINED,
            MemoryStatus.ARCHIVED,
        }
    ),
    MemoryStatus.VALIDATING: frozenset(
        {MemoryStatus.ACTIVE, MemoryStatus.CONFLICTED, MemoryStatus.QUARANTINED}
    ),
    MemoryStatus.ACTIVE: frozenset(
        {
            MemoryStatus.CONFLICTED,
            MemoryStatus.SUPERSEDED,
            MemoryStatus.STALE,
            MemoryStatus.QUARANTINED,
            MemoryStatus.ARCHIVED,
            MemoryStatus.TOMBSTONED,
        }
    ),
    MemoryStatus.CONFLICTED: frozenset(
        {MemoryStatus.ACTIVE, MemoryStatus.SUPERSEDED, MemoryStatus.ARCHIVED}
    ),
    MemoryStatus.SUPERSEDED: frozenset({MemoryStatus.ARCHIVED, MemoryStatus.TOMBSTONED}),
    MemoryStatus.STALE: frozenset(
        {MemoryStatus.ACTIVE, MemoryStatus.SUPERSEDED, MemoryStatus.ARCHIVED}
    ),
    MemoryStatus.QUARANTINED: frozenset(
        {MemoryStatus.ACTIVE, MemoryStatus.ARCHIVED, MemoryStatus.TOMBSTONED}
    ),
    MemoryStatus.ARCHIVED: frozenset({MemoryStatus.TOMBSTONED}),
    MemoryStatus.TOMBSTONED: frozenset(),
}


def validate_memory_transition(src: MemoryStatus, dst: MemoryStatus) -> None:
    if dst not in ALLOWED_MEMORY_TRANSITIONS[src]:
        raise WorkflowTransitionError(f"Illegal memory transition: {src} -> {dst}.")


def compute_memory_content_hash(
    *,
    memory_type: MemoryType,
    source_id: str,
    title: str,
    content: str,
    dataset_id: str | None = None,
    model_id: str | None = None,
) -> str:
    """Canonical SHA-256 content hash preserving distinctions across datasets/models."""
    payload = json.dumps(
        {
            "memory_type": str(memory_type),
            "source_id": source_id,
            "title": title.strip(),
            "content": content.strip(),
            "dataset_id": dataset_id,
            "model_id": model_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def check_memory_access(
    record: MemoryRecord,
    *,
    requesting_project_id: str,
    allow_platform_scope: bool = True,
    allow_cross_project: bool = False,
) -> tuple[bool, str]:
    """Enforce project-scoped isolation by default."""
    if record.status == MemoryStatus.TOMBSTONED:
        return False, "tombstoned"
    if record.project_id == requesting_project_id:
        return True, "same_project"
    if record.scope == MemoryScope.PLATFORM and allow_platform_scope:
        return True, "platform_scope"
    if allow_cross_project and record.scope == MemoryScope.SHARED_COLLECTION:
        return True, "shared_collection"
    return False, "cross_project_denied"


def build_admitted_memory_record(
    *,
    memory_type: MemoryType,
    title: str,
    content: str,
    provenance: MemoryProvenance,
    scope: MemoryScope = MemoryScope.PROJECT,
    dataset_id: str | None = None,
    model_id: str | None = None,
    failure_signature: str | None = None,
    tags: tuple[str, ...] = (),
    metadata: dict[str, object] | None = None,
) -> MemoryRecord:
    """Redact secrets, enforce epistemic labeling, and determine initial admission status."""
    safe_title = redact_text(title.strip())
    safe_content = redact_text(content.strip())
    # Mock/synthetic/unverified records stay active ONLY with explicit epistemic labels;
    # never promoted to INDEPENDENTLY_VERIFIED.
    epistemic = provenance.epistemic_level
    if provenance.is_mock:
        epistemic = MemoryEpistemicLevel.MOCK_REASONING
    elif provenance.is_synthetic:
        epistemic = MemoryEpistemicLevel.SYNTHETIC_FIXTURE
    prov = provenance.model_copy(update={"epistemic_level": epistemic})

    chash = compute_memory_content_hash(
        memory_type=memory_type,
        source_id=prov.source_id,
        title=safe_title,
        content=safe_content,
        dataset_id=dataset_id,
        model_id=model_id,
    )
    status = MemoryStatus.ACTIVE
    if epistemic == MemoryEpistemicLevel.UNVERIFIED_HYPOTHESIS:
        status = MemoryStatus.PROPOSED
    return MemoryRecord(
        memory_type=memory_type,
        scope=scope,
        project_id=prov.project_id,
        status=status,
        title=safe_title,
        content=safe_content,
        dataset_id=dataset_id,
        model_id=model_id,
        failure_signature=failure_signature,
        tags=tags,
        metadata=dict(metadata or {}),
        content_sha256=chash,
        provenance=prov,
    )
