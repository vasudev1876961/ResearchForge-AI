"""Phase 10.2/10.2.1 Scientific Verifier schema, candidate registry & hybrid inference."""

from __future__ import annotations

from typing import Any

from researchforge.training.contracts import (
    ModelRegistryEntry,
    VerifierInferenceRequest,
    VerifierInferenceResult,
)

VERIFIER_FEATURE_SCHEMA_VERSION = "1.1.0"
VERIFIER_LABELS: tuple[str, ...] = ("SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE")

# Full candidate registry including deterministic lexical baseline & all LR variants
VERIFIER_CANDIDATES: tuple[dict[str, Any], ...] = (
    {"name": "v0_deterministic_lexical", "family": "v0_deterministic_lexical", "params": {}},
    {
        "name": "dummy_majority",
        "family": "dummy_majority",
        "params": {"strategy": "most_frequent"},
    },
    {
        "name": "tfidf_logreg_c0.1",
        "family": "tfidf_logreg",
        "params": {"C": 0.1, "max_iter": 1000, "class_weight": "balanced"},
    },
    {
        "name": "tfidf_logreg_c1",
        "family": "tfidf_logreg",
        "params": {"C": 1.0, "max_iter": 1000, "class_weight": "balanced"},
    },
    {
        "name": "tfidf_logreg_c10",
        "family": "tfidf_logreg",
        "params": {"C": 10.0, "max_iter": 1000, "class_weight": None},
    },
    {
        "name": "tfidf_linsvm_c1",
        "family": "tfidf_linear_svm",
        "params": {"C": 1.0, "class_weight": "balanced"},
    },
    {
        "name": "tfidf_sgd_log",
        "family": "tfidf_sgd",
        "params": {"loss": "log_loss", "alpha": 1e-4, "max_iter": 30},
    },
)

VERIFIER_PHASE10_2_CANDIDATE_NAMES: tuple[str, ...] = (
    "dummy_majority",
    "tfidf_logreg_c1",
    "tfidf_logreg_c10",
    "tfidf_linsvm_c1",
    "tfidf_sgd_log",
)

VERIFIER_ACTIVE_CANDIDATES: tuple[dict[str, Any], ...] = tuple(
    c for c in VERIFIER_CANDIDATES if c["name"] in VERIFIER_PHASE10_2_CANDIDATE_NAMES
)

VERIFIER_SHORTCUT_MODES: tuple[str, ...] = (
    "majority",
    "claim_only",
    "evidence_only",
    "joint_claim_evidence",
)


def resolve_verifier_candidates(candidate_set: str = "full") -> tuple[dict[str, Any], ...]:
    """Single source of truth for dry-run and execution candidate selection."""
    if candidate_set == "full":
        return VERIFIER_CANDIDATES
    if candidate_set == "phase10_2":
        return VERIFIER_ACTIVE_CANDIDATES
    raise ValueError(f"Unknown verifier candidate_set: {candidate_set!r}")


def build_verifier_dry_run_plan(
    *,
    n_records: int = 868,
    n_folds: int = 5,
    candidate_set: str = "phase10_2",
    split_policy: str = "official_train_only_claim_grouped",
) -> dict[str, Any]:
    """Compute exact candidate x fold fit count from the shared registry."""
    candidates = resolve_verifier_candidates(candidate_set)
    total_fits = len(candidates) * n_folds
    return {
        "component": "SCIENTIFIC_VERIFIER",
        "feature_schema_version": VERIFIER_FEATURE_SCHEMA_VERSION,
        "candidate_set": candidate_set,
        "candidate_names": [str(c["name"]) for c in candidates],
        "records": n_records,
        "labels": list(VERIFIER_LABELS),
        "candidates": len(candidates),
        "folds_grouped": n_folds,
        "total_planned_fits": total_fits,
        "estimated_cpu_seconds": round(total_fits * 0.4, 1),
        "estimated_storage_mb": 12.0,
        "split_policy": split_policy,
        "protocol": (
            "Official SciFact train-only (868 records) grouped by claim_id; "
            "official dev (321 records) and frozen 60-case benchmark held out."
        ),
    }


def verifier_fallback_infer(request: VerifierInferenceRequest) -> VerifierInferenceResult:
    """Honest deterministic fallback when no learned verifier model is promoted."""
    c = request.claim_text.strip().lower()
    e = request.evidence_text.strip().lower()
    if c and e and c in e:
        return VerifierInferenceResult(
            predicted_label="SUPPORTED",
            confidence=None,
            abstained=False,
            model_version="v0_deterministic_lexical",
            source_doc_id=request.source_doc_id,
            rationale="Exact claim substring found in evidence passage.",
        )
    return VerifierInferenceResult(
        predicted_label="INSUFFICIENT_EVIDENCE",
        confidence=None,
        abstained=True,
        model_version="v0_deterministic_lexical",
        source_doc_id=request.source_doc_id,
        rationale="No promoted learned verifier available; lexical baseline abstained.",
    )


def verifier_infer(
    request: VerifierInferenceRequest,
    *,
    model_entry: ModelRegistryEntry | None = None,
    deterministic_override: VerifierInferenceResult | None = None,
) -> VerifierInferenceResult:
    """Hybrid deterministic-first verifier inference; never overrides authoritative checks."""
    if deterministic_override is not None:
        return deterministic_override
    if model_entry is None or not model_entry.is_promoted:
        return verifier_fallback_infer(request)
    return VerifierInferenceResult(
        predicted_label="INSUFFICIENT_EVIDENCE",
        confidence=None,
        abstained=True,
        model_version=model_entry.version,
        source_doc_id=request.source_doc_id,
        rationale=(
            "Learned verifier artifact not loaded in host process; "
            "raw probabilities are uncalibrated. Falling back to abstention."
        ),
    )
