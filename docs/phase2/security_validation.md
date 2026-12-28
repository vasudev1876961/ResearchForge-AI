# Phase 2 Security Validation (WP2.28)

Tested in `tests/security/test_literature_security.py` and `tests/security/test_security.py`:
- **SSRF / Unsafe URLs:** Blocks `file://`, `ftp://`, `javascript:`, `localhost`, `127.0.0.1`, `169.254.169.254`, `10.0.0.1`, `192.168.1.1`, `[::1]`, missing hostnames, and HTTP 302 redirects to private IPs.
- **Controlled Downloads:** Rejects downloads without `approved=True`, rejects non-PDF `Content-Type` / missing `%PDF-` magic header, rejects oversized files.
- **SQL / FTS5 Injection Safety:** `sanitize_fts_query()` safely neutralizes `'; DROP TABLE papers; --`; parameterized SQL prevents injection.
- **Existing Phase 1 Security:** Path traversal, drive-relative, UNC, secret redaction, and `SYNTHETIC_DRAFT` exclusion remain verified (Windows unprivileged symlink test remains skipped).
