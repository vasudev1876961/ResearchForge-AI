"""Typed contracts for structured code generation, review, and validation (WP4.7, WP4.8)."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from enum import StrEnum

from pydantic import Field, field_validator, model_validator

from researchforge.core.models import DomainModel, new_id, utc_now

ALLOWED_EXTENSIONS: frozenset[str] = frozenset(
    {".py", ".json", ".toml", ".yaml", ".yml", ".txt", ".md"}
)
MAX_FILES_DEFAULT = 25
MAX_FILE_BYTES_DEFAULT = 200_000
MAX_PROJECT_BYTES_DEFAULT = 1_000_000
_DRIVE_OR_ABS_RE = re.compile(r"^(?:[A-Za-z]:|[\\/])")


def sha256_str(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class FindingSeverity(StrEnum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class DependencyRisk(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    PROHIBITED = "PROHIBITED"


class ValidationStatus(StrEnum):
    PASSED = "PASSED"
    PASSED_WITH_WARNINGS = "PASSED_WITH_WARNINGS"
    FAILED = "FAILED"


class DependencySpecification(DomainModel):
    name: str = Field(min_length=1, max_length=80)
    version_spec: str = Field(default="*", min_length=1, max_length=64)
    optional: bool = False


class DependencyManifest(DomainModel):
    manifest_id: str = Field(default_factory=new_id, min_length=1)
    dependencies: tuple[DependencySpecification, ...] = Field(default=())
    policy_version: str = Field(default="1.0.0")

    @property
    def sha256(self) -> str:
        canonical = "|".join(
            sorted(f"{d.name.lower()}=={d.version_spec}" for d in self.dependencies)
        )
        return sha256_str(canonical)


class GeneratedFile(DomainModel):
    """Single text source file with strict relative-path and content guards."""

    path: str = Field(min_length=1, max_length=255)
    content: str
    is_symlink: bool = False

    @field_validator("path")
    @classmethod
    def _validate_rel_path(cls, value: str) -> str:
        norm = value.replace("\\", "/")
        if "\x00" in norm or _DRIVE_OR_ABS_RE.match(norm):
            raise ValueError(f"Absolute or drive-prefixed path prohibited: {value!r}")
        parts = norm.split("/")
        if any(p in {"", ".", ".."} for p in parts):
            raise ValueError(f"Unsafe path segment in generated file path: {value!r}")
        if norm.lower().endswith((".sh", ".bat", ".cmd", ".ps1", ".exe", ".dll", ".so")):
            raise ValueError(f"Executable script/binary extension prohibited: {value!r}")
        ext = "." + norm.rsplit(".", 1)[-1].lower() if "." in parts[-1] else ""
        if ext not in ALLOWED_EXTENSIONS:
            raise ValueError(f"Unsupported generated file extension: {ext!r}")
        return norm

    @model_validator(mode="after")
    def _reject_symlink_and_binary(self) -> GeneratedFile:
        if self.is_symlink:
            raise ValueError("Symlink declarations are prohibited in generated projects.")
        if "\x00" in self.content:
            raise ValueError("Binary/null-byte content prohibited in generated text files.")
        if len(self.content.encode("utf-8")) > MAX_FILE_BYTES_DEFAULT:
            raise ValueError(f"File '{self.path}' exceeds max size ({MAX_FILE_BYTES_DEFAULT} B).")
        return self

    @property
    def sha256(self) -> str:
        return sha256_str(self.content)


class EntrypointSpecification(DomainModel):
    file_path: str = Field(min_length=1, max_length=255)
    arguments: tuple[str, ...] = Field(default=())


class GeneratedProject(DomainModel):
    """Validated structured project (never executes raw Markdown code blocks)."""

    project_id: str = Field(default_factory=new_id, min_length=1)
    plan_id: str = Field(min_length=1)
    workflow_id: str | None = None
    files: tuple[GeneratedFile, ...] = Field(min_length=1, max_length=MAX_FILES_DEFAULT)
    dependencies: DependencyManifest = Field(default_factory=DependencyManifest)
    entrypoint: EntrypointSpecification
    expected_outputs: tuple[str, ...] = Field(default=("metrics.json",))
    assumptions: tuple[str, ...] = Field(default=())
    limitations: tuple[str, ...] = Field(default=())
    revision: int = Field(default=1, ge=1)
    created_at: datetime = Field(default_factory=utc_now)
    is_mock_generated: bool = False
    is_trusted: bool = False

    @model_validator(mode="after")
    def _validate_project_integrity(self) -> GeneratedProject:
        seen: set[str] = set()
        total_bytes = 0
        for f in self.files:
            if f.path in seen:
                raise ValueError(f"Duplicate file path in generated project: {f.path!r}")
            seen.add(f.path)
            total_bytes += len(f.content.encode("utf-8"))
        if total_bytes > MAX_PROJECT_BYTES_DEFAULT:
            raise ValueError(f"Generated project exceeds max bytes ({MAX_PROJECT_BYTES_DEFAULT}).")
        ep_norm = self.entrypoint.file_path.replace("\\", "/")
        if ep_norm not in seen:
            raise ValueError(f"Entrypoint '{ep_norm}' not found among project files.")
        if not ep_norm.endswith(".py"):
            raise ValueError("Phase 4 execution entrypoint must be a Python (.py) file.")
        return self

    @property
    def project_sha256(self) -> str:
        manifest = "\n".join(sorted(f"{f.path}:{f.sha256}" for f in self.files))
        return sha256_str(f"{self.plan_id}|{self.entrypoint.file_path}|{manifest}")

    @property
    def file_manifest_sha256(self) -> str:
        manifest = "\n".join(sorted(f"{f.path}:{f.sha256}" for f in self.files))
        return sha256_str(manifest)


class StaticAnalysisFinding(DomainModel):
    finding_id: str = Field(default_factory=new_id, min_length=1)
    severity: FindingSeverity
    category: str
    file_path: str
    line: int | None = Field(default=None, ge=1)
    message: str
    blocking: bool = False
    source: str = Field(default="deterministic_ast")


class CodeValidationResult(DomainModel):
    project_id: str
    project_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: ValidationStatus
    findings: tuple[StaticAnalysisFinding, ...] = Field(default=())
    validated_at: datetime = Field(default_factory=utc_now)

    @property
    def has_blocking_findings(self) -> bool:
        return any(f.blocking for f in self.findings)


class CodeReviewFinding(DomainModel):
    finding_id: str = Field(default_factory=new_id, min_length=1)
    severity: FindingSeverity
    category: str
    file_path: str
    line_range: str | None = None
    description: str
    recommendation: str
    source: str = Field(default="llm_review")


class CodeReviewResult(DomainModel):
    project_id: str
    project_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    summary: str
    findings: tuple[CodeReviewFinding, ...] = Field(default=())
    is_mock_review: bool = False
    reviewed_at: datetime = Field(default_factory=utc_now)


class CodeRevision(DomainModel):
    revision_number: int = Field(ge=1)
    project_id: str
    project_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reason: str
    created_at: datetime = Field(default_factory=utc_now)


class GeneratedCodeProvenance(DomainModel):
    project_id: str
    plan_id: str
    project_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_id: str
    prompt_version: str
    is_mock: bool = False
    validation_status: ValidationStatus
    dependency_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: datetime = Field(default_factory=utc_now)


class CodeGenerationTrainingRecord(DomainModel):
    """Future supervised/preference contract (WP4.35; NO training in Phase 4)."""

    record_id: str = Field(default_factory=new_id, min_length=1)
    plan_id: str
    project_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_id: str
    prompt_version: str
    validation_status: ValidationStatus
    execution_succeeded: bool | None = None
    human_verified: bool = False
    training_eligible: bool = False


class DebugTrainingRecord(DomainModel):
    """Future ResearchForge Debugger contract (WP4.36; NO fabricated repairs)."""

    record_id: str = Field(default_factory=new_id, min_length=1)
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    error_category: str
    error_message: str
    repair_succeeded: bool | None = None
    human_verified: bool = False
    training_eligible: bool = False


class PredictorTrainingRecord(DomainModel):
    """Future Experiment Predictor contract (WP4.37; observed outcomes only)."""

    record_id: str = Field(default_factory=new_id, min_length=1)
    config_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    observed_duration_seconds: float | None = Field(default=None, ge=0.0)
    observed_peak_ram_mb: float | None = Field(default=None, ge=0.0)
    completed: bool | None = None
    is_mock: bool = False
