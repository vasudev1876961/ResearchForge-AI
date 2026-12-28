"""Controlled document acquisition into SHA-256 CAS (WP2.13)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from researchforge.core.errors import StorageError
from researchforge.literature.contracts import (
    DocumentReference,
    ExtractionStatus,
    LiteratureErrorCategory,
    LiteratureResourceLimits,
)
from researchforge.literature.http import LiteratureHttpError, SafeHttpClient
from researchforge.storage.artifacts import ContentAddressedStore

_PDF_MAGIC = b"%PDF-"


def _is_pdf_bytes(data: bytes) -> bool:
    return data.startswith(_PDF_MAGIC)


def ingest_local_pdf(
    pdf_path: Path,
    cas: ContentAddressedStore,
    *,
    paper_id: str | None = None,
    limits: LiteratureResourceLimits | None = None,
) -> tuple[DocumentReference, bool]:
    """Validate and ingest a user-provided local PDF file into CAS."""
    cfg = limits or LiteratureResourceLimits()
    if not pdf_path.exists() or not pdf_path.is_file():
        raise StorageError(f"PDF file does not exist: {pdf_path}")
    size = pdf_path.stat().st_size
    if size > cfg.max_pdf_bytes:
        raise LiteratureHttpError(
            f"PDF exceeds max size limit ({size} > {cfg.max_pdf_bytes}).",
            category=LiteratureErrorCategory.RESOURCE_LIMIT,
        )
    with pdf_path.open("rb") as fh:
        header = fh.read(5)
    if not _is_pdf_bytes(header):
        raise LiteratureHttpError(
            f"File does not appear to be a valid PDF (bad magic header): {pdf_path.name}",
            category=LiteratureErrorCategory.INVALID_RESPONSE,
        )
    ref, dedup = cas.ingest_file(pdf_path, kind="paper_pdf", media_type="application/pdf")
    doc = DocumentReference(
        paper_id=paper_id,
        artifact_sha256=ref.sha256,
        size_bytes=ref.size_bytes,
        media_type="application/pdf",
        extraction_status=ExtractionStatus.PARTIAL,
    )
    return doc, dedup


def download_open_access_pdf(
    url: str,
    cas: ContentAddressedStore,
    *,
    paper_id: str | None = None,
    http_client: SafeHttpClient | None = None,
    limits: LiteratureResourceLimits | None = None,
    approved: bool = False,
) -> tuple[DocumentReference, bool]:
    """Explicitly approved, bounded, SSRF-safe open-access PDF download."""
    if not approved:
        raise LiteratureHttpError(
            "PDF download requires explicit approval (approved=True).",
            category=LiteratureErrorCategory.SECURITY_BLOCKED,
        )
    cfg = limits or LiteratureResourceLimits()
    client = http_client or SafeHttpClient(limits=cfg)
    resp = client.get(url, max_bytes=cfg.max_pdf_bytes, validate_url=True)

    content_type = resp.headers.get("Content-Type", "").lower()
    if "pdf" not in content_type and not _is_pdf_bytes(resp.content[:5]):
        raise LiteratureHttpError(
            f"Downloaded content is not a PDF (Content-Type={content_type!r}).",
            category=LiteratureErrorCategory.INVALID_RESPONSE,
        )
    if not _is_pdf_bytes(resp.content[:5]):
        raise LiteratureHttpError(
            "Downloaded file lacks PDF magic header (%PDF-).",
            category=LiteratureErrorCategory.INVALID_RESPONSE,
        )

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(resp.content)
            tmp_path = Path(tmp.name)
        ref, dedup = cas.ingest_file(tmp_path, kind="paper_pdf", media_type="application/pdf")
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)

    doc = DocumentReference(
        paper_id=paper_id,
        artifact_sha256=ref.sha256,
        size_bytes=ref.size_bytes,
        media_type="application/pdf",
        source_url=resp.url,
        extraction_status=ExtractionStatus.PARTIAL,
    )
    return doc, dedup
