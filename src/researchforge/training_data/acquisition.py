"""Secure local/HTTPS dataset acquisition, archive safety & idempotent registration (Gate 4)."""

from __future__ import annotations

import hashlib
import shutil
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

from researchforge.core.errors import SecurityError
from researchforge.training_data.contracts import DatasetAcquisitionApproval
from researchforge.training_data.pipeline import verify_acquisition_approval

_CHUNK_BYTES = 65_536


@dataclass(frozen=True, slots=True)
class AcquiredArtifact:
    source_id: str
    local_path: Path
    sha256: str
    size_bytes: int
    already_present: bool


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(_CHUNK_BYTES)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def safe_extract_archive(
    archive_path: Path,
    dest_dir: Path,
    *,
    max_extracted_bytes: int = 256 * 1024 * 1024,
    max_files: int = 2000,
) -> list[Path]:
    """Safely extract zip/tar archives rejecting traversal, symlinks & zip bombs."""
    root = dest_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    extracted: list[Path] = []
    total_bytes = 0

    suffix = archive_path.name.lower()
    if suffix.endswith(".zip"):
        with zipfile.ZipFile(archive_path, "r") as zf:
            members = zf.infolist()
            if len(members) > max_files:
                raise SecurityError(f"Archive exceeds max_files={max_files}.")
            for info in members:
                if info.is_dir():
                    continue
                target = (root / info.filename).resolve()
                if root not in target.parents:
                    raise SecurityError(f"Archive path traversal rejected: {info.filename!r}")
                # Reject symlinks encoded in Unix external attributes
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    raise SecurityError(f"Archive symlink rejected: {info.filename!r}")
                total_bytes += info.file_size
                if total_bytes > max_extracted_bytes:
                    raise SecurityError(
                        f"Archive exceeds max_extracted_bytes={max_extracted_bytes}."
                    )
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src, target.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                extracted.append(target)
        return extracted

    if suffix.endswith((".tar", ".tar.gz", ".tgz")):
        with tarfile.open(archive_path, "r:*") as tf:
            members_t = tf.getmembers()
            if len(members_t) > max_files:
                raise SecurityError(f"Archive exceeds max_files={max_files}.")
            for member in members_t:
                if member.issym() or member.islnk():
                    raise SecurityError(f"Tar symlink/hardlink rejected: {member.name!r}")
                if not member.isfile():
                    continue
                target = (root / member.name).resolve()
                if root not in target.parents:
                    raise SecurityError(f"Tar path traversal rejected: {member.name!r}")
                total_bytes += member.size
                if total_bytes > max_extracted_bytes:
                    raise SecurityError(f"Tar exceeds max_extracted_bytes={max_extracted_bytes}.")
                target.parent.mkdir(parents=True, exist_ok=True)
                stream = tf.extractfile(member)
                if stream is not None:
                    with stream, target.open("wb") as dst:
                        shutil.copyfileobj(stream, dst)
                    extracted.append(target)
        return extracted

    raise SecurityError(f"Unsupported archive format: {archive_path.name!r}")


def ingest_approved_local_file(
    *,
    approval: DatasetAcquisitionApproval,
    source_path: Path,
    dest_dir: Path,
    expected_sha256: str | None = None,
    consumed_approvals: set[str] | None = None,
) -> AcquiredArtifact:
    """Validate and idempotently ingest an approved local dataset file (no remote code)."""
    if consumed_approvals is not None and approval.approval_id in consumed_approvals:
        raise SecurityError(f"Acquisition approval replay rejected: {approval.approval_id}")
    if source_path.is_symlink():
        raise SecurityError(f"Symlink dataset source rejected: {source_path.name!r}")
    if not source_path.exists() or not source_path.is_file():
        raise SecurityError(f"Dataset source file not found: {source_path}")

    size = source_path.stat().st_size
    verify_acquisition_approval(
        approval,
        requested_url=approval.source_url,
        requested_bytes=size,
        file_name=source_path.name,
    )
    digest = sha256_file(source_path)
    if expected_sha256 is not None and digest != expected_sha256:
        raise SecurityError(
            f"SHA-256 mismatch for {source_path.name}: {digest[:12]} != {expected_sha256[:12]}"
        )

    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / f"{digest}_{source_path.name}"
    already_present = target.exists()
    if not already_present:
        shutil.copy2(source_path, target)
    if consumed_approvals is not None:
        consumed_approvals.add(approval.approval_id)
    return AcquiredArtifact(
        source_id=approval.source_id,
        local_path=target,
        sha256=digest,
        size_bytes=size,
        already_present=already_present,
    )
