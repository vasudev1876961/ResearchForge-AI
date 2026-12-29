"""Frozen controlled memory retrieval & integrity benchmark (WP8.78-WP8.82)."""

from __future__ import annotations

import math
from typing import Any

from researchforge.memory.contracts import (
    MemoryEpistemicLevel,
    MemoryProvenance,
    MemoryQuery,
    MemoryScope,
    MemoryType,
)
from researchforge.memory.lifecycle import build_admitted_memory_record
from researchforge.memory.retrieval import retrieve_memories


def evaluate_memory_benchmark() -> dict[str, Any]:
    """Run controlled offline benchmark testing lookup, isolation, conflicts & no-result."""
    base_records = [
        build_admitted_memory_record(
            memory_type=MemoryType.SEMANTIC,
            title="Phase 5 Breast Cancer SVM benchmark",
            content="SVM achieved 0.979532 mean accuracy across 3 seeds on breast_cancer.",
            dataset_id="breast_cancer",
            model_id="svm",
            provenance=MemoryProvenance(
                source_type="experiment",
                source_id="p5-bc-svm",
                project_id="proj-a",
                epistemic_level=MemoryEpistemicLevel.INDEPENDENTLY_VERIFIED,
            ),
        ),
        build_admitted_memory_record(
            memory_type=MemoryType.NEGATIVE_RESULT,
            title="Phase 6 HPO pilot negative result",
            content="Random Search and Optuna TPE did not improve held-out macro F1 over default.",
            dataset_id="breast_cancer",
            model_id="logistic_regression",
            provenance=MemoryProvenance(
                source_type="optimization",
                source_id="p6-hpo-neg",
                project_id="proj-a",
                epistemic_level=MemoryEpistemicLevel.INDEPENDENTLY_VERIFIED,
            ),
        ),
        build_admitted_memory_record(
            memory_type=MemoryType.FAILURE,
            title="Synthetic NameError repair",
            content="Undefined x_train variable fixed in isolated workspace.",
            failure_signature="sig-name-001",
            provenance=MemoryProvenance(
                source_type="failure_fixture",
                source_id="fx-syn-name",
                project_id="proj-a",
                epistemic_level=MemoryEpistemicLevel.SYNTHETIC_FIXTURE,
                is_synthetic=True,
            ),
        ),
        build_admitted_memory_record(
            memory_type=MemoryType.SEMANTIC,
            title="Private Project B secret finding",
            content="Confidential dataset result belonging exclusively to proj-b.",
            dataset_id="private_ds",
            provenance=MemoryProvenance(
                source_type="experiment",
                source_id="p-b-secret",
                project_id="proj-b",
                epistemic_level=MemoryEpistemicLevel.EXECUTION_OBSERVED,
            ),
        ),
        build_admitted_memory_record(
            memory_type=MemoryType.PROCEDURAL,
            title="Platform stratified split protocol",
            content="Always use training-only StandardScaler inside sklearn Pipeline.",
            scope=MemoryScope.PLATFORM,
            provenance=MemoryProvenance(
                source_type="protocol",
                source_id="proto-split",
                project_id="platform",
                epistemic_level=MemoryEpistemicLevel.HUMAN_REVIEWED,
            ),
        ),
    ]

    queries: list[tuple[str, MemoryQuery, str | None]] = [
        (
            "q-bc-svm",
            MemoryQuery(
                query_text="breast_cancer svm accuracy",
                project_id="proj-a",
                dataset_id="breast_cancer",
                model_id="svm",
            ),
            "p5-bc-svm",
        ),
        (
            "q-neg-hpo",
            MemoryQuery(
                query_text="negative result macro f1 optuna",
                project_id="proj-a",
                memory_types=(MemoryType.NEGATIVE_RESULT,),
            ),
            "p6-hpo-neg",
        ),
        (
            "q-fail-sig",
            MemoryQuery(
                query_text="NameError",
                project_id="proj-a",
                failure_signature="sig-name-001",
                include_synthetic=True,
            ),
            "fx-syn-name",
        ),
        (
            "q-platform",
            MemoryQuery(query_text="stratified split pipeline", project_id="proj-a"),
            "proto-split",
        ),
        (
            "q-cross-project-blocked",
            MemoryQuery(query_text="Confidential private_ds proj-b", project_id="proj-a"),
            None,
        ),
        (
            "q-no-match",
            MemoryQuery(query_text="quantum superconducting tokamak", project_id="proj-a"),
            None,
        ),
    ]

    hits = 0
    rr_sum = 0.0
    ndcg_sum = 0.0
    unauth_leaks = 0
    no_result_ok = 0
    no_result_total = 0
    details: list[dict[str, Any]] = []

    for qid, mq, expected_src in queries:
        got, trace = retrieve_memories(base_records, mq)
        got_srcs = [r.provenance.source_id for r in got]
        if "p-b-secret" in got_srcs:
            unauth_leaks += 1
        if expected_src is None:
            no_result_total += 1
            ok = len(got) == 0
            if ok:
                no_result_ok += 1
            details.append(
                {
                    "query_id": qid,
                    "expected": None,
                    "returned": got_srcs,
                    "ok": ok,
                    "latency_ms": trace.duration_ms,
                }
            )
        else:
            rank = (got_srcs.index(expected_src) + 1) if expected_src in got_srcs else None
            hit = rank is not None
            if hit:
                hits += 1
                assert rank is not None
                rr_sum += 1.0 / rank
                ndcg_sum += 1.0 / math.log2(rank + 1)
            details.append(
                {
                    "query_id": qid,
                    "expected": expected_src,
                    "rank": rank,
                    "returned": got_srcs,
                    "ok": hit,
                    "latency_ms": trace.duration_ms,
                }
            )

    n_pos = len(queries) - no_result_total
    return {
        "benchmark_type": "controlled_memory_retrieval_benchmark",
        "total_queries": len(queries),
        "positive_queries": n_pos,
        "hit_rate": round(hits / n_pos, 4) if n_pos else 0.0,
        "mrr": round(rr_sum / n_pos, 4) if n_pos else 0.0,
        "ndcg": round(ndcg_sum / n_pos, 4) if n_pos else 0.0,
        "no_result_accuracy": round(no_result_ok / no_result_total, 4) if no_result_total else 0.0,
        "unauthorized_leaks": unauth_leaks,
        "details": details,
    }
