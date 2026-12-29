"""Structured + lexical conflict-aware memory retrieval & bounded context builder."""

from __future__ import annotations

import hashlib
import json
import re
import time

from researchforge.memory.contracts import (
    MemoryEpistemicLevel,
    MemoryQuery,
    MemoryRecord,
    MemoryRetrievalItem,
    MemoryRetrievalTrace,
    MemoryStatus,
    MemoryType,
    ProjectSnapshot,
)
from researchforge.memory.lifecycle import check_memory_access

_TOKEN_RE = re.compile(r"[a-z0-9_]+")

_EPISTEMIC_BOOST: dict[MemoryEpistemicLevel, float] = {
    MemoryEpistemicLevel.INDEPENDENTLY_VERIFIED: 2.0,
    MemoryEpistemicLevel.HUMAN_REVIEWED: 2.0,
    MemoryEpistemicLevel.DETERMINISTIC_VERIFIED: 1.5,
    MemoryEpistemicLevel.EXECUTION_OBSERVED: 1.2,
    MemoryEpistemicLevel.LITERATURE_REPORTED: 1.0,
    MemoryEpistemicLevel.SYNTHETIC_FIXTURE: 0.4,
    MemoryEpistemicLevel.MOCK_REASONING: 0.2,
    MemoryEpistemicLevel.UNVERIFIED_HYPOTHESIS: 0.1,
}


def _tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def retrieve_memories(
    records: list[MemoryRecord],
    query: MemoryQuery,
) -> tuple[list[MemoryRecord], MemoryRetrievalTrace]:
    """Enforce project isolation, score transparently, and preserve conflict/negative results."""
    t0 = time.perf_counter()
    q_toks = _tokens(query.query_text)
    scored: list[tuple[float, MemoryRecord, tuple[str, ...]]] = []
    excluded_xp = 0
    excluded_syn = 0

    for rec in records:
        allowed, _reason = check_memory_access(
            rec,
            requesting_project_id=query.project_id,
            allow_platform_scope=query.allow_platform_scope,
            allow_cross_project=query.allow_cross_project,
        )
        if not allowed:
            excluded_xp += 1
            continue
        if rec.provenance.is_synthetic and not query.include_synthetic:
            excluded_syn += 1
            continue
        if query.memory_types and rec.memory_type not in query.memory_types:
            continue
        if not query.include_negative_results and rec.memory_type == MemoryType.NEGATIVE_RESULT:
            continue
        if not query.include_conflicts and rec.status == MemoryStatus.CONFLICTED:
            continue

        reasons: list[str] = []
        score = 0.0
        if query.failure_signature and rec.failure_signature == query.failure_signature:
            score += 10.0
            reasons.append("exact_failure_signature")
        if query.dataset_id and rec.dataset_id == query.dataset_id:
            score += 2.0
            reasons.append("dataset_match")
        if query.model_id and rec.model_id == query.model_id:
            score += 2.0
            reasons.append("model_match")
        if q_toks:
            doc_toks = _tokens(f"{rec.title} {rec.content} {' '.join(rec.tags)}")
            overlap = len(q_toks & doc_toks)
            if overlap == 0 and not reasons:
                continue
            score += overlap / len(q_toks) * 4.0
            if overlap > 0:
                reasons.append(f"lexical_overlap={overlap}")
        elif not reasons and (query.memory_types or query.dataset_id or query.model_id):
            pass
        elif not reasons:
            reasons.append("all_accessible")

        score += _EPISTEMIC_BOOST.get(rec.provenance.epistemic_level, 0.0)
        reasons.append(f"epistemic={rec.provenance.epistemic_level}")
        if rec.status == MemoryStatus.CONFLICTED:
            reasons.append("conflict_preserved")
        scored.append((round(score, 6), rec, tuple(reasons)))

    scored.sort(key=lambda triple: (-triple[0], triple[1].memory_id))
    top = scored[: query.limit]
    dur_ms = round((time.perf_counter() - t0) * 1000.0, 4)
    trace = MemoryRetrievalTrace(
        query_id=query.query_id,
        project_id=query.project_id,
        total_candidates=len(records),
        returned_count=len(top),
        excluded_cross_project=excluded_xp,
        excluded_synthetic=excluded_syn,
        duration_ms=dur_ms,
        items=tuple(
            MemoryRetrievalItem(
                memory_id=r.memory_id,
                memory_type=r.memory_type,
                title=r.title,
                score=s,
                match_reasons=rs,
                epistemic_level=r.provenance.epistemic_level,
                status=r.status,
                is_synthetic=r.provenance.is_synthetic,
            )
            for s, r, rs in top
        ),
    )
    return [r for _, r, _ in top], trace


def build_bounded_context(
    records: list[MemoryRecord],
    *,
    max_chars: int = 8000,
    max_records: int = 12,
) -> dict[str, object]:
    """Assemble bounded untrusted memory context preserving source provenance."""
    selected: list[dict[str, object]] = []
    used = 0
    truncated = False
    for rec in records[:max_records]:
        block = f"[{rec.memory_type}|{rec.provenance.epistemic_level}] {rec.title}: {rec.content}"
        if used + len(block) > max_chars:
            truncated = True
            break
        used += len(block)
        selected.append(
            {
                "memory_id": rec.memory_id,
                "memory_type": str(rec.memory_type),
                "source_id": rec.provenance.source_id,
                "epistemic_level": str(rec.provenance.epistemic_level),
                "is_untrusted_text": True,
                "text": block,
            }
        )
    return {
        "record_count": len(selected),
        "char_count": used,
        "estimated_tokens": max(1, used // 4) if used else 0,
        "truncated": truncated,
        "items": selected,
    }


def create_project_snapshot(project_id: str, records: list[MemoryRecord]) -> ProjectSnapshot:
    """Create an immutable manifest snapshot referencing project memories without copying blobs."""
    ids = tuple(sorted(r.memory_id for r in records if r.project_id == project_id))
    digest = hashlib.sha256(
        json.dumps({"project_id": project_id, "memory_ids": list(ids)}, sort_keys=True).encode(
            "utf-8"
        )
    ).hexdigest()
    return ProjectSnapshot(
        project_id=project_id,
        memory_count=len(ids),
        memory_ids=ids,
        manifest_sha256=digest,
    )
