# Core Domain Contracts (WP1.6 / WP1.8)

All models live in `researchforge.core.models` and `researchforge.core.contracts`, inherit from `DomainModel` (`extra="forbid"`, `frozen=True`), enforce semver `schema_version`, and require timezone-aware UTC datetimes.

- **Operational:** `ResearchProject`, `ResearchObjective`, `ResourceBudget`, `ResearchWorkflow`, `WorkflowTransition`, `ArtifactReference`, `AuditEvent`.
- **Approval:** `ApprovalRequest`, `ApprovalDecision` (cannot remain `PENDING`).
- **Research Integrity / Epistemic Taxonomy:** `EpistemicStatus` (`OBSERVED`, `LITERATURE_VERIFIED`, `PREDICTED`, `HYPOTHESIS`, `SUGGESTION`, `VERIFIED_CONCLUSION`, `UNVERIFIED`, `CONTRADICTED`), `EvidenceReference`, `ScientificClaim` (requires evidence refs for `OBSERVED`/`LITERATURE_VERIFIED`/`VERIFIED_CONCLUSION`), `VerificationResult` (enforces outcome/status consistency).
- **Provenance:** `ProvenanceRecord`, `ProvenanceCategory`, `SensitivityLevel`, `TrainingEligibility`.
- **Future Contract-Only DTOs:** `ExperimentPlan`, `ExperimentRun`, `ModelReference` (with `ModelLineage`). Their presence does **not** imply those execution/training engines are implemented yet.
