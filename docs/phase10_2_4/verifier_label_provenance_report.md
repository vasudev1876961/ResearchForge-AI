# Verifier Dataset v2 Label Provenance & Shortcut Prevention Report

- **Train records:** `868` (`SUPPORTED`: `370`, `CONTRADICTED`: `194`, `INSUFFICIENT_EVIDENCE`: `304`)
- **Dev records:** `321`
- **Gold vs weak provenance (train):**
  - `SOURCE_ANNOTATED_GOLD`: **`564`** (`370` `SUPPORTED` + `194` `CONTRADICTED`, full cited abstracts)
  - `WEAK_NEGATIVE_UNREVIEWED`: **`304`** (`INSUFFICIENT_EVIDENCE`, top-1 BM25 distractor abstracts; **NOT** silently treated as gold)
- **Shortcut check (`empty_evidence`):** **`0`** (**PASS**, down from `303` / `100%`)
- **Full-abstract length parity (mean chars, train):** `SUPPORTED` `1,542.2`, `CONTRADICTED` `1,819.0`, `INSUFFICIENT_EVIDENCE` `1,467.5` (up from `0.0`).
- **Human review queue:** `200` unreviewed weak negatives exported to `annotation_review_queue.csv`.
