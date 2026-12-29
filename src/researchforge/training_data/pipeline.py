"""Training data lifecycle, license registry, validation, dedup, splitting & readiness."""

from __future__ import annotations

import hashlib
import json
import random
import re
import unicodedata
from collections import defaultdict
from datetime import UTC, datetime

from researchforge.core.errors import SecurityError, WorkflowTransitionError
from researchforge.security.redaction import redact_text
from researchforge.training_data.contracts import (
    ComponentReadinessReport,
    ContaminationFinding,
    DataQualityFinding,
    DatasetAcquisitionApproval,
    DatasetLicense,
    DatasetLifecycleState,
    DatasetSource,
    DatasetSplitManifest,
    IntelligenceComponent,
    LabelOrigin,
    TrainingReadinessStatus,
    TrainingRecord,
)

ALLOWED_DATASET_TRANSITIONS: dict[DatasetLifecycleState, frozenset[DatasetLifecycleState]] = {
    DatasetLifecycleState.PROPOSED: frozenset(
        {DatasetLifecycleState.LICENSE_REVIEW_PENDING, DatasetLifecycleState.REJECTED}
    ),
    DatasetLifecycleState.LICENSE_REVIEW_PENDING: frozenset(
        {DatasetLifecycleState.APPROVED_FOR_ACQUISITION, DatasetLifecycleState.REJECTED}
    ),
    DatasetLifecycleState.APPROVED_FOR_ACQUISITION: frozenset(
        {DatasetLifecycleState.ACQUIRING, DatasetLifecycleState.REJECTED}
    ),
    DatasetLifecycleState.ACQUIRING: frozenset(
        {DatasetLifecycleState.ACQUIRED, DatasetLifecycleState.QUARANTINED}
    ),
    DatasetLifecycleState.ACQUIRED: frozenset(
        {DatasetLifecycleState.NORMALIZING, DatasetLifecycleState.QUARANTINED}
    ),
    DatasetLifecycleState.NORMALIZING: frozenset(
        {DatasetLifecycleState.VALIDATING, DatasetLifecycleState.QUARANTINED}
    ),
    DatasetLifecycleState.VALIDATING: frozenset(
        {DatasetLifecycleState.READY_FOR_REVIEW, DatasetLifecycleState.QUARANTINED}
    ),
    DatasetLifecycleState.QUARANTINED: frozenset(
        {DatasetLifecycleState.VALIDATING, DatasetLifecycleState.REJECTED}
    ),
    DatasetLifecycleState.READY_FOR_REVIEW: frozenset(
        {DatasetLifecycleState.APPROVED_FOR_TRAINING, DatasetLifecycleState.REJECTED}
    ),
    DatasetLifecycleState.APPROVED_FOR_TRAINING: frozenset(
        {DatasetLifecycleState.FROZEN, DatasetLifecycleState.SUPERSEDED}
    ),
    DatasetLifecycleState.FROZEN: frozenset({DatasetLifecycleState.SUPERSEDED}),
    DatasetLifecycleState.SUPERSEDED: frozenset(),
    DatasetLifecycleState.REJECTED: frozenset(),
}

_UNSAFE_EXTS = (".pkl", ".pickle", ".joblib", ".exe", ".dll", ".bat", ".ps1", ".sh")
_INJECTION_RE = re.compile(
    r"(ignore previous instructions|bypass approval|exfiltrate|reveal api.?key|"
    r"system prompt|disable sandbox)",
    re.IGNORECASE,
)

LICENSE_REGISTRY: dict[str, DatasetLicense] = {
    "internal-observed": DatasetLicense(
        spdx_id="internal-observed",
        training_permitted=True,
        research_use_only=True,
        redistribution_permitted=False,
        attribution_required=False,
        notes="Internally executed ResearchForge observation.",
    ),
    "CC-BY-4.0": DatasetLicense(
        spdx_id="CC-BY-4.0",
        training_permitted=True,
        research_use_only=False,
        redistribution_permitted=True,
        attribution_required=True,
    ),
    "Apache-2.0": DatasetLicense(
        spdx_id="Apache-2.0",
        training_permitted=True,
        research_use_only=False,
        redistribution_permitted=True,
        attribution_required=True,
    ),
    "MIT": DatasetLicense(
        spdx_id="MIT",
        training_permitted=True,
        research_use_only=False,
        redistribution_permitted=True,
        attribution_required=True,
    ),
    "unknown": DatasetLicense(
        spdx_id="unknown",
        training_permitted=False,
        research_use_only=True,
        redistribution_permitted=False,
        attribution_required=True,
        notes="Quarantine until license is verified.",
    ),
}

