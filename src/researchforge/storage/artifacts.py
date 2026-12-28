"""Streaming SHA-256 content-addressed artifact store (WP1.11)."""

from __future__ import annotations

import hashlib
import mimetypes
import os
import re
import tempfile
from pathlib import Path

from researchforge.core.errors import (
    ArtifactIntegrityError,
    ArtifactNotFoundError,
    PathSecurityError,
    StorageError,
)
from researchforge.core.models import ArtifactReference
from researchforge.security.paths import resolve_within_root

CHUNK_SIZE = 1024 * 1024  # 1 MiB streaming buffer
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def compute_file_sha256(path: Path, *, chunk_size: int = CHUNK_SIZE) -> tuple[str, int]:
    """Stream a file to compute its SHA-256 digest and byte size."""
    digest = hashlib.sha256()
    total_bytes = 0
    with path.open("rb") as fh:
        while chunk := fh.read(chunk_size):
            digest.update(chunk)
            total_bytes += len(chunk)
    return digest.hexdigest(), total_bytes


class ContentAddressedStore:
    """Local SHA-256 content-addressed artifact repository."""

    def __init__(self, root_dir: Path) -> None:
        self._root = root_dir.resolve(strict=False)
        self._blobs_dir = self._root / "sha256"

    @property
    def root_dir(self) -> Path:
        return self._root

    def initialize(self) -> None:
        """Ensure artifact storage directories exist."""
        self._blobs_dir.mkdir(parents=True, exist_ok=True)

    def _validate_digest(self, sha256: str) -> str:
        normalized = sha256.lower()
        if not _SHA256_RE.match(normalized):
            raise PathSecurityError(f"Invalid SHA-256 digest: {sha256!r}")
        return normalized

    def blob_path(self, sha256: str) -> Path:
        """Return safe sharded blob path strictly inside root_dir."""
        digest = self._validate_digest(sha256)
        rel = Path("sha256") / digest[:2] / digest[2:4] / digest
        return resolve_within_root(self._root, rel)

    def ingest_file(
        self,
        source_path: Path,
        *,
        kind: str = "generic",
        media_type: str | None = None,
        project_id: str | None = None,
        workflow_id: str | None = None,
        chunk_size: int = CHUNK_SIZE,
    ) -> tuple[ArtifactReference, bool]:
        """Stream a file into CAS atomically.

        Returns `(ArtifactReference, deduplicated)` where `deduplicated=True`
        if identical content was already stored.
        """
        if not source_path.exists() or not source_path.is_file():
            raise StorageError(f"Artifact source file does not exist: {source_path}")

        self.initialize()
        tmp_path: Path | None = None
        digest = hashlib.sha256()
        total_bytes = 0

        try:
            fd, raw_tmp = tempfile.mkstemp(prefix=".rf_tmp_", dir=str(self._blobs_dir))
            tmp_path = Path(raw_tmp)
            with os.fdopen(fd, "wb") as dst, source_path.open("rb") as src:
                while chunk := src.read(chunk_size):
                    digest.update(chunk)
                    dst.write(chunk)
                    total_bytes += len(chunk)
                dst.flush()
                os.fsync(dst.fileno())

            hex_digest = digest.hexdigest()
            target = self.blob_path(hex_digest)
            deduplicated = target.exists()
            if not deduplicated:
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(tmp_path, target)
                tmp_path = None
        except OSError as exc:
            raise StorageError(f"Failed to ingest artifact '{source_path}': {exc}") from exc
        finally:
            if tmp_path is not None and tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

        guessed_type = media_type or mimetypes.guess_type(source_path.name)[0]
        ref = ArtifactReference(
            sha256=hex_digest,
            size_bytes=total_bytes,
            media_type=guessed_type or "application/octet-stream",
            original_name=source_path.name,
            kind=kind,
            project_id=project_id,
            workflow_id=workflow_id,
        )
        return ref, deduplicated

    def retrieve_path(self, sha256: str, *, verify: bool = True) -> Path:
        """Return path to stored blob, optionally verifying its SHA-256 digest."""
        path = self.blob_path(sha256)
        if not path.exists():
            raise ArtifactNotFoundError(f"Artifact not found for digest: {sha256}")
        if verify:
            self.verify_digest(sha256)
        return path

    def verify_digest(self, sha256: str) -> bool:
        """Re-compute SHA-256 from disk and raise ArtifactIntegrityError on mismatch."""
        expected = self._validate_digest(sha256)
        path = self.blob_path(expected)
        if not path.exists():
            raise ArtifactNotFoundError(f"Artifact not found for digest: {expected}")
        actual, _ = compute_file_sha256(path)
        if actual != expected:
            raise ArtifactIntegrityError(
                f"Artifact integrity check failed: expected {expected}, got {actual}."
            )
        return True
