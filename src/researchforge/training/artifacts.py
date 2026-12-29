"""Local model artifact integrity and serialization security checks (Phase 10.2.1)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from researchforge.core.errors import SecurityError
from researchforge.training.contracts import ModelRegistryEntry

ALLOWED_SERIALIZATION_FORMATS: frozenset[str] = frozenset(
    {"joblib_local_verified", "json_params", "onnx"}
)


def compute_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest of a regular local file."""
    if not path.exists() or not path.is_file():
        raise SecurityError(f"Model artifact path is missing or not a file: {path}")
    if path.is_symlink():
        raise SecurityError(f"Refusing symlinked model artifact: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_model_artifact(
    artifact_path: Path,
    *,
    allowed_root: Path,
    expected_sha256: str,
    serialization_format: str,
    registry_entry: ModelRegistryEntry | None = None,
) -> str:
    """Verify artifact path confinement, format allowlist, and SHA-256 before loading."""
    if serialization_format not in ALLOWED_SERIALIZATION_FORMATS:
        raise SecurityError(f"Disallowed serialization format: {serialization_format!r}")
    root_resolved = allowed_root.resolve()
    target_resolved = artifact_path.resolve()
    try:
        target_resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise SecurityError(
            f"Model artifact escapes allowed root {root_resolved}: {target_resolved}"
        ) from exc
    actual_sha = compute_sha256(target_resolved)
    if actual_sha != expected_sha256:
        raise SecurityError(
            f"Model artifact hash mismatch: expected {expected_sha256}, got {actual_sha}"
        )
    if registry_entry is not None and registry_entry.artifact_sha256 != actual_sha:
        raise SecurityError("Model artifact hash does not match registry entry.")
    return actual_sha
