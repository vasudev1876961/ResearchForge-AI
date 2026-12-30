"""Deterministic group-aware train/val split over connected components (Phase 10.3.1)."""

from __future__ import annotations

import collections
import random
from collections.abc import Sequence
from typing import Any


def build_group_aware_binary_split(
    records: Sequence[dict[str, Any]],
    group_ids: Sequence[str],
    *,
    val_fraction: float = 0.20,
    seed: int = 42,
) -> dict[str, Any]:
    """Partition binary records keeping every connected component strictly together."""
    if len(records) != len(group_ids):
        raise ValueError("records and group_ids must have equal length.")
    if not (0.05 <= val_fraction <= 0.5):
        raise ValueError("val_fraction must be in [0.05, 0.5].")

    by_group: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for rec, gid in zip(records, group_ids, strict=True):
        by_group[gid].append(rec)

    groups = sorted(by_group.keys())
    rng = random.Random(seed)
    rng.shuffle(groups)
    target_val_n = max(1, round(len(records) * val_fraction))

    train_ids: list[str] = []
    val_ids: list[str] = []
    train_groups: set[str] = set()
    val_groups: set[str] = set()
    val_count = 0
    for gid in groups:
        g_recs = by_group[gid]
        if val_count < target_val_n:
            val_groups.add(gid)
            val_ids.extend(str(r["source_id"]) for r in g_recs)
            val_count += len(g_recs)
        else:
            train_groups.add(gid)
            train_ids.extend(str(r["source_id"]) for r in g_recs)

    overlap = train_groups & val_groups
    tr_lbls = collections.Counter(
        str(r["label"]) for r in records if str(r["source_id"]) in set(train_ids)
    )
    va_lbls = collections.Counter(
        str(r["label"]) for r in records if str(r["source_id"]) in set(val_ids)
    )
    return {
        "seed": seed,
        "val_fraction": val_fraction,
        "total_records": len(records),
        "total_components": len(groups),
        "train_components": len(train_groups),
        "val_components": len(val_groups),
        "component_overlap": len(overlap),
        "train_count": len(train_ids),
        "val_count": len(val_ids),
        "train_labels": dict(sorted(tr_lbls.items())),
        "val_labels": dict(sorted(va_lbls.items())),
        "train_source_ids": sorted(train_ids),
        "val_source_ids": sorted(val_ids),
    }
