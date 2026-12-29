"""Gate 16-17: Ingest real Phase 5-7 artifacts into SQLite v8 MemoryStore & export reports."""

from __future__ import annotations

import csv
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from researchforge.core.models import utc_now
from researchforge.experiments import APPROVED_IMAGE_ID
from researchforge.memory import (
    MemoryEpistemicLevel,
    MemoryProvenance,
    MemoryStore,
    MemoryType,
    ReproducibilityManifest,
    ResearchMemoryGraph,
    build_admitted_memory_record,
    create_project_snapshot,
    evaluate_memory_benchmark,
)


def _runtime_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"


def main() -> None:
    root = _runtime_root()
    out_dir = root / "phase8"
    out_dir.mkdir(parents=True, exist_ok=True)
    db_path = root / "data" / "researchforge.sqlite3"
    db_bytes_before = db_path.stat().st_size if db_path.exists() else 0

    store = MemoryStore(db_path)
    store.initialize()
    graph = ResearchMemoryGraph()

    created_count = 0
    dedup_count = 0
    by_type: Counter[str] = Counter()
    by_epistemic: Counter[str] = Counter()
    project_id = "researchforge-mvp"

    def _ingest_once(rec: Any) -> None:
        nonlocal created_count, dedup_count
        saved, created = store.ingest(rec)
        if created:
            created_count += 1
        else:
            dedup_count += 1
        by_type[str(saved.memory_type)] += 1
        by_epistemic[str(saved.provenance.epistemic_level)] += 1
        graph.add_memory(saved)

    try:
        # 1. Phase 5 (27 verified benchmark runs)
        p5_runs = json.loads(
            (root / "experiments" / "reports" / "benchmark_run_results.json").read_text(
                encoding="utf-8"
            )
        )
        for r in p5_runs:
            rec = build_admitted_memory_record(
                memory_type=MemoryType.EPISODIC,
                title=f"Phase 5 run: {r['dataset_id']} / {r['model_id']} (seed={r['seed']})",
                content=(
                    f"status={r['status']}, accuracy={r['accuracy']}, macro_f1={r['macro_f1']}, "
                    f"roc_auc={r['roc_auc']}, log_loss={r['log_loss']}, "
                    f"wall_s={r['wall_seconds']}"
                ),
                dataset_id=r["dataset_id"],
                model_id=r["model_id"],
                tags=("phase5", "benchmark", r["dataset_id"], r["model_id"]),
                provenance=MemoryProvenance(
                    source_type="phase5_benchmark_run",
                    source_id=r["run_id"],
                    artifact_sha256=r["config_sha256"],
                    project_id=project_id,
                    epistemic_level=MemoryEpistemicLevel.INDEPENDENTLY_VERIFIED,
                    is_synthetic=False,
                    is_mock=False,
                ),
            )
            _ingest_once(rec)
            # Reproducibility manifest for seed 42 runs
            if int(r["seed"]) == 42:
                store.save_repro_manifest(
                    ReproducibilityManifest(
                        source_run_id=r["run_id"],
                        dataset_id=r["dataset_id"],
                        model_id=r["model_id"],
                        config_sha256=r["config_sha256"],
                        split_sha256=r.get("split_sha256"),
                        image_id=APPROVED_IMAGE_ID,
                        reproducibility_level="metric_reproducible",
                    )
                )

        # 2. Phase 6 failure records (explicitly synthetic!)
        p6_fx = json.loads(
            (root / "phase6" / "failure_benchmark" / "debugger_training_records.json").read_text(
                encoding="utf-8"
            )
        )
        for fx in p6_fx:
            rec = build_admitted_memory_record(
                memory_type=MemoryType.FAILURE,
                title=f"Synthetic failure fixture: {fx['failure_id']} ({fx['category']})",
                content=f"outcome={fx['outcome']}, verified={fx['is_verified']}, synthetic=True",
                failure_signature=fx.get("signature_sha256"),
                tags=("phase6", "failure", "synthetic"),
                provenance=MemoryProvenance(
                    source_type="phase6_synthetic_fixture",
                    source_id=fx["failure_id"],
                    project_id=project_id,
                    epistemic_level=MemoryEpistemicLevel.SYNTHETIC_FIXTURE,
                    is_synthetic=True,
                ),
            )
            _ingest_once(rec)

        # 3. Phase 6 negative optimization finding
        neg_rec = build_admitted_memory_record(
            memory_type=MemoryType.NEGATIVE_RESULT,
            title="Phase 6 HPO pilot: no held-out macro F1 gain over default LR",
            content=(
                "Random Search (C=0.896319) and Optuna TPE (C=0.984674) both matched "
                "default_baseline (C=1.0) at held-out test macro_f1=0.981151 on breast_cancer."
            ),
            dataset_id="breast_cancer",
            model_id="logistic_regression",
            tags=("phase6", "hpo", "negative_result"),
            provenance=MemoryProvenance(
                source_type="phase6_hpo_pilot",
                source_id="phase6-hpo-pilot-summary",
                project_id=project_id,
                epistemic_level=MemoryEpistemicLevel.INDEPENDENTLY_VERIFIED,
            ),
        )
        _ingest_once(neg_rec)

        # 4. Phase 7 verified scientific claims
        with (root / "phase7" / "claim_verification_results.csv").open(
            "r", encoding="utf-8", newline=""
        ) as fh:
            for row in csv.DictReader(fh):
                rec = build_admitted_memory_record(
                    memory_type=MemoryType.SEMANTIC,
                    title=f"Claim [{row['status']}]: {row['claim_id']}",
                    content=f"{row['text']} | {row['rationale']}",
                    tags=("phase7", "claim", row["status"].lower()),
                    provenance=MemoryProvenance(
                        source_type="phase7_claim_verification",
                        source_id=row["claim_id"],
                        project_id=project_id,
                        epistemic_level=MemoryEpistemicLevel.DETERMINISTIC_VERIFIED,
                    ),
                )
                _ingest_once(rec)

        # Snapshot + graph + idempotency check
        all_recs = store.list_all(project_id=project_id)
        snap = create_project_snapshot(project_id, all_recs)
        store.save_snapshot(snap)
        graph.export_graphml(out_dir / "research_knowledge_graph.graphml")

        # Retrieval benchmark
        bench = evaluate_memory_benchmark()

        # Check idempotency by re-ingesting neg_rec
        _, re_created = store.ingest(neg_rec)
        assert re_created is False

        db_bytes_after = db_path.stat().st_size if db_path.exists() else 0
        summary = {
            "schema_version": store.get_schema_version(),
            "created_count": created_count,
            "deduplicated_count": dedup_count,
            "idempotency_verified": (not re_created),
            "by_memory_type": dict(by_type),
            "by_epistemic_level": dict(by_epistemic),
            "graph_stats": graph.stats(),
            "graph_integrity_issues": graph.check_integrity(),
            "snapshot_id": snap.snapshot_id,
            "snapshot_memory_count": snap.memory_count,
            "repro_manifests_count": len(store.list_repro_manifests()),
            "db_bytes_before": db_bytes_before,
            "db_bytes_after": db_bytes_after,
            "retrieval_benchmark": {
                k: bench[k]
                for k in ("total_queries", "hit_rate", "mrr", "ndcg", "no_result_accuracy", "unauthorized_leaks")
            },
            "generated_at": utc_now().isoformat(),
        }
        (out_dir / "memory_ingestion_summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
        (out_dir / "memory_retrieval_metrics.json").write_text(
            json.dumps(bench, indent=2), encoding="utf-8"
        )
        (out_dir / "project_snapshot_manifest.json").write_text(
            snap.model_dump_json(indent=2), encoding="utf-8"
        )
        (out_dir / "phase8_manifest.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
        print(json.dumps(summary, indent=2))
    finally:
        store.close()


if __name__ == "__main__":
    main()
