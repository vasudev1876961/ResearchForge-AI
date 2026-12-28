# ResearchForge AI — Module Contracts & Interfaces (WP0.3)

All cross-module communication uses Python `Protocol` interfaces and immutable Pydantic v2 DTOs defined in `researchforge.core.contracts`. Implementations live in their respective modules and are wired via a lightweight dependency container at CLI/API startup.

## 1. Core Contracts

| Protocol | Module | Key Methods | Error Contract |
|---|---|---|---|
| `LLMProvider` | `llm_providers` | `generate(request: LLMRequest) -> LLMResponse`, `capabilities() -> ProviderCapabilities` | Raises `BudgetExceededError`, `ProviderTimeoutError`, `SchemaValidationError` |
| `Tool` | `tool_registry` | `spec() -> ToolSpec`, `execute(args: BaseModel, ctx: ExecutionContext) -> ToolResult` | Raises `PermissionDeniedError`, `ToolValidationError` |
| `LiteratureConnector` | `research_intelligence` | `search(query: LiteratureQuery) -> list[PaperRecord]`, `fetch_by_id(ext_id: str) -> PaperRecord \| None` | Raises `RateLimitError`, `SourceUnavailableError` |
| `CitationResolver` | `citation_engine` | `resolve(citation: CitationCandidate) -> CitationVerification` | Returns `UNRESOLVED` instead of throwing on missing DOI |
| `CodeValidator` | `code_validation` | `validate(code: str, policy: ValidationPolicy) -> ValidationReport` | Fail-closed; critical findings set `approved=False` |
| `ExecutionBackend` | `execution` | `run(job: ExecutionJob) -> ExecutionResult`, `cancel(job_id: str) -> bool`, `capabilities() -> BackendCapabilities` | Timeout/OOM returns structured terminal status |
| `ResourceMonitor` | `resource_manager` | `snapshot() -> ResourceSnapshot`, `check_limits(limits: ResourceLimits) -> LimitStatus` | Emits `ResourceLimitExceeded` on breach |
| `ExperimentStore` | `experiment_manager` | `create_run(...)`, `log_metrics(run_id, rows)`, `store_artifact(run_id, path, kind) -> ArtifactRef`, `get_run(run_id)` | Rejects silent deletion of failed runs |
| `StatisticalEvaluator` | `evaluation` | `compare_groups(samples, test_spec) -> StatisticalComparison`, `calibration_metrics(y_true, y_prob) -> CalibrationReport` | Validates sample sizes and NaN handling |
| `ClaimVerifier` | `verification` | `verify(claim: Claim, evidence: EvidenceBundle) -> VerificationResult` | Defaults to `UNVERIFIED` when evidence insufficient |
| `ReproPackager` | `reproducibility` | `build_manifest(run_id: str) -> ReproManifest`, `verify_manifest(manifest_path: Path) -> IntegrityReport` | Fails loudly on any SHA-256 mismatch |
| `ModelRegistry` | `model_registry` | `register(card: ModelCard) -> str`, `promote(model_id: str, approval: ApprovalRecord)`, `rollback(role: str)` | Blocks promotion without eval gate + approval |
| `RouterPolicy` | `learning_engine` | `select(task: RoutingFeatures) -> RoutingDecision` | Falls back to deterministic rule policy on error |

## 2. Core DTO Guarantees

- **Strict validation:** `model_config = ConfigDict(extra="forbid", frozen=True)` for contract DTOs.
- **Explicit UTC timestamps:** All timestamps ISO-8601 UTC (`datetime` timezone-aware).
- **Content hashes:** All artifacts, datasets, and code snapshots carry lowercase hex `sha256`.
- **Epistemic tag required:** `Claim`, `VerificationResult`, and `ReportSection` require an `EpistemicStatus` enum field.
- **Schema versioning:** Persisted JSON manifests (`repro_manifest.json`, `ExperimentPlan`, `TrainingRecord`) include `schema_version: str` (semver).

## 3. Dependency Rules (Enforced via Tests/Lint)

1. `core` imports **no** other `researchforge.*` package.
2. `security` and `storage` import only `core`.
3. `evaluation`, `verification`, and `reproducibility` never import `llm_providers` directly (Verification uses optional `ClaimVerifier` adapter injected from outside).
4. `reporting` never calls `LLMProvider` directly for numerical values; tables are rendered from `ExperimentStore` DTOs.
5. `cli` and `api` act solely as thin composition/presentation layers.
