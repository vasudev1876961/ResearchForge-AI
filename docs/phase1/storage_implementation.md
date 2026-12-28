# Storage Implementation (WP1.10)

Implemented in `researchforge.storage.schema` and `researchforge.storage.database` (`MetadataDatabase`).

- **Engine:** SQLAlchemy 2.x with SQLite.
- **Pragmas (on every connection):** `PRAGMA foreign_keys=ON;`, `PRAGMA journal_mode=WAL;`, `PRAGMA busy_timeout=5000;`.
- **Schema Versioning:** Tracked in `schema_meta` (`schema_version = "1.0.0"`).
- **Tables:** `schema_meta`, `projects`, `workflows`, `workflow_transitions`, `artifacts`, `provenance_records`, `approvals`, `audit_events`.
- **Integrity:** Foreign keys enforced (`RESTRICT` on workflow/transition history so operational history is preserved), indexes on lookup columns, explicit transaction commit/rollback, `DuplicateRecordError` and `RecordNotFoundError` mapping.
- **Runtime Path:** Defaults to `%LOCALAPPDATA%\ResearchForgeAI\db\researchforge.sqlite` (outside OneDrive).
