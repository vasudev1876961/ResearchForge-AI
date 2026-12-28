"""Bounded repair lifecycle, DebugRepairAgent, safe patching & verification (WP6.13-WP6.21)."""

from __future__ import annotations

import ast
import difflib
import hashlib
from pathlib import Path

from researchforge.codegen.dependencies import is_import_allowed
from researchforge.core.errors import SecurityError, WorkflowTransitionError
from researchforge.debugging.contracts import (
    DiagnosisResult,
    FailureCategory,
    FailureRecord,
    RepairBudget,
    RepairOutcomeClass,
    RepairPolicyClass,
    RepairProposal,
    RepairStatus,
    RepairValidationResult,
)

ALLOWED_REPAIR_TRANSITIONS: dict[RepairStatus, frozenset[RepairStatus]] = {
    RepairStatus.FAILURE_OBSERVED: frozenset(
        {RepairStatus.EVIDENCE_COLLECTED, RepairStatus.TERMINATED}
    ),
    RepairStatus.EVIDENCE_COLLECTED: frozenset(
        {RepairStatus.DIAGNOSIS_COMPLETED, RepairStatus.TERMINATED}
    ),
    RepairStatus.DIAGNOSIS_COMPLETED: frozenset(
        {
            RepairStatus.REPAIR_PROPOSED,
            RepairStatus.REPAIR_REJECTED,
            RepairStatus.BUDGET_EXCEEDED,
            RepairStatus.TERMINATED,
        }
    ),
    RepairStatus.REPAIR_PROPOSED: frozenset(
        {RepairStatus.REPAIR_VALIDATED, RepairStatus.REPAIR_REJECTED, RepairStatus.TERMINATED}
    ),
    RepairStatus.REPAIR_VALIDATED: frozenset(
        {RepairStatus.AWAITING_APPROVAL, RepairStatus.REPAIR_REJECTED, RepairStatus.TERMINATED}
    ),
    RepairStatus.AWAITING_APPROVAL: frozenset(
        {RepairStatus.APPROVED, RepairStatus.REPAIR_REJECTED, RepairStatus.TERMINATED}
    ),
    RepairStatus.APPROVED: frozenset({RepairStatus.RETRY_QUEUED, RepairStatus.TERMINATED}),
    RepairStatus.RETRY_QUEUED: frozenset(
        {RepairStatus.RETRY_RUNNING, RepairStatus.BUDGET_EXCEEDED, RepairStatus.TERMINATED}
    ),
    RepairStatus.RETRY_RUNNING: frozenset(
        {RepairStatus.REPAIR_VERIFIED, RepairStatus.REPAIR_FAILED, RepairStatus.TERMINATED}
    ),
    RepairStatus.REPAIR_VERIFIED: frozenset(),
    RepairStatus.REPAIR_FAILED: frozenset(
        {RepairStatus.DIAGNOSIS_COMPLETED, RepairStatus.BUDGET_EXCEEDED, RepairStatus.TERMINATED}
    ),
    RepairStatus.REPAIR_REJECTED: frozenset(),
    RepairStatus.BUDGET_EXCEEDED: frozenset(),
    RepairStatus.TERMINATED: frozenset(),
}

_BLOCKED_PATH_MARKERS = ("src/researchforge", "security", "policies", "docker/", "pyproject.toml")


def validate_repair_transition(src: RepairStatus, dst: RepairStatus) -> None:
    if dst not in ALLOWED_REPAIR_TRANSITIONS[src]:
        raise WorkflowTransitionError(f"Illegal repair transition: {src} -> {dst}.")


def sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _validate_target_path(workspace_dir: Path, rel_path: str) -> Path:
    norm = rel_path.replace("\\", "/")
    if norm.startswith("/") or ".." in norm.split("/") or "\x00" in norm:
        raise SecurityError(f"Unsafe repair target path rejected: {rel_path!r}")
    if any(norm.startswith(m) or f"/{m}" in norm for m in _BLOCKED_PATH_MARKERS):
        raise SecurityError(f"Modification of platform/security file prohibited: {rel_path!r}")
    root = workspace_dir.resolve()
    target = (root / rel_path).resolve()
    if root not in target.parents:
        raise SecurityError(f"Repair path escapes workspace root: {rel_path!r}")
    if target.is_symlink():
        raise SecurityError(f"Symlink repair target rejected: {rel_path!r}")
    return target


