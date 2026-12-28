# ResearchForge AI — Training Data Architecture (WP0.5)

## 1. Core Principle: Trusted Data Only

Unverified LLM-generated outputs must **never** automatically become ground-truth training labels. The Training Data Engine enforces strict provenance, redaction, quality filtering, human verification, and evaluation-set quarantine.

## 2. 18-Stage Training Data Lifecycle

1. **Collection** — Permission-controlled capture of workflow events and execution outcomes.
2. **Provenance Tagging** — Stamp origin (`HUMAN_VERIFIED`, `EXECUTION_VERIFIED`, `AUTHORITATIVE_SOURCE`, `SYNTHETIC_DRAFT`).
3. **Secret & PII Redaction** — Regex + entropy checks stripping API keys, tokens, credentials, local usernames/paths where sensitive.
4. **Schema Validation** — Strict Pydantic validation per record type.
5. **Quality Filtering** — Drop empty, truncated, malformed, or unverified `SYNTHETIC_DRAFT` records from supervised gold sets.
6. **Deduplication** — Exact hash + near-duplicate detection (normalized text/config hash) to avoid train/test memorization.
7. **Human Verification** — Review queue for ambiguous failure diagnoses, claim labels, and preference pairs.
8. **Label Generation** — Deterministic labels from actual outcomes (exit code, test pass, matched metric) or human annotation.
9. **Dataset Construction** — Materialize task-specific Parquet tables (`router`, `verifier`, `predictor`, `debugger`, `sft`).
10. **Dataset Versioning** — Immutable `<dataset_name>/<semver>/` directory with SHA-256 checksums and `dataset_card.json`.
11. **Grouped Train/Val/Test Splitting** — Split by `workflow_id` / `paper_id` / `dataset_id` (not random rows) to prevent related-record leakage.
12. **Leakage Detection** — Automated check verifying zero ID/hash/near-duplicate overlap between `train`, `val`, and `test`.
13. **Training** — Consume read-only versioned snapshot.
14. **Evaluation** — Score exclusively on quarantined `test.parquet`.
15. **Model Registration** — Link `dataset_sha256` into `model_card.json`.
16. **Controlled Deployment** — Registry gate + human approval.
17. **Monitoring** — Track distribution drift and fallback rates without mutating training sets silently.
18. **Rollback / Retention** — Versioned retention policies; purge raw temp logs on schedule while preserving curated hashes/cards.

## 3. Core Training Record Schemas

Every record shares a common envelope:
```json
{
  "schema_version": "1.0.0",
  "record_id": "uuid",
  "record_type": "routing_decision | experiment_outcome | failure_diagnosis | claim_verification | human_feedback | preference_pair | sft_example",
  "created_at_utc": "ISO-8601",
  "source_workflow_id": "uuid",
  "provenance": "HUMAN_VERIFIED | EXECUTION_VERIFIED | AUTHORITATIVE_SOURCE | SYNTHETIC_DRAFT",
  "redacted": true,
  "license_tag": "internal | cc-by-4.0 | ...",
  "payload": {}
}
```

Specific payload schemas are defined for:
- **Research tasks & routing decisions** (`objective_features`, `workflow_state`, `chosen_agent`, `tool_list`, `provider`, `outcome_ok`, `latency_ms`, `cost_usd`).
- **Tool calls** (`tool_name`, `args_hash`, `permission_decision`, `duration_ms`, `status`).
- **Experiment configs & outcomes** (`architecture`, `dataset_meta`, `optimizer`, `hyperparams`, `seed`, `hardware_profile`, `metrics`, `status`).
- **Resource utilization** (`peak_ram_mb`, `peak_vram_mb`, `cpu_pct_mean`, `wall_time_s`).
- **Execution failures & verified debugging outcomes** (`sanitized_traceback`, `error_category`, `root_cause`, `patch_diff`, `repair_succeeded`).
- **Scientific claims & evidence records** (`claim_text`, `evidence_excerpt`, `source_id`, `label`, `reviewer_id`).
- **Human feedback & preference judgments** (`target_id`, `correction`, `chosen_output`, `rejected_output`, `rationale`).

## 4. Export Formats & Retention

- **Primary storage:** Typed **Parquet** (`pyarrow`) with ZSTD compression.
- **SFT / external trainer export:** JSONL (chat/instruction format) generated on demand with embedded license metadata and checksum.
- **Retention:** Sensitive/raw logs default to configurable retention (e.g., 90 days) unless pinned to a reproducibility manifest; curated datasets persist with version tags and audit trail.
