# Content-Addressed Artifact Storage (WP1.11)

Implemented in `researchforge.storage.artifacts` (`ContentAddressedStore`, `compute_file_sha256`).

- **Layout:** `<artifact_dir>/sha256/<digest[0:2]>/<digest[2:4]>/<digest>`.
- **Streaming:** Reads/hashes/writes in `1 MiB` chunks (`chunk_size` configurable for testing) — never loads large files entirely into memory.
- **Atomicity:** Writes to a temporary file in `sha256/`, calls `flush()` + `os.fsync()`, then atomically moves with `os.replace()`. Cleans up temp files on error in `finally`.
- **Deduplication:** Identical SHA-256 content is not duplicated on disk (`deduplicated=True` returned).
- **Verification:** `verify_digest()` re-streams from disk and raises `ArtifactIntegrityError` on mismatch or `ArtifactNotFoundError` if missing.
- **Path Safety:** Validates strict 64-char lowercase hex SHA-256 and resolves via `resolve_within_root()`.
