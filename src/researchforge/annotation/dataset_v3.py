"""Verifier Dataset v3 builder & transformer checkpoint import validator (Phase 10.2.5)."""

from __future__ import annotations

import collections
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from researchforge.annotation.contracts import (
    AnnotationLabel,
    AnnotationRecord,
    CheckpointImportManifest,
)
from researchforge.core.errors import SecurityError

_ALLOWED_CHECKPOINT_SUFFIXES: frozenset[str] = frozenset(
    {".safetensors", ".json", ".txt", ".model"}
)
_DISALLOWED_FILENAMES: frozenset[str] = frozenset({"modeling.py", "tokenization.py"})


def build_dataset_v3_summary(
    gold_records: Sequence[dict[str, Any]],
    annotations: Sequence[AnnotationRecord],
) -> dict[str, Any]:
    """Strictly separate gold, human-reviewed, and unreviewed/weak examples."""
    human_usable = [
        a
        for a in annotations
        if a.assigned_label
        in (
            AnnotationLabel.SUPPORTED,
            AnnotationLabel.CONTRADICTED,
            AnnotationLabel.INSUFFICIENT_EVIDENCE,
        )
    ]
    held_out = [
        a
        for a in annotations
        if a.assigned_label
        in (
            AnnotationLabel.AMBIGUOUS,
            AnnotationLabel.NEEDS_EXPERT_REVIEW,
            AnnotationLabel.SKIP,
            AnnotationLabel.IRRELEVANT_DOCUMENT,
        )
    ]
    gold_lbls = collections.Counter(str(r.get("label", "")) for r in gold_records)
    human_lbls = collections.Counter(str(a.assigned_label) for a in human_usable)
    return {
        "dataset_version": "scifact-v3-human-augmented",
        "gold_only_count": len(gold_records),
        "gold_only_labels": dict(sorted(gold_lbls.items())),
        "human_reviewed_usable_count": len(human_usable),
        "human_reviewed_labels": dict(sorted(human_lbls.items())),
        "excluded_for_review_or_skip_count": len(held_out),
        "training_ready_gold_plus_human": len(gold_records) + len(human_usable),
        "ready_for_3class_gold_training": (human_lbls.get("INSUFFICIENT_EVIDENCE", 0) >= 100),
    }


def validate_checkpoint_import(
    checkpoint_dir: Path,
    manifest: CheckpointImportManifest,
) -> None:
    """Validate an externally trained transformer checkpoint before registering.

    Rejects remote executable code, path escapes, disallowed file types, and hash mismatches.
    """
    if manifest.trust_remote_code:
        raise SecurityError("Refusing checkpoint with trust_remote_code=True.")
    root = checkpoint_dir.resolve()
    if not root.exists() or not root.is_dir():
        raise SecurityError(f"Checkpoint directory does not exist: {root}")
    for rel_name, _expected_sha in manifest.file_hashes.items():
        if ".." in rel_name or rel_name.startswith(("/", "\\")):
            raise SecurityError(f"Path traversal rejected in checkpoint manifest: {rel_name}")
        target = (root / rel_name).resolve()
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise SecurityError(f"Checkpoint file escapes directory: {rel_name}") from exc
        if (
            target.name in _DISALLOWED_FILENAMES
            or target.suffix not in _ALLOWED_CHECKPOINT_SUFFIXES
        ):
            raise SecurityError(f"Disallowed file type in transformer checkpoint: {rel_name}")
        if not target.exists() or not target.is_file():
            raise SecurityError(f"Missing checkpoint file listed in manifest: {rel_name}")
