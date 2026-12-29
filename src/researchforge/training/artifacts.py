"""Local model artifact integrity and serialization security checks (Phase 10.2.2)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from researchforge.core.errors import SecurityError
from researchforge.training.contracts import ModelRegistryEntry

ALLOWED_SERIALIZATION_FORMATS: frozenset[str] = frozenset(
    {"joblib_local_verified", "json_params", "onnx"}
)
DEFAULT_MAX_ARTIFACT_BYTES = 50 * 1024 * 1024


def compute_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest of a regular, non-symlink, single-link local file."""
    if not path.exists() or not path.is_file():
        raise SecurityError(f"Model artifact path is missing or not a file: {path}")
    if path.is_symlink():
        raise SecurityError(f"Refusing symlinked model artifact: {path}")
    st = path.stat()
    if getattr(st, "st_nlink", 1) > 1:
        raise SecurityError(f"Refusing hardlinked model artifact (nlink={st.st_nlink}): {path}")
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
    max_bytes: int = DEFAULT_MAX_ARTIFACT_BYTES,
    require_local_provenance: bool = False,
    training_manifest_sha256: str | None = None,
) -> str:
    """Verify path confinement, link count, size, format, provenance & SHA-256."""
    if serialization_format not in ALLOWED_SERIALIZATION_FORMATS:
        raise SecurityError(f"Disallowed serialization format: {serialization_format!r}")
    if require_local_provenance and not training_manifest_sha256:
        raise SecurityError(
            "Binary model artifact requires verified local training manifest provenance."
        )
    root_resolved = allowed_root.resolve()
    target_resolved = artifact_path.resolve()
    try:
        target_resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise SecurityError(
            f"Model artifact escapes allowed root {root_resolved}: {target_resolved}"
        ) from exc
    actual_sha = compute_sha256(target_resolved)
    if target_resolved.stat().st_size > max_bytes:
        raise SecurityError(
            f"Model artifact exceeds max size ({max_bytes} bytes): {target_resolved}"
        )
    if actual_sha != expected_sha256:
        raise SecurityError(
            f"Model artifact hash mismatch: expected {expected_sha256}, got {actual_sha}"
        )
    if registry_entry is not None and registry_entry.artifact_sha256 != actual_sha:
        raise SecurityError("Model artifact hash does not match registry entry.")
    return actual_sha
