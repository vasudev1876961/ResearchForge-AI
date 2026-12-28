# Metadata Normalization (WP2.10)

Implemented in `src/researchforge/literature/normalization.py` (`NORMALIZATION_VERSION = "1.0.0"`):
- **DOI:** lowercase bare `10.xxxx/...` stripping `https://doi.org/`, `doi:`, and trailing `.`.
- **arXiv ID:** separates `(canonical_base_id, version)` preserving `v1`, `v2`, etc.
- **OpenAlex ID:** uppercased `W<digits>`.
- **Titles / Authors / Venues:** NFKC unicode normalization, lowercase, collapsed whitespace.
- **OpenAlex Abstracts:** reconstructed from `abstract_inverted_index` and flagged `is_reconstructed=True`.
- **URLs:** rejects non-`http(s)` schemes.
- **Provenance:** provider name, record ID, retrieval UTC timestamp, query, source URL, normalization version, license tag.
