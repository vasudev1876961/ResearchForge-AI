# Security Policy

## Scope & Current Phase Limitations

ResearchForge AI is in **Phase 1 (Pre-Alpha Core Foundation)**:

- Arbitrary generated-code execution is **disabled** (`allow_untrusted_execution=false`).
- Application-level path validation (`researchforge.security.paths`) prevents common traversal, drive-relative, UNC, and symlink/junction escapes, but is **not** an OS-level sandbox.
- Local JSONL audit logs are redacted and append-only, **not** cryptographically tamper-proof against host administrators.
- Do not place API credentials or sensitive private data in OneDrive-synced repositories.

## Reporting a Vulnerability

Do not open public issues with exploitable details, credentials, or sensitive research data. Report vulnerabilities privately to the project maintainers once a public repository contact channel is established.
