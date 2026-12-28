# Chunking and Evidence Provenance (WP2.16)

Implemented in `src/researchforge/literature/chunking.py`.
- Paragraph/section/page-aware splitting with configurable `max_chars` (default `1200`) and `overlap_chars` (default `150`).
- Preserves exact verbatim `text` separately from lowercase `normalized_text`, plus `text_sha256`, `document_id`, `paper_id`, `section_name`, `page_start`, `page_end`, `char_start`, `char_end`, and `chunk_strategy`.
- `chunk_to_evidence()` produces `EvidencePassage` objects traceable back to exact source documents and pages.