PUBLIC_DATASET_CATALOG: tuple[DatasetSource, ...] = (
    DatasetSource(
        source_id="scifact",
        name="SciFact",
        target_component=IntelligenceComponent.VERIFIER,
        official_url="https://github.com/allenai/scifact",
        version="1.0",
        license=LICENSE_REGISTRY["CC-BY-4.0"],
        approx_records=1409,
        approx_download_mb=35.0,
        notes="Scientific claim verification; acquisition pending approval.",
    ),
    DatasetSource(
        source_id="scidocs",
        name="SciDocs (BEIR subset)",
        target_component=IntelligenceComponent.EMBEDDING,
        official_url="https://github.com/allenai/scidocs",
        version="1.0",
        license=LICENSE_REGISTRY["CC-BY-4.0"],
        approx_records=25657,
        approx_download_mb=136.0,
        notes="Scientific citation/retrieval benchmark; acquisition pending approval.",
    ),
    DatasetSource(
        source_id="qasper",
        name="QASPER",
        target_component=IntelligenceComponent.SCIENTIFIC_LLM,
        official_url="https://allenai.org/data/qasper",
        version="0.3",
        license=LICENSE_REGISTRY["CC-BY-4.0"],
        approx_records=5049,
        approx_download_mb=40.0,
        notes="Evidence-grounded NLP paper QA; acquisition pending approval.",
    ),
    DatasetSource(
        source_id="openml-cc18",
        name="OpenML-CC18 Metadata",
        target_component=IntelligenceComponent.EXPERIMENT_PREDICTOR,
        official_url="https://www.openml.org",
        version="cc18",
        license=LICENSE_REGISTRY["CC-BY-4.0"],
        approx_records=72,
        approx_download_mb=20.0,
        notes="72 tabular classification tasks; acquisition pending approval.",
    ),
    DatasetSource(
        source_id="bugsinpy",
        name="BugsInPy",
        target_component=IntelligenceComponent.DEBUGGER,
        official_url="https://github.com/soarsmu/BugsInPy",
        version="1.0",
        license=LICENSE_REGISTRY["MIT"],
        approx_records=493,
        approx_download_mb=25.0,
        notes="Python bugs metadata only; never execute downloaded patches.",
    ),
)


def validate_dataset_transition(src: DatasetLifecycleState, dst: DatasetLifecycleState) -> None:
    if dst not in ALLOWED_DATASET_TRANSITIONS[src]:
        raise WorkflowTransitionError(f"Illegal dataset lifecycle transition: {src} -> {dst}.")


def verify_acquisition_approval(
    approval: DatasetAcquisitionApproval,
    *,
    requested_url: str,
    requested_bytes: int,
    file_name: str,
) -> None:
    """Fail-closed check for dataset acquisition URL, format, size, and expiry."""
    if not requested_url.startswith("https://"):
        raise SecurityError(f"Non-HTTPS dataset URL rejected: {requested_url!r}")
    if any(file_name.lower().endswith(ext) for ext in _UNSAFE_EXTS):
        raise SecurityError(f"Unsafe dataset artifact format rejected: {file_name!r}")
    if datetime.now(UTC) > approval.expires_at:
        raise SecurityError(f"Dataset acquisition approval {approval.approval_id} expired.")
    if requested_url != approval.source_url:
        raise SecurityError("Acquisition URL does not match approved source URL.")
    if requested_bytes > approval.max_download_bytes:
        raise SecurityError(
            f"Download size {requested_bytes} B exceeds approved limit "
            f"{approval.max_download_bytes} B."
        )


def normalize_and_redact_text(text: str, *, max_chars: int = 8000) -> tuple[str, bool, bool]:
    """Return `(safe_text, had_secret, had_injection_pattern)`."""
    norm = unicodedata.normalize("NFC", text or "")
    norm = "".join(ch for ch in norm if ch in ("\n", "\t") or ord(ch) >= 32)
    norm = " ".join(norm.split())
    redacted = redact_text(norm)
    had_secret = redacted != norm
    had_inj = bool(_INJECTION_RE.search(redacted))
    return redacted[:max_chars], had_secret, had_inj


