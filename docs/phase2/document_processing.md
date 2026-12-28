# Document Processing (WP2.13–WP2.15)

- **Acquisition (`acquisition.py`):** Local PDF ingest and explicitly approved (`--approve`) open-access downloads with SSRF validation, `Content-Type` + `%PDF-` magic-header check, `max_pdf_bytes` cap (`25 MiB`), and SHA-256 ingestion into `ContentAddressedStore`. Never bypasses paywalls.
- **Parsing (`parsing.py`):** Uses **`pypdf` (`6.21.4`, BSD-3 permissive)** instead of AGPL PyMuPDF. Extracts page-level text, metadata, `parser_version`, errors, and detects empty/scanned PDFs (`SCANNED_NO_TEXT`).
- **Section Extraction:** Deterministic regex heuristics for standard scientific headings (`abstract`, `introduction`, `related_work`, `methodology`, `experimental_setup`, `results`, `discussion`, `limitations`, `conclusion`, `references`, `appendix`) with page-based fallback.
- **Limitations:** OCR, complex equations, multi-column layout reconstruction, and advanced table parsing are deferred. Embedded scripts/instructions are never executed.