def validate_repair_proposal(
    proposal: RepairProposal,
    *,
    workspace_dir: Path,
    budget: RepairBudget | None = None,
) -> RepairValidationResult:
    """Validate hash, path safety, binary/size limits, Python AST, and dependency allowlist."""
    lim = budget or RepairBudget()
    checks: list[str] = []
    blockers: list[str] = []

    if proposal.policy_class == RepairPolicyClass.SECURITY_SENSITIVE:
        blockers.append("Security-sensitive repair cannot be auto-applied.")
    else:
        checks.append("policy_class_allowed")

    try:
        target = _validate_target_path(workspace_dir, proposal.target_file)
        checks.append("safe_path")
    except SecurityError as exc:
        return RepairValidationResult(
            proposal_id=proposal.proposal_id,
            valid=False,
            checks_passed=tuple(checks),
            blocking_issues=(str(exc),),
        )

    if "\x00" in proposal.proposed_content:
        blockers.append("Binary/null-byte content rejected in source patch.")
    else:
        checks.append("text_only")

    patch_bytes = len(proposal.proposed_content.encode("utf-8"))
    if patch_bytes > lim.max_patch_bytes:
        blockers.append(
            f"Patch size {patch_bytes} B exceeds max_patch_bytes={lim.max_patch_bytes}."
        )
    else:
        checks.append("patch_size_within_budget")

    if not target.exists():
        blockers.append(f"Original target file does not exist: {proposal.target_file}")
        return RepairValidationResult(
            proposal_id=proposal.proposal_id,
            valid=False,
            checks_passed=tuple(checks),
            blocking_issues=tuple(blockers),
        )

    orig_text = target.read_text(encoding="utf-8")
    actual_orig_hash = sha256_text(orig_text)
    if actual_orig_hash != proposal.original_sha256:
        blockers.append("Stale patch: original file SHA-256 does not match proposal.")
    else:
        checks.append("original_hash_verified")

    if sha256_text(proposal.proposed_content) != proposal.proposed_sha256:
        blockers.append("Proposed content SHA-256 mismatch.")
    else:
        checks.append("proposed_hash_verified")

    if target.suffix == ".py":
        try:
            tree = ast.parse(proposal.proposed_content, filename=proposal.target_file)
            checks.append("ast_syntax_valid")
            imports: list[str] = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports.extend(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imports.append(node.module.split(".")[0])
            disallowed = {imp for imp in imports if not is_import_allowed(imp)}
            if disallowed:
                blockers.append(f"Disallowed imports detected: {sorted(disallowed)}")
            else:
                checks.append("dependency_allowlist_ok")
        except SyntaxError as exc:
            blockers.append(f"Proposed Python syntax invalid: {exc}")

    diff = "".join(
        difflib.unified_diff(
            orig_text.splitlines(keepends=True),
            proposal.proposed_content.splitlines(keepends=True),
            fromfile=f"a/{proposal.target_file}",
            tofile=f"b/{proposal.target_file}",
        )
    )
    return RepairValidationResult(
        proposal_id=proposal.proposal_id,
        valid=len(blockers) == 0,
        checks_passed=tuple(checks),
        blocking_issues=tuple(blockers),
        diff_text=diff,
    )


def apply_patch_in_workspace(
    proposal: RepairProposal,
    *,
    workspace_dir: Path,
    budget: RepairBudget | None = None,
) -> RepairValidationResult:
    """Validate and atomically apply a patch inside an isolated experiment workspace only."""
    res = validate_repair_proposal(proposal, workspace_dir=workspace_dir, budget=budget)
    if not res.valid:
        return res
    target = _validate_target_path(workspace_dir, proposal.target_file)
    target.write_text(proposal.proposed_content, encoding="utf-8")
    return res


def classify_repair_policy(category: FailureCategory) -> RepairPolicyClass:
    if category in {FailureCategory.SECURITY_POLICY, FailureCategory.AUTHORIZATION}:
        return RepairPolicyClass.SECURITY_SENSITIVE
    if category == FailureCategory.CONFIGURATION:
        return RepairPolicyClass.CONFIGURATION_CORRECTION
    if category in {
        FailureCategory.EXECUTION_TIMEOUT,
        FailureCategory.EXECUTION_MEMORY,
        FailureCategory.EXECUTION_RESOURCE,
    }:
        return RepairPolicyClass.RESOURCE_CONFIGURATION_CHANGE
    if category == FailureCategory.SCIENTIFIC_DATA:
        return RepairPolicyClass.SCIENTIFIC_METHODOLOGY_CHANGE
    return RepairPolicyClass.MECHANICAL_PATCH


class DebugRepairAgent:
    """Deterministic/mock-capable repair proposal generator (never runs shell commands)."""

    def propose_repair(
        self,
        *,
        failure: FailureRecord,
        diagnosis: DiagnosisResult,
        target_file: str,
        original_content: str,
        proposed_content: str | None = None,
        justification: str | None = None,
        is_mock: bool = False,
    ) -> RepairProposal | None:
        """Return a structured proposal, or None if policy forbids repair or abstained."""
        if diagnosis.abstained:
            return None
        policy_cls = classify_repair_policy(diagnosis.primary_category)
        if policy_cls == RepairPolicyClass.SECURITY_SENSITIVE:
            return None
        if proposed_content is None:
            return None
        return RepairProposal(
            failure_id=failure.failure_id,
            diagnosis_id=diagnosis.diagnosis_id,
            target_file=target_file,
            original_sha256=sha256_text(original_content),
            proposed_content=proposed_content,
            proposed_sha256=sha256_text(proposed_content),
            policy_class=policy_cls,
            justification=justification
            or f"Targeted repair addressing diagnosed category {diagnosis.primary_category}.",
            expected_behavioral_change=(
                "Resolve diagnosed error while preserving scientific protocol."
            ),
            scientific_implications=(
                "Requires renewed scientific plan approval."
                if policy_cls == RepairPolicyClass.SCIENTIFIC_METHODOLOGY_CHANGE
                else "Preserves existing dataset, split, and metric definitions."
            ),
            required_validations=(
                "original_hash_verified",
                "safe_path",
                "ast_syntax_valid",
                "dependency_allowlist_ok",
                "execution_approval",
            ),
            requires_renewed_plan_approval=(
                policy_cls
                in {
                    RepairPolicyClass.SCIENTIFIC_METHODOLOGY_CHANGE,
                    RepairPolicyClass.RESOURCE_CONFIGURATION_CHANGE,
                }
            ),
            requires_execution_approval=True,
            is_mock=is_mock,
        )


def verify_repair_outcome(
    *,
    original_signature_sha256: str,
    retry_succeeded: bool,
    metrics_verified: bool | None,
    retry_signature_sha256: str | None = None,
    introduced_regression: bool = False,
) -> RepairOutcomeClass:
    """Distinguish verified scientific repair from mere exit-code recovery."""
    if retry_succeeded:
        if introduced_regression:
            return RepairOutcomeClass.REPAIR_INTRODUCED_REGRESSION
        if metrics_verified is True:
            return RepairOutcomeClass.VERIFIED_REPAIR
        return RepairOutcomeClass.EXECUTION_RECOVERED_BUT_SCIENTIFIC_VALIDATION_FAILED
    if retry_signature_sha256 is None:
        return RepairOutcomeClass.INSUFFICIENT_EVIDENCE
    if retry_signature_sha256 == original_signature_sha256:
        return RepairOutcomeClass.ORIGINAL_FAILURE_PERSISTED
    return RepairOutcomeClass.FAILURE_CHANGED
