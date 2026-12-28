# Provenance Foundation (WP1.12)

Implemented in `researchforge.core.provenance` and `ProvenanceRecord`.

- **Categories:** `HUMAN_VERIFIED`, `EXECUTION_VERIFIED`, `AUTHORITATIVE_SOURCE`, `SYNTHETIC_DRAFT`.
- **Explicit Eligibility Policy (`evaluate_training_eligibility`):**
  1. `SYNTHETIC_DRAFT` → always `INELIGIBLE` (also blocked at model-validation level from being set `ELIGIBLE`).
  2. `CONFIDENTIAL` sensitivity → always `INELIGIBLE`.
  3. `RESTRICTED` sensitivity → `PENDING_REVIEW` unless explicitly approved (`allow_restricted=True`).
  4. `is_verified=False` or missing `verification_method` → `PENDING_REVIEW` (category alone never grants eligibility).
  5. `AUTHORITATIVE_SOURCE` without `license_tag` → `PENDING_REVIEW`.
  6. Otherwise → `ELIGIBLE` with human-readable rationale.
- No training dataset export or model training occurs in Phase 1.
