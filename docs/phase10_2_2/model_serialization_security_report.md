# Model Serialization & Training Security Report — Phase 10.2.2

- **Allowed formats:** `joblib_local_verified`, `json_params`, `onnx`. Arbitrary pickle or externally downloaded binaries are rejected.
- **Mandatory checks (`src/researchforge/training/artifacts.py`):**
  1. Path confinement under approved runtime directory (`relative_to` check).
  2. Symlink rejection (`is_symlink()`).
  3. Hardlink rejection (`st_nlink > 1`).
  4. Size limit (`50 MiB` default).
  5. SHA-256 verification against manifest and `ModelRegistryEntry`.
  6. Local training provenance binding (`require_local_provenance=True` requires `training_manifest_sha256`).
- **Sandbox enforcement:** All fitting and reload verification run inside `researchforge-sandbox:phase4.1` (`1` CPU, `512 MiB` RAM, swap disabled, PID limit `64`, network disabled, read-only root FS, `USER 65534:65534`).
- **Hash-bound approval:** `TrainingApproval` binds dataset SHA-256, job code SHA-256, feature schema, candidate registry, protocol, and max planned fit count.
