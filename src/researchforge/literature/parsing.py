"""Lightweight PDF parsing and deterministic section extraction (WP2.14, WP2.15).

Uses `pypdf` (BSD-3 permissive license). Never executes embedded scripts or instructions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pypdf
from pypdf.errors import PdfReadError

from researchforge.literature.contracts import (
    DocumentSection,
    ExtractionStatus,
    LiteratureResourceLimits,
)
from researchforge.literature.normalization import normalize_whitespace

_SECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("abstract", re.compile(r"^\s*(?:\d+\.?\s+)?abstract\s*$", re.IGNORECASE)),
    ("introduction", re.compile(r"^\s*(?:\d+\.?\s+)?introduction\s*$", re.IGNORECASE)),
    (
        "related_work",
        re.compile(r"^\s*(?:\d+\.?\s+)?(?:related work|background)\s*$", re.IGNORECASE),
    ),
    (
        "methodology",
        re.compile(r"^\s*(?:\d+\.?\s+)?(?:method|methods|methodology|approach)\s*$", re.IGNORECASE),
    ),
    (
        "experimental_setup",
        re.compile(
            r"^\s*(?:\d+\.?\s+)?(?:experimental setup|experiments|evaluation)\s*$", re.IGNORECASE
        ),
    ),
    ("results", re.compile(r"^\s*(?:\d+\.?\s+)?results\s*$", re.IGNORECASE)),
    ("discussion", re.compile(r"^\s*(?:\d+\.?\s+)?discussion\s*$", re.IGNORECASE)),
    ("limitations", re.compile(r"^\s*(?:\d+\.?\s+)?limitations\s*$", re.IGNORECASE)),
    ("conclusion", re.compile(r"^\s*(?:\d+\.?\s+)?conclusions?\s*$", re.IGNORECASE)),
    ("references", re.compile(r"^\s*(?:\d+\.?\s+)?references\s*$", re.IGNORECASE)),
    ("appendix", re.compile(r"^\s*(?:appendix(?:\s+[A-Z0-9]+)?)\s*$", re.IGNORECASE)),
)


@dataclass(frozen=True, slots=True)
class ParsedPage:
    page_number: int
    raw_text: str
    normalized_text: str


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    pages: tuple[ParsedPage, ...]
    page_count: int
    status: ExtractionStatus
    parser_name: str
    parser_version: str
    metadata: dict[str, str]
    errors: tuple[str, ...]


def parse_pdf_file(
    pdf_path: Path,
    *,
    limits: LiteratureResourceLimits | None = None,
) -> ParsedDocument:
    """Extract page-level text from a local PDF safely without executing scripts."""
    cfg = limits or LiteratureResourceLimits()
    parser_version = getattr(pypdf, "__version__", "unknown")
    errors: list[str] = []
    meta: dict[str, str] = {}
    pages: list[ParsedPage] = []

    try:
        reader = pypdf.PdfReader(str(pdf_path))
        if reader.metadata:
            for k, v in reader.metadata.items():
                if v is not None:
                    meta[str(k).lstrip("/")] = str(v)[:500]
        total_pages = len(reader.pages)
        limit_pages = min(total_pages, cfg.max_pdf_pages)
        if total_pages > cfg.max_pdf_pages:
            errors.append(f"Truncated extraction to {cfg.max_pdf_pages} of {total_pages} pages.")

        for idx in range(limit_pages):
            try:
                raw = reader.pages[idx].extract_text() or ""
            except Exception as exc:
                raw = ""
                errors.append(f"Page {idx + 1} extraction error: {exc}")
            pages.append(
                ParsedPage(
                    page_number=idx + 1,
                    raw_text=raw,
                    normalized_text=normalize_whitespace(raw),
                )
            )
    except (PdfReadError, OSError, ValueError) as exc:
        return ParsedDocument(
            pages=(),
            page_count=0,
            status=ExtractionStatus.FAILED,
            parser_name="pypdf",
            parser_version=parser_version,
            metadata=meta,
            errors=(f"PDF parse failed: {exc}",),
        )

    non_empty = sum(1 for p in pages if p.normalized_text)
    if total_pages == 0 or non_empty == 0:
        status = ExtractionStatus.SCANNED_NO_TEXT
    elif errors or non_empty < len(pages):
        status = ExtractionStatus.PARTIAL
    else:
        status = ExtractionStatus.EXTRACTED

    return ParsedDocument(
        pages=tuple(pages),
        page_count=total_pages,
        status=status,
        parser_name="pypdf",
        parser_version=parser_version,
        metadata=meta,
        errors=tuple(errors),
    )


def extract_sections(document_id: str, parsed: ParsedDocument) -> list[DocumentSection]:
    """Identify standard scientific sections using deterministic heading heuristics."""
    if not parsed.pages:
        return []

    sections: list[DocumentSection] = []
    cur_heading = "body"
    cur_canonical: str | None = None
    cur_start = 1
    cur_end = 1
    cur_lines: list[str] = []
    cur_conf = 0.4

    def _flush() -> None:
        text = "\n".join(cur_lines).strip()
        if text:
            sections.append(
                DocumentSection(
                    document_id=document_id,
                    heading=cur_heading,
                    canonical_name=cur_canonical,
                    start_page=cur_start,
                    end_page=cur_end,
                    text=text,
                    confidence=cur_conf,
                )
            )

    for page in parsed.pages:
        lines = page.raw_text.splitlines()
        if not lines:
            continue
        for line in lines:
            matched_canon: str | None = None
            for canon, pat in _SECTION_PATTERNS:
                if pat.match(line):
                    matched_canon = canon
                    break
            if matched_canon is not None:
                _flush()
                cur_heading = line.strip()
                cur_canonical = matched_canon
                cur_start = page.page_number
                cur_end = page.page_number
                cur_lines = []
                cur_conf = 0.85
            else:
                cur_end = page.page_number
                cur_lines.append(line)

    _flush()
    # Fall back cleanly to page-based sections if no headings matched.
    if len(sections) == 1 and sections[0].canonical_name is None and len(parsed.pages) > 1:
        return [
            DocumentSection(
                document_id=document_id,
                heading=f"Page {p.page_number}",
                canonical_name=None,
                start_page=p.page_number,
                end_page=p.page_number,
                text=p.raw_text.strip(),
                confidence=0.3,
            )
            for p in parsed.pages
            if p.raw_text.strip()
        ]
    return sections
