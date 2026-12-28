# Provider Integration Report (WP2.4–WP2.9)

| Provider | Status | Live Probe Result (2026-12-28) | Auth |
|---|---|---|---|
| **arXiv** (`ArxivProvider`) | Implemented & Tested | **OK** (`returned=2`, `total=371052`, `172.0 ms`) | None |
| **OpenAlex** (`OpenAlexProvider`) | Implemented & Tested | **OK** (`returned=2`, `total=304`, `1532.0 ms`) | Optional `RF_OPENALEX_API_KEY` |
| **Crossref** (`CrossrefProvider`) | Implemented & Tested | **OK** (`returned=2`, `total=39874`, `4516.0 ms`) | Optional polite pool `RF_CROSSREF_MAILTO` |
| **Semantic Scholar** | **Deferred** | Not called | Optional future adapter behind `LiteratureProvider` |

**Real Bug Found & Fixed During Live Probe:** `SafeHttpClient._send_following_safe_redirects()` initially copied `Content-Encoding: gzip` from `stream.headers` after `stream.iter_bytes()` had already decompressed the body, causing `zlib` double-decompression errors on OpenAlex and Crossref. Stripping `content-encoding`, `content-length`, and `transfer-encoding` resolved both providers immediately.
