"""Unit tests for Phase 8 memory lifecycle, isolation, redaction, ranking, graph & benchmark."""

from __future__ import annotations

from pathlib import Path

import pytest

from researchforge.core.errors import WorkflowTransitionError
from researchforge.memory import (
    MemoryEpistemicLevel,
    MemoryProvenance,
    MemoryQuery,
    MemoryScope,
    MemoryStatus,
    MemoryType,
    ResearchMemoryGraph,
    build_admitted_memory_record,
    build_bounded_context,
    check_memory_access,
    create_project_snapshot,
    evaluate_memory_benchmark,
    retrieve_memories,
    validate_memory_transition,
)

pytestmark = pytest.mark.unit


def test_admission_redaction_epistemic_downgrade_and_lifecycle() -> None:
    # Secret redacted, mock explicitly labeled (never promoted to INDEPENDENTLY_VERIFIED)
    rec = build_admitted_memory_record(
        memory_type=MemoryType.SEMANTIC,
        title="Mock finding api_key=sk-secret12345678901234567890",
        content="Result text",
        provenance=MemoryProvenance(
            source_type="agent",
            source_id="s1",
            project_id="proj-a",
            epistemic_level=MemoryEpistemicLevel.INDEPENDENTLY_VERIFIED,
            is_mock=True,
        ),
    )
    assert "sk-secret" not in rec.title
    assert rec.provenance.epistemic_level == MemoryEpistemicLevel.MOCK_REASONING
    assert rec.status == MemoryStatus.ACTIVE

    validate_memory_transition(MemoryStatus.ACTIVE, MemoryStatus.SUPERSEDED)
    with pytest.raises(WorkflowTransitionError):
        validate_memory_transition(MemoryStatus.TOMBSTONED, MemoryStatus.ACTIVE)


def test_access_control_retrieval_context_graph_and_snapshot(tmp_path: Path) -> None:
    r_a = build_admitted_memory_record(
        memory_type=MemoryType.EPISODIC,
        title="Breast cancer SVM run",
        content="Accuracy 0.98 on breast_cancer",
        dataset_id="breast_cancer",
        model_id="svm",
        provenance=MemoryProvenance(
            source_type="exp",
            source_id="run-1",
            project_id="proj-a",
            epistemic_level=MemoryEpistemicLevel.INDEPENDENTLY_VERIFIED,
        ),
    )
    r_b = build_admitted_memory_record(
        memory_type=MemoryType.SEMANTIC,
        title="Secret project B finding",
        content="Private breast_cancer svm note",
        dataset_id="breast_cancer",
        model_id="svm",
        provenance=MemoryProvenance(source_type="exp", source_id="run-b", project_id="proj-b"),
    )
    r_plat = build_admitted_memory_record(
        memory_type=MemoryType.PROCEDURAL,
        title="Shared pipeline rule",
        content="Fit scaler on train only",
        scope=MemoryScope.PLATFORM,
        provenance=MemoryProvenance(source_type="proto", source_id="p1", project_id="platform"),
    )

    assert check_memory_access(r_b, requesting_project_id="proj-a") == (
        False,
        "cross_project_denied",
    )
    hits, trace = retrieve_memories(
        [r_a, r_b, r_plat],
        MemoryQuery(query_text="breast_cancer svm", project_id="proj-a"),
    )
    assert [h.provenance.source_id for h in hits] == ["run-1"]
    assert trace.excluded_cross_project == 1

    ctx = build_bounded_context([r_a, r_plat], max_chars=5000)
    assert ctx["record_count"] == 2
    assert ctx["items"][0]["is_untrusted_text"] is True  # type: ignore[index]

    g = ResearchMemoryGraph()
    g.add_memory(r_a)
    assert g.stats()["nodes"] >= 3
    assert g.check_integrity() == []
    g_path = tmp_path / "g.graphml"
    g.export_graphml(g_path)
    assert g_path.exists()

    snap = create_project_snapshot("proj-a", [r_a, r_b])
    assert snap.memory_count == 1
    assert snap.memory_ids == (r_a.memory_id,)


def test_controlled_memory_retrieval_benchmark() -> None:
    res = evaluate_memory_benchmark()
    assert res["hit_rate"] == 1.0
    assert res["mrr"] == 1.0
    assert res["ndcg"] == 1.0
    assert res["no_result_accuracy"] == 1.0
    assert res["unauthorized_leaks"] == 0
