"""Source-linked scientific text chunking with provenance (WP2.16)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from researchforge.literature.contracts import DocumentChunk, DocumentSection, EvidencePassage
from researchforge.literature.normalization import normalize_whitespace


@dataclass(frozen=True, slots=True)
class ChunkingConfig:
    max_chars: int = 1200
    overlap_chars: int = 150
    strategy: str = "section_paragraph"

    def __post_init__(self) -> None:
        if self.max_chars < 100:
            raise ValueError("max_chars must be >= 100.")
        if self.overlap_chars < 0 or self.overlap_chars >= self.max_chars:
            raise ValueError("overlap_chars must be in [0, max_chars).")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def chunk_sections(
    sections: list[DocumentSection],
    *,
    paper_id: str | None = None,
    config: ChunkingConfig | None = None,
) -> list[DocumentChunk]:
    """Split extracted sections into overlapping source-linked chunks."""
    cfg = config or ChunkingConfig()
    chunks: list[DocumentChunk] = []

    for section in sections:
        raw = section.text.strip()
        if not raw:
            continue
        start = 0
        text_len = len(raw)
        while start < text_len:
            end = min(text_len, start + cfg.max_chars)
            if end < text_len:
                # Prefer breaking at paragraph or sentence boundary inside window.
                para_break = raw.rfind("\n\n", start + cfg.max_chars // 2, end)
                if para_break != -1:
                    end = para_break
                else:
                    space_break = raw.rfind(" ", start + cfg.max_chars // 2, end)
                    if space_break != -1:
                        end = space_break
            piece = raw[start:end].strip()
            if piece:
                chunks.append(
                    DocumentChunk(
                        document_id=section.document_id,
                        paper_id=paper_id,
                        section_name=section.canonical_name or section.heading,
                        page_start=section.start_page,
                        page_end=section.end_page,
                        char_start=start,
                        char_end=end,
                        text=piece,
                        normalized_text=normalize_whitespace(piece).lower(),
                        text_sha256=_sha256_text(piece),
                        chunk_strategy=cfg.strategy,
                    )
                )
            if end >= text_len:
                break
            next_start = max(start + 1, end - cfg.overlap_chars)
            start = next_start
    return chunks


def chunk_to_evidence(chunk: DocumentChunk) -> EvidencePassage:
    """Convert a chunk into a verbatim EvidencePassage preserving source location."""
    return EvidencePassage(
        chunk_id=chunk.chunk_id,
        document_id=chunk.document_id,
        paper_id=chunk.paper_id,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        section_name=chunk.section_name,
        exact_text=chunk.text,
        text_sha256=chunk.text_sha256,
    )
