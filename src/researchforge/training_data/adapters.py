"""Dataset-specific schema normalization adapters (Gate 5).

Converts verified public schemas (SciFact, QASPER, SciDocs, OpenML runs, BugsInPy metadata)
into ResearchForge `TrainingRecord` contracts without executing any external code.
"""

from __future__ import annotations

from typing import Any

from researchforge.training_data.contracts import (
    IntelligenceComponent,
    LabelOrigin,
    TrainingRecord,
)
from researchforge.training_data.pipeline import record_content_hash

_SCIFACT_LABEL_MAP: dict[str, str] = {
    "SUPPORT": "SUPPORTED",
    "CONTRADICT": "CONTRADICTED",
    "NO_INFO": "INSUFFICIENT_EVIDENCE",
}


def adapt_scifact_record(raw: dict[str, Any]) -> TrainingRecord:
    """Adapt a single SciFact claim-evidence row preserving original ID & label."""
    cid = str(raw["id"])
    claim = str(raw["claim"]).strip()
    evidence = str(raw.get("evidence_text", "")).strip()
    orig_label = str(raw.get("label", "NO_INFO")).upper()
    mapped = _SCIFACT_LABEL_MAP.get(orig_label)
    doc_id = str(raw.get("doc_id", cid))
    text = f"Claim: {claim} | Evidence: {evidence}" if evidence else f"Claim: {claim}"
    return TrainingRecord(
        component=IntelligenceComponent.VERIFIER,
        source_id=f"scifact:{cid}",
        group_id=f"scifact_doc:{doc_id}",
        text=text,
        features={"original_label": orig_label, "doc_id": doc_id},
        label=mapped,
        label_origin=LabelOrigin.SOURCE_ANNOTATED,
        license_spdx="CC-BY-4.0",
        is_synthetic=False,
        is_mock=False,
        content_sha256=record_content_hash(
            component=IntelligenceComponent.VERIFIER,
            source_id=f"scifact:{cid}",
            group_id=f"scifact_doc:{doc_id}",
            text=text,
            label=mapped,
        ),
    )


def adapt_qasper_record(raw: dict[str, Any]) -> TrainingRecord:
    """Adapt a single QASPER paper QA row into an evidence-grounded LLM instruction record."""
    paper_id = str(raw["paper_id"])
    question = str(raw["question"]).strip()
    answer = str(raw["answer"]).strip()
    evidence = str(raw.get("evidence", "")).strip()
    text = f"Q: {question}\nEvidence: {evidence}\nA: {answer}"
    return TrainingRecord(
        component=IntelligenceComponent.SCIENTIFIC_LLM,
        source_id=f"qasper:{paper_id}:{raw.get('question_id', '0')}",
        group_id=f"qasper_paper:{paper_id}",
        text=text,
        features={"paper_id": paper_id, "task": "scientific_qa"},
        label="grounded_answer",
        label_origin=LabelOrigin.SOURCE_ANNOTATED,
        license_spdx="CC-BY-4.0",
        content_sha256=record_content_hash(
            component=IntelligenceComponent.SCIENTIFIC_LLM,
            source_id=f"qasper:{paper_id}:{raw.get('question_id', '0')}",
            group_id=f"qasper_paper:{paper_id}",
            text=text,
            label="grounded_answer",
        ),
    )


def adapt_scidocs_pair(raw: dict[str, Any]) -> TrainingRecord:
    """Adapt a SciDocs/BEIR query-document relevance pair."""
    qid = str(raw["query_id"])
    did = str(raw["doc_id"])
    score = int(raw.get("relevance", 0))
    label = "POSITIVE" if score > 0 else "NEGATIVE"
    text = f"Query: {str(raw['query']).strip()} | Doc: {str(raw['doc_text']).strip()}"
    return TrainingRecord(
        component=IntelligenceComponent.EMBEDDING,
        source_id=f"scidocs:{qid}:{did}",
        group_id=f"scidocs_q:{qid}",
        text=text,
        features={"query_id": qid, "doc_id": did, "graded_relevance": score},
        label=label,
        label_origin=LabelOrigin.SOURCE_ANNOTATED,
        license_spdx="CC-BY-4.0",
        content_sha256=record_content_hash(
            component=IntelligenceComponent.EMBEDDING,
            source_id=f"scidocs:{qid}:{did}",
            group_id=f"scidocs_q:{qid}",
            text=text,
            label=label,
        ),
    )


def adapt_openml_run_record(raw: dict[str, Any]) -> TrainingRecord:
    """Adapt OpenML run metadata (actual measured target, never surrogate)."""
    run_id = str(raw["run_id"])
    task_id = str(raw["task_id"])
    flow = str(raw.get("flow_name", "unknown"))
    acc = raw.get("predictive_accuracy")
    lbl = str(round(float(acc), 6)) if acc is not None else None
    text = f"openml_task={task_id} flow={flow}"
    return TrainingRecord(
        component=IntelligenceComponent.EXPERIMENT_PREDICTOR,
        source_id=f"openml:{run_id}",
        group_id=f"openml_task:{task_id}",
        text=text,
        features={
            "task_id": task_id,
            "flow_name": flow,
            "n_samples": raw.get("n_samples"),
            "n_features": raw.get("n_features"),
            "hardware_context": str(raw.get("hardware_context", "external_openml")),
        },
        label=lbl,
        label_origin=LabelOrigin.AUTHORITATIVE_SOURCE,
        license_spdx="CC-BY-4.0",
        content_sha256=record_content_hash(
            component=IntelligenceComponent.EXPERIMENT_PREDICTOR,
            source_id=f"openml:{run_id}",
            group_id=f"openml_task:{task_id}",
            text=text,
            label=lbl,
        ),
    )


def adapt_bugsinpy_metadata(raw: dict[str, Any]) -> TrainingRecord:
    """Adapt BugsInPy metadata ONLY (never executes downloaded patches)."""
    proj = str(raw["project"])
    bug_id = str(raw["bug_id"])
    summary = str(raw.get("summary", "")).strip()
    category = str(raw.get("category", "SOURCE_CODE")).upper()
    text = f"project={proj} bug={bug_id}: {summary}"
    return TrainingRecord(
        component=IntelligenceComponent.DEBUGGER,
        source_id=f"bugsinpy:{proj}:{bug_id}",
        group_id=f"bugsinpy_proj:{proj}",
        text=text,
        features={"project": proj, "bug_id": bug_id, "patch_executed": False},
        label=category,
        label_origin=LabelOrigin.SOURCE_ANNOTATED,
        license_spdx="MIT",
        is_synthetic=False,
        content_sha256=record_content_hash(
            component=IntelligenceComponent.DEBUGGER,
            source_id=f"bugsinpy:{proj}:{bug_id}",
            group_id=f"bugsinpy_proj:{proj}",
            text=text,
            label=category,
        ),
    )
