# Literature CLI Reference (WP2.24)

Added to `researchforge` CLI while preserving all Phase 1 commands:
- `researchforge literature providers [--json]`
- `researchforge literature search QUERY [-p arxiv|openalex|crossref] [-n LIMIT] [--save/--no-save] [--json]`
- `researchforge literature show PAPER_ID [--json]`
- `researchforge literature ingest PDF_PATH [--paper-id ID] [--json]`
- `researchforge literature download URL --approve [--paper-id ID] [--json]`
- `researchforge literature retrieve QUERY [--target papers|chunks] [--collection-id ID] [-n LIMIT] [--json]`
- `researchforge citation resolve RAW [--doi DOI] [--arxiv-id ID] [--title TITLE] [--json|--text]`
- `researchforge citation export [--format bibtex|json|text] [--collection-id ID]`
- `researchforge collection create NAME [--objective TEXT] [-d DESC] [--json]`
- `researchforge collection list [--json]`
- `researchforge collection add COLLECTION_ID PAPER_ID`
- `researchforge collection show COLLECTION_ID [--json]`
- `researchforge graph build [--json]`
- `researchforge graph stats [--json|--text]`
- `researchforge graph export OUTPUT_PATH` (`.json` or `.graphml`)
