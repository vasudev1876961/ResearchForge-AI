"""SciFact official partitioning & connected claim-document grouping (Gates 10-11)."""

from __future__ import annotations

import collections
from collections.abc import Sequence
from typing import Any


def parse_scifact_source_id(source_id: str) -> tuple[str, str, str]:
    """Parse ``scifact:<split>:<claim_id>:<doc_id>`` -> ``(split, claim_id, doc_id)``."""
    parts = source_id.split(":")
    if len(parts) < 4 or parts[0] not in ("scifact", "scifact_v2"):
        raise ValueError(f"Unexpected SciFact source_id format: {source_id!r}")
    return parts[1], parts[2], parts[3]


def partition_scifact_official(
    rows: Sequence[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split normalized SciFact rows into official ``(train_rows, dev_rows)``."""
    train_rows: list[dict[str, Any]] = []
    dev_rows: list[dict[str, Any]] = []
    for row in rows:
        split, _cid, _doc = parse_scifact_source_id(str(row.get("source_id", "")))
        if split == "train":
            train_rows.append(row)
        elif split == "dev":
            dev_rows.append(row)
    return train_rows, dev_rows


def assign_claim_doc_components(rows: Sequence[dict[str, Any]]) -> list[str]:
    """Assign connected-component group IDs over real (claim_id <-> doc_id) edges.

    Excludes the sentinel ``doc_id == 'none'`` so unlinked INSUFFICIENT_EVIDENCE
    claims do not collapse into a single giant component.
    """
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        while parent.get(x, x) != x:
            parent[x] = parent.get(parent[x], parent[x])
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    claim_nodes: list[str] = []
    for row in rows:
        _split, cid, doc_id = parse_scifact_source_id(str(row.get("source_id", "")))
        cnode = f"c:{cid}"
        parent.setdefault(cnode, cnode)
        if doc_id != "none":
            dnode = f"d:{doc_id}"
            parent.setdefault(dnode, dnode)
            union(cnode, dnode)
        claim_nodes.append(cnode)

    return [find(cn) for cn in claim_nodes]


def compute_group_overlap(
    train_rows: Sequence[dict[str, Any]],
    eval_rows: Sequence[dict[str, Any]],
) -> dict[str, int]:
    """Report claim-ID and real document-ID overlap separately."""
    tr_c, tr_d = set(), set()
    ev_c, ev_d = set(), set()
    for row in train_rows:
        _sp, cid, doc = parse_scifact_source_id(str(row.get("source_id", "")))
        tr_c.add(cid)
        if doc != "none":
            tr_d.add(doc)
    for row in eval_rows:
        _sp, cid, doc = parse_scifact_source_id(str(row.get("source_id", "")))
        ev_c.add(cid)
        if doc != "none":
            ev_d.add(doc)
    return {
        "claim_overlap": len(tr_c & ev_c),
        "real_doc_overlap": len(tr_d & ev_d),
    }


def deduplicate_train_texts(
    train_rows: Sequence[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    """Keep the first occurrence of each exact full text inside the train partition."""
    seen: set[str] = set()
    kept: list[dict[str, Any]] = []
    dropped = 0
    for row in train_rows:
        txt = str(row.get("text", ""))
        if txt in seen:
            dropped += 1
            continue
        seen.add(txt)
        kept.append(row)
    return kept, dropped


def component_size_summary(group_ids: Sequence[str]) -> dict[str, int]:
    counts = collections.Counter(group_ids)
    if not counts:
        return {"n_components": 0, "max_size": 0, "gt_1": 0}
    return {
        "n_components": len(counts),
        "max_size": max(counts.values()),
        "gt_1": sum(1 for v in counts.values() if v > 1),
    }
