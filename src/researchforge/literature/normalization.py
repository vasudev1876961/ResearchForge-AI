"""Canonical scientific metadata normalization (WP2.10)."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlparse

from researchforge.literature.contracts import PublicationDate, PublicationType

NORMALIZATION_VERSION = "1.0.0"

_DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
_DOI_CORE_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_ARXIV_PREFIX_RE = re.compile(r"^(?:https?://arxiv\.org/(?:abs|pdf)/|arxiv:\s*)", re.IGNORECASE)
_ARXIV_MODERN_RE = re.compile(r"^(\d{4}\.\d{4,5})(v\d+)?$", re.IGNORECASE)
_ARXIV_OLD_RE = re.compile(r"^([a-z\-]+(?:\.[A-Z]{2})?/\d{7})(v\d+)?$", re.IGNORECASE)
_OPENALEX_RE = re.compile(r"^(?:https?://openalex\.org/)?(W\d+)$", re.IGNORECASE)
_WS_RE = re.compile(r"\s+")
_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)


def normalize_whitespace(text: str) -> str:
    return _WS_RE.sub(" ", text).strip()


def normalize_doi(raw: str | None) -> str | None:
    """Normalize a DOI string to lowercase bare `10.xxxx/...` form."""
    if not raw:
        return None
    cleaned = _DOI_PREFIX_RE.sub("", raw.strip()).strip().rstrip(".")
    cleaned = cleaned.lower()
    if not _DOI_CORE_RE.match(cleaned):
        return None
    return cleaned


def parse_arxiv_id(raw: str | None) -> tuple[str | None, str | None]:
    """Return `(canonical_base_id, version)` from an arXiv identifier or URL."""
    if not raw:
        return None, None
    cleaned = _ARXIV_PREFIX_RE.sub("", raw.strip()).strip()
    if cleaned.lower().endswith(".pdf"):
        cleaned = cleaned[:-4]
    for pattern in (_ARXIV_MODERN_RE, _ARXIV_OLD_RE):
        match = pattern.match(cleaned)
        if match:
            base = match.group(1)
            version = match.group(2).lower() if match.group(2) else None
            return base, version
    return None, None


def normalize_openalex_id(raw: str | None) -> str | None:
    if not raw:
        return None
    match = _OPENALEX_RE.match(raw.strip())
    if not match:
        return None
    return match.group(1).upper()


def normalize_title(title: str) -> str:
    """Normalize title for matching (NFKC, lowercase, strip punctuation/whitespace)."""
    nfkc = unicodedata.normalize("NFKC", title).lower()
    no_punct = _PUNCT_RE.sub(" ", nfkc)
    return normalize_whitespace(no_punct)


def normalize_author_name(name: str) -> str:
    """Normalize author name to lowercase single-spaced NFKC form."""
    return normalize_whitespace(unicodedata.normalize("NFKC", name).lower())


def normalize_venue_name(name: str | None) -> str | None:
    if not name:
        return None
    cleaned = normalize_whitespace(unicodedata.normalize("NFKC", name).lower())
    return cleaned or None


def normalize_url(url: str | None) -> str | None:
    if not url:
        return None
    stripped = url.strip()
    parsed = urlparse(stripped)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return stripped


def normalize_publication_date(
    *,
    iso: str | None = None,
    year: int | None = None,
    month: int | None = None,
    day: int | None = None,
) -> PublicationDate | None:
    if iso:
        text = iso.strip()
        m = re.match(r"^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", text)
        if m:
            y = int(m.group(1))
            mo = int(m.group(2)) if m.group(2) else None
            d = int(m.group(3)) if m.group(3) else None
            if 1600 <= y <= 2100:
                return PublicationDate(
                    year=y,
                    month=mo if mo and 1 <= mo <= 12 else None,
                    day=d if d and 1 <= d <= 31 else None,
                    iso=text[:32],
                )
    if year is not None and 1600 <= year <= 2100:
        return PublicationDate(
            year=year,
            month=month if month and 1 <= month <= 12 else None,
            day=day if day and 1 <= day <= 31 else None,
            iso=f"{year:04d}",
        )
    return None


def map_publication_type(raw: str | None) -> PublicationType:
    if not raw:
        return PublicationType.UNKNOWN
    key = raw.strip().lower().replace("_", "-")
    mapping = {
        "preprint": PublicationType.PREPRINT,
        "journal-article": PublicationType.JOURNAL_ARTICLE,
        "article": PublicationType.JOURNAL_ARTICLE,
        "proceedings-article": PublicationType.CONFERENCE_PAPER,
        "conference": PublicationType.CONFERENCE_PAPER,
        "conference-paper": PublicationType.CONFERENCE_PAPER,
        "workshop": PublicationType.WORKSHOP_PAPER,
        "book-chapter": PublicationType.BOOK_CHAPTER,
        "thesis": PublicationType.THESIS,
        "dissertation": PublicationType.THESIS,
        "dataset": PublicationType.DATASET,
        "software": PublicationType.SOFTWARE,
    }
    return mapping.get(key, PublicationType.UNKNOWN)


def reconstruct_openalex_abstract(inverted_index: dict[str, list[int]] | None) -> str | None:
    """Reconstruct abstract text from OpenAlex abstract_inverted_index."""
    if not inverted_index:
        return None
    positions: dict[int, str] = {}
    for token, idxs in inverted_index.items():
        for idx in idxs:
            if isinstance(idx, int) and idx >= 0:
                positions[idx] = token
    if not positions:
        return None
    max_idx = max(positions)
    words = [positions.get(i, "") for i in range(max_idx + 1)]
    text = normalize_whitespace(" ".join(words))
    return text or None
