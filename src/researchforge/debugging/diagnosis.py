"""Deterministic failure evidence collection, signatures, and rule-based diagnosis."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from researchforge.debugging.contracts import (
    DiagnosisConfidence,
    DiagnosisResult,
    FailureCategory,
    FailureEvidence,
    FailureRecord,
    FailureSignature,
    RootCauseCandidate,
)
from researchforge.security.redaction import redact_text

_MAX_EXCERPT_CHARS = 4000
_EXC_RE = re.compile(
    r"\b(SyntaxError|IndentationError|NameError|ImportError|ModuleNotFoundError|"
    r"TypeError|ValueError|KeyError|IndexError|ZeroDivisionError|MemoryError|"
    r"FileNotFoundError|PermissionError|TimeoutError|OSError|RuntimeError)\b"
)
_FRAME_RE = re.compile(r'File\s+"([^"]+)",\s+line\s+\d+,\s+in\s+([A-Za-z_][A-Za-z0-9_]*)')
_PATH_NOISE_RE = re.compile(r"[A-Za-z]:\\[^\s'\"]+|/[^\s'\"]+")
_HEX_ADDR_RE = re.compile(r"0x[0-9a-fA-F]+")
_LINE_NUM_RE = re.compile(r"\bline\s+\d+\b", re.IGNORECASE)


def _bound_and_redact(raw: str, limit: int = _MAX_EXCERPT_CHARS) -> tuple[str, bool]:
    cleaned = redact_text(raw or "")
    if len(cleaned) <= limit:
        return cleaned, False
    return cleaned[:limit] + "\n...[TRUNCATED]...", True


def collect_failure_evidence(
    *,
    exit_code: int | None = None,
    execution_stage: str = "execution",
    stdout: str = "",
    stderr: str = "",
    static_findings: tuple[str, ...] = (),
    metric_discrepancies: dict[str, float] | None = None,
    artifact_hashes: dict[str, str] | None = None,
    telemetry: dict[str, Any] | None = None,
) -> FailureEvidence:
    """Redact and bound raw runtime outputs as untrusted diagnostic evidence."""
    out_s, t1 = _bound_and_redact(stdout)
    err_s, t2 = _bound_and_redact(stderr)
    tb = err_s if "Traceback" in err_s else ""
    return FailureEvidence(
        exit_code=exit_code,
        execution_stage=execution_stage,
        stdout_excerpt=out_s,
        stderr_excerpt=err_s,
        traceback_excerpt=tb,
        static_findings=static_findings,
        metric_discrepancies=dict(metric_discrepancies or {}),
        artifact_hashes=dict(artifact_hashes or {}),
        telemetry=dict(telemetry or {}),
        is_untrusted_text=True,
        truncated=t1 or t2,
    )


def _normalize_message(text: str) -> str:
    s = _PATH_NOISE_RE.sub("<PATH>", text)
    s = _HEX_ADDR_RE.sub("<ADDR>", s)
    s = _LINE_NUM_RE.sub("line <N>", s)
    s = " ".join(s.split())
    return s[:200].lower()


def build_failure_signature(
    category: FailureCategory,
    evidence: FailureEvidence,
    *,
    summary: str = "",
) -> FailureSignature:
    """Create a deterministic normalized signature without unstable timestamps or paths."""
    combined = "\n".join(
        filter(None, [evidence.traceback_excerpt, evidence.stderr_excerpt, summary])
    )
    exc_match = _EXC_RE.search(combined)
    exc_type = exc_match.group(1) if exc_match else "none"
    frames = tuple(
        f"{p.replace('\\', '/').split('/')[-1]}:{fn}" for p, fn in _FRAME_RE.findall(combined)[:6]
    )
    last_line = next((ln.strip() for ln in reversed(combined.splitlines()) if ln.strip()), summary)
    norm_msg = _normalize_message(last_line)
    payload = "|".join(
        [str(category), exc_type, evidence.execution_stage, norm_msg, ",".join(frames)]
    )
    return FailureSignature(
        signature_sha256=hashlib.sha256(payload.encode("utf-8")).hexdigest(),
        category=category,
        exception_type=exc_type,
        execution_stage=evidence.execution_stage,
        normalized_message=norm_msg,
        normalized_frames=frames,
    )


def is_repeated_signature(
    signature: FailureSignature,
    previous_signatures: list[FailureSignature],
    *,
    max_repeats: int = 1,
) -> bool:
    """Detect repeated identical failure signatures to stop no-progress loops."""
    count = sum(
        1 for prev in previous_signatures if prev.signature_sha256 == signature.signature_sha256
    )
    return count >= max_repeats


_PERMITTED_ACTIONS: dict[FailureCategory, tuple[str, ...]] = {
    FailureCategory.CONFIGURATION: ("correct_configuration", "request_missing_info"),
    FailureCategory.SOURCE_CODE: ("propose_source_patch", "request_additional_evidence"),
    FailureCategory.SCIENTIFIC_DATA: ("request_additional_evidence", "stop_execution"),
    FailureCategory.NUMERICAL: ("propose_source_patch", "recommend_compatible_algorithm"),
    FailureCategory.EXECUTION_TIMEOUT: ("recommend_smaller_workload", "stop_execution"),
    FailureCategory.EXECUTION_MEMORY: ("recommend_smaller_workload", "stop_execution"),
    FailureCategory.EXECUTION_RESOURCE: ("recommend_smaller_workload", "stop_execution"),
    FailureCategory.EXECUTION_BACKEND: ("request_additional_evidence", "stop_execution"),
    FailureCategory.SECURITY_POLICY: ("stop_execution",),
    FailureCategory.AUTHORIZATION: ("request_renewed_approval", "stop_execution"),
    FailureCategory.EVALUATION: ("request_additional_evidence", "propose_source_patch"),
    FailureCategory.UNKNOWN: ("request_additional_evidence", "stop_execution"),
    FailureCategory.INSUFFICIENT_EVIDENCE: ("request_additional_evidence", "stop_execution"),
}


def permitted_actions_for_category(category: FailureCategory) -> tuple[str, ...]:
    """Return allowed remediation actions; security/authorization always fail closed."""
    return _PERMITTED_ACTIONS.get(category, ("stop_execution",))


def diagnose_failure(failure: FailureRecord) -> DiagnosisResult:
    """Evidence-backed deterministic rule diagnosis with explicit uncertainty and abstention."""
    ev = failure.evidence
    text = f"{failure.summary}\n{ev.stderr_excerpt}\n{ev.stdout_excerpt}".lower()
    candidates: list[RootCauseCandidate] = []

    # 1. Security / Authorization (fail closed — highest priority)
    if any(
        kw in text
        for kw in ("approval", "replay", "expired approval", "readiness", "symlink", "unauthorized")
    ) or failure.category in {FailureCategory.AUTHORIZATION, FailureCategory.SECURITY_POLICY}:
        cat = (
            FailureCategory.SECURITY_POLICY
            if any(k in text for k in ("symlink", "policy", "static", "sandbox", "escape"))
            or failure.category == FailureCategory.SECURITY_POLICY
            else FailureCategory.AUTHORIZATION
        )
        candidates.append(
            RootCauseCandidate(
                cause="Security policy or execution authorization check rejected the request.",
                category=cat,
                confidence=DiagnosisConfidence.HIGH,
                supporting_evidence=("Policy or approval error detected in failure record/logs.",),
                recommended_action="stop_execution"
                if cat == FailureCategory.SECURITY_POLICY
                else "request_renewed_approval",
            )
        )

    # 2. Timeout
    if (
        "timed out" in text
        or "timeout" in text
        or failure.category == FailureCategory.EXECUTION_TIMEOUT
    ):
        candidates.append(
            RootCauseCandidate(
                cause="Execution exceeded the approved wall-clock timeout limit.",
                category=FailureCategory.EXECUTION_TIMEOUT,
                confidence=DiagnosisConfidence.HIGH
                if ev.telemetry.get("duration_seconds") is not None
                else DiagnosisConfidence.MEDIUM,
                supporting_evidence=("Timeout signal observed.",),
                missing_evidence=()
                if ev.telemetry.get("duration_seconds") is not None
                else ("Measured stage durations unavailable.",),
                recommended_action="recommend_smaller_workload",
            )
        )

    # 3. Exit code 137 / Memory exhaustion (never assume exit code alone proves OOM)
    if ev.exit_code == 137 or "memoryerror" in text or "oom" in text:
        has_oom_confirm = (
            "memoryerror" in text or "oom" in text or bool(ev.telemetry.get("oom_killed"))
        )
        candidates.append(
            RootCauseCandidate(
                cause="Possible container memory exhaustion (SIGKILL / exit 137).",
                category=FailureCategory.EXECUTION_MEMORY,
                confidence=DiagnosisConfidence.HIGH
                if has_oom_confirm
                else DiagnosisConfidence.MEDIUM,
                supporting_evidence=(
                    f"exit_code={ev.exit_code}"
                    if ev.exit_code is not None
                    else "MemoryError text observed",
                ),
                contradictory_evidence=(),
                missing_evidence=()
                if has_oom_confirm
                else (
                    "Peak memory cgroup OOM event not directly confirmed; "
                    "SIGKILL may have another cause.",
                ),
                recommended_action="recommend_smaller_workload",
            )
        )

    # 4. Syntax / Name / Import errors
    if "syntaxerror" in text or "indentationerror" in text:
        candidates.append(
            RootCauseCandidate(
                cause="Python syntax or indentation error prevents parsing/execution.",
                category=FailureCategory.SOURCE_CODE,
                confidence=DiagnosisConfidence.HIGH,
                supporting_evidence=("SyntaxError/IndentationError in traceback.",),
                recommended_action="propose_source_patch",
            )
        )
    if "nameerror" in text:
        candidates.append(
            RootCauseCandidate(
                cause="Reference to an undefined variable or identifier.",
                category=FailureCategory.SOURCE_CODE,
                confidence=DiagnosisConfidence.HIGH,
                supporting_evidence=("NameError in traceback.",),
                recommended_action="propose_source_patch",
            )
        )
    if "modulenotfounderror" in text or "importerror" in text:
        candidates.append(
            RootCauseCandidate(
                cause="Missing or disallowed Python module import.",
                category=FailureCategory.SOURCE_CODE,
                confidence=DiagnosisConfidence.MEDIUM,
                supporting_evidence=("ImportError/ModuleNotFoundError detected.",),
                missing_evidence=("Dependency allowlist compatibility check required.",),
                recommended_action="propose_source_patch",
            )
        )

    # 5. Shape / Dimension / Invalid label / Data errors
    if "shape" in text or "dimension" in text or "inconsistent numbers of samples" in text:
        candidates.append(
            RootCauseCandidate(
                cause="Array shape or feature dimension mismatch between inputs.",
                category=FailureCategory.SCIENTIFIC_DATA,
                confidence=DiagnosisConfidence.MEDIUM,
                supporting_evidence=("Shape/dimension error reported.",),
                recommended_action="propose_source_patch",
            )
        )
    if "nan" in text or "inf" in text or "non-finite" in text:
        candidates.append(
            RootCauseCandidate(
                cause="Non-finite (NaN or Inf) numerical values encountered.",
                category=FailureCategory.NUMERICAL,
                confidence=DiagnosisConfidence.MEDIUM,
                supporting_evidence=("NaN/Inf/non-finite keyword observed.",),
                recommended_action="propose_source_patch",
            )
        )
    if "invalid label" in text or "unknown label" in text or "least populated class" in text:
        candidates.append(
            RootCauseCandidate(
                cause="Invalid target labels or insufficient class samples for stratified split.",
                category=FailureCategory.SCIENTIFIC_DATA,
                confidence=DiagnosisConfidence.MEDIUM,
                supporting_evidence=("Label/stratification error reported.",),
                recommended_action="request_additional_evidence",
            )
        )

    # 6. Configuration / Hyperparameter errors
    if (
        "unsupported hyperparameter" in text
        or "invalid hyperparameter" in text
        or "unknown or unapproved" in text
        or "hyperparameter" in text
    ):
        candidates.append(
            RootCauseCandidate(
                cause="Invalid or unsupported experiment configuration/hyperparameter.",
                category=FailureCategory.CONFIGURATION,
                confidence=DiagnosisConfidence.HIGH,
                supporting_evidence=("Hyperparameter or registry validation failure detected.",),
                recommended_action="correct_configuration",
            )
        )

    # 7. Evaluation / Artifact / Probability errors
    if ev.metric_discrepancies or "metric mismatch" in text or "discrepanc" in text:
        candidates.append(
            RootCauseCandidate(
                cause="Container-reported metrics disagree with independent host recomputation.",
                category=FailureCategory.EVALUATION,
                confidence=DiagnosisConfidence.HIGH,
                supporting_evidence=(f"Metric discrepancies: {ev.metric_discrepancies}",),
                recommended_action="request_additional_evidence",
            )
        )
    if "probability" in text and ("sums to" in text or "invalid" in text or "bounds" in text):
        candidates.append(
            RootCauseCandidate(
                cause=(
                    "Exported probability distribution failed dimension, bound, "
                    "or normalization checks."
                ),
                category=FailureCategory.NUMERICAL,
                confidence=DiagnosisConfidence.HIGH,
                supporting_evidence=("Probability validation failure observed.",),
                recommended_action="propose_source_patch",
            )
        )
    if "missing artifact" in text or "filenotfounderror" in text:
        candidates.append(
            RootCauseCandidate(
                cause="Expected output or input artifact file is missing.",
                category=FailureCategory.EVALUATION,
                confidence=DiagnosisConfidence.MEDIUM,
                supporting_evidence=("Missing file/artifact indicator observed.",),
                recommended_action="request_additional_evidence",
            )
        )

    # Abstain honestly when evidence is insufficient or unknown
    if not candidates:
        has_any_text = bool(
            ev.stderr_excerpt.strip() or ev.stdout_excerpt.strip() or ev.exit_code is not None
        )
        cat = FailureCategory.UNKNOWN if has_any_text else FailureCategory.INSUFFICIENT_EVIDENCE
        return DiagnosisResult(
            failure_id=failure.failure_id,
            primary_category=cat,
            overall_confidence=DiagnosisConfidence.INSUFFICIENT,
            candidates=(),
            permitted_actions=permitted_actions_for_category(cat),
            abstained=True,
        )

    primary = candidates[0]
    return DiagnosisResult(
        failure_id=failure.failure_id,
        primary_category=primary.category,
        overall_confidence=primary.confidence,
        candidates=tuple(candidates),
        permitted_actions=permitted_actions_for_category(primary.category),
        abstained=False,
    )
