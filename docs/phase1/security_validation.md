# Security Validation & Limitations (WP1.13 / WP1.14)

## Implemented Controls
1. **Canonical Path Validation (`researchforge.security.paths`):** Rejects null bytes, empty strings, relative traversal (`..`), absolute paths outside root, mixed separators escaping root, Windows drive-relative paths (`C:foo`), UNC / extended-length paths (`\\server\share`, `\\?\`), and symlink/junction components.
2. **Secret Redaction (`researchforge.security.redaction`):** Masks sensitive mapping keys (`api_key`, `token`, `secret`, `password`, `credential`, `authorization`, `private_key`, `bearer`) and secret token patterns (`sk-*`, `ghp_*`, `github_pat_*`, `hf_*`, `AKIA*`, `Bearer *`, inline `key=value`).
3. **Structured JSON App Logging & Redacted Audit Log (`researchforge.core.logging`):** Rotating app log separated from append-only redacted JSONL audit log. Write failures raise `AuditError` loudly.
4. **Configuration Guard:** `allow_untrusted_execution=true` is rejected during Phase 1.

## Documented Limitations & Residual Risks
- Application-level path validation is defense-in-depth, **not** an OS-level sandbox.
- Local JSONL audit logs are append-only and redacted, **not** cryptographically tamper-proof against host administrators.
- Symlink escape test on Windows skips cleanly when the OS denies unprivileged symlink creation.
- Arbitrary generated-code execution remains disabled until hardened Docker/WSL2 isolation is introduced in Phase 4.