def record_content_hash(
    *,
    component: IntelligenceComponent,
    source_id: str,
    group_id: str,
    text: str,
    label: str | None,
) -> str:
    payload = json.dumps(
        {
            "component": str(component),
            "source_id": source_id,
            "group_id": group_id,
            "text": text,
            "label": label,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def validate_training_record(
    rec: TrainingRecord,
) -> tuple[TrainingRecord, list[DataQualityFinding]]:
    """Validate license, label, provenance, secrets, and prompt-injection safety."""
    findings: list[DataQualityFinding] = []
    reasons: list[str] = list(rec.quarantine_reasons)

    safe_text, had_secret, had_inj = normalize_and_redact_text(rec.text)
    if had_secret:
        findings.append(
            DataQualityFinding(
                record_id=rec.record_id,
                code="SECRET_DETECTED",
                severity="CRITICAL",
                message="Credential pattern detected and redacted.",
            )
        )
        reasons.append("secret_detected")
    if had_inj:
        findings.append(
            DataQualityFinding(
                record_id=rec.record_id,
                code="PROMPT_INJECTION_PATTERN",
                severity="ERROR",
                message="Untrusted instruction/injection pattern detected.",
            )
        )
        reasons.append("prompt_injection")

    lic = LICENSE_REGISTRY.get(rec.license_spdx, LICENSE_REGISTRY["unknown"])
    if not lic.training_permitted:
        findings.append(
            DataQualityFinding(
                record_id=rec.record_id,
                code="LICENSE_NOT_PERMITTED",
                severity="ERROR",
                message=f"License '{rec.license_spdx}' not cleared for training.",
            )
        )
        reasons.append("license_unresolved")

    if rec.label is None and rec.component != IntelligenceComponent.EXPERIMENT_PREDICTOR:
        findings.append(
            DataQualityFinding(
                record_id=rec.record_id,
                code="MISSING_LABEL",
                severity="WARNING",
                message="Record has no target label.",
            )
        )
        reasons.append("missing_label")

    quarantined = len(reasons) > 0
    eligible = (
        not quarantined
        and not rec.is_mock
        and not rec.is_synthetic
        and rec.label_origin
        in {
            LabelOrigin.HUMAN_VERIFIED,
            LabelOrigin.AUTHORITATIVE_SOURCE,
            LabelOrigin.EXECUTION_VERIFIED,
            LabelOrigin.DETERMINISTICALLY_VERIFIED,
            LabelOrigin.SOURCE_ANNOTATED,
        }
    )
    updated = rec.model_copy(
        update={
            "text": safe_text,
            "quarantined": quarantined,
            "quarantine_reasons": tuple(sorted(set(reasons))),
            "training_eligible": eligible,
        }
    )
    return updated, findings


def deduplicate_training_records(
    records: list[TrainingRecord],
) -> tuple[list[TrainingRecord], dict[str, list[str]]]:
    """Deduplicate exact content hashes while reporting duplicate groups."""
    seen: dict[str, TrainingRecord] = {}
    groups: dict[str, list[str]] = defaultdict(list)
    for r in records:
        groups[r.content_sha256].append(r.record_id)
        if r.content_sha256 not in seen:
            seen[r.content_sha256] = r
    dup_groups = {h: ids for h, ids in groups.items() if len(ids) > 1}
    return list(seen.values()), dup_groups


def group_aware_split(
    records: list[TrainingRecord],
    *,
    component: IntelligenceComponent,
    dataset_version: str = "1.0.0",
    seed: int = 42,
    train_ratio: float = 0.8,
    val_ratio: float = 0.1,
) -> DatasetSplitManifest:
    """Deterministic group-isolated train/val/test split (zero group overlap)."""
    by_group: dict[str, list[TrainingRecord]] = defaultdict(list)
    for r in records:
        by_group[r.group_id].append(r)
    group_ids = sorted(by_group)
    rng = random.Random(seed)
    rng.shuffle(group_ids)

    n = len(group_ids)
    n_train = max(1, int(n * train_ratio)) if n >= 3 else n
    n_val = max(1, int(n * val_ratio)) if n >= 3 else 0
    tr_g = sorted(group_ids[:n_train])
    va_g = sorted(group_ids[n_train : n_train + n_val])
    te_g = sorted(group_ids[n_train + n_val :])

    tr_ids = tuple(sorted(r.record_id for g in tr_g for r in by_group[g]))
    va_ids = tuple(sorted(r.record_id for g in va_g for r in by_group[g]))
    te_ids = tuple(sorted(r.record_id for g in te_g for r in by_group[g]))
    overlap = len((set(tr_g) & set(va_g)) | (set(tr_g) & set(te_g)) | (set(va_g) & set(te_g)))
    digest = hashlib.sha256(
        json.dumps(
            {
                "version": dataset_version,
                "component": str(component),
                "seed": seed,
                "tr": list(tr_ids),
                "va": list(va_ids),
                "te": list(te_ids),
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    return DatasetSplitManifest(
        dataset_version=dataset_version,
        component=component,
        seed=seed,
        train_ids=tr_ids,
        val_ids=va_ids,
        test_ids=te_ids,
        train_groups=tuple(tr_g),
        val_groups=tuple(va_g),
        test_groups=tuple(te_g),
        overlap_count=overlap,
        manifest_sha256=digest,
    )


def detect_split_contamination(split: DatasetSplitManifest) -> list[ContaminationFinding]:
    findings: list[ContaminationFinding] = []
    tr_g, va_g, te_g = set(split.train_groups), set(split.val_groups), set(split.test_groups)
    g_overlap = sorted((tr_g & va_g) | (tr_g & te_g) | (va_g & te_g))
    if g_overlap:
        findings.append(
            ContaminationFinding(
                code="GROUP_LEAKAGE",
                detail="Correlated group(s) appear in multiple splits.",
                overlapping_ids=tuple(g_overlap),
            )
        )
    tr_i, va_i, te_i = set(split.train_ids), set(split.val_ids), set(split.test_ids)
    i_overlap = sorted((tr_i & va_i) | (tr_i & te_i) | (va_i & te_i))
    if i_overlap:
        findings.append(
            ContaminationFinding(
                code="RECORD_LEAKAGE",
                detail="Record ID(s) appear in multiple splits.",
                overlapping_ids=tuple(i_overlap),
            )
        )
    return findings


def cohens_kappa(labels_a: list[str], labels_b: list[str]) -> float | None:
    """Compute Cohen's kappa only when genuine paired annotations exist."""
    if not labels_a or len(labels_a) != len(labels_b):
        return None
    n = len(labels_a)
    po = sum(1 for a, b in zip(labels_a, labels_b, strict=True) if a == b) / n
    classes = set(labels_a) | set(labels_b)
    pe = sum((labels_a.count(c) / n) * (labels_b.count(c) / n) for c in classes)
    if abs(1.0 - pe) <= 1e-12:
        return None
    return round((po - pe) / (1.0 - pe), 6)


_TARGETS: dict[IntelligenceComponent, tuple[int, str]] = {
    IntelligenceComponent.ROUTER: (500, "Logistic/linear contextual classifier"),
    IntelligenceComponent.VERIFIER: (1000, "DeBERTa/SciBERT NLI encoder (GPU recommended)"),
    IntelligenceComponent.EXPERIMENT_PREDICTOR: (200, "Ridge / RandomForest tabular baseline"),
    IntelligenceComponent.DEBUGGER: (500, "Hybrid rule + BM25 failure retrieval baseline"),
    IntelligenceComponent.EMBEDDING: (2000, "BGE-small-en-v1.5 / MiniLM bi-encoder"),
    IntelligenceComponent.SCIENTIFIC_LLM: (1000, "QLoRA adapter on small open model (remote GPU)"),
}


def assess_component_readiness(
    component: IntelligenceComponent,
    records: list[TrainingRecord],
) -> ComponentReadinessReport:
    """Honest readiness assessment (never claims ready on small local observations)."""
    comp_recs = [r for r in records if r.component == component]
    eligible = sum(1 for r in comp_recs if r.training_eligible)
    synthetic = sum(1 for r in comp_recs if r.is_synthetic)
    observed = sum(1 for r in comp_recs if not r.is_synthetic and not r.is_mock)
    human = sum(1 for r in comp_recs if r.human_reviewed)
    target_min, baseline = _TARGETS[component]

    blockers: list[str] = []
    if eligible == 0:
        status = TrainingReadinessStatus.ACQUISITION_PENDING
        blockers.append("Zero training-eligible records available; acquisition/review required.")
    elif eligible < target_min:
        status = TrainingReadinessStatus.INSUFFICIENT_TRAINING_DATA
        blockers.append(f"Only {eligible} eligible record(s) vs recommended minimum {target_min}.")
    elif human == 0 and component in {
        IntelligenceComponent.VERIFIER,
        IntelligenceComponent.SCIENTIFIC_LLM,
    }:
        status = TrainingReadinessStatus.PILOT_TRAINING_DATA_READY
        blockers.append("No human-reviewed gold labels yet.")
    else:
        status = TrainingReadinessStatus.TRAINING_DATA_READY
    return ComponentReadinessReport(
        component=component,
        status=status,
        total_records=len(comp_recs),
        eligible_records=eligible,
        target_minimum=target_min,
        synthetic_records=synthetic,
        observed_records=observed,
        human_reviewed_records=human,
        recommended_baseline=baseline,
        blockers=tuple(blockers),
    )
