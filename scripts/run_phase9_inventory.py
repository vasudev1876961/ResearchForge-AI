"""Gate 3, 19 & 24: Inventory real Phase 5-8 observations & export Phase 9 manifests."""

from __future__ import annotations

import csv
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from researchforge.core.models import utc_now
from researchforge.training_data import (
    LICENSE_REGISTRY,
    PUBLIC_DATASET_CATALOG,
    IntelligenceComponent,
    LabelOrigin,
    TrainingDataStore,
    TrainingRecord,
    assess_component_readiness,
    evaluate_training_data_benchmark,
    export_records_jsonl,
    record_content_hash,
    validate_training_record,
)


def _runtime_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"


def main() -> None:
    root = _runtime_root()
    out_dir = root / "phase9"
    out_dir.mkdir(parents=True, exist_ok=True)
    db_path = root / "data" / "researchforge.sqlite3"
    store = TrainingDataStore(db_path)
    store.initialize()

    all_records: list[TrainingRecord] = []
    inserted = 0
    dups = 0

    def _add(rec: TrainingRecord) -> None:
        nonlocal inserted, dups
        clean, _ = validate_training_record(rec)
        all_records.append(clean)
        if store.save_record(clean):
            inserted += 1
        else:
            dups += 1

    try:
        # 1. Phase 5 predictor records (27 observed)
        p5_pred = json.loads(
            (root / "experiments" / "reports" / "predictor_training_records.json").read_text(
                encoding="utf-8"
            )
        )
        for r in p5_pred:
            text_s = f"dataset={r['dataset_id']} model={r['model_id']} completed={r['completed']}"
            lbl = str(r["observed_accuracy"]) if r.get("observed_accuracy") is not None else None
            _add(
                TrainingRecord(
                    component=IntelligenceComponent.EXPERIMENT_PREDICTOR,
                    source_id=f"p5-pred-{r['record_id']}",
                    group_id=f"ds:{r['dataset_id']}",
                    text=text_s,
                    features={
                        "dataset_id": r["dataset_id"],
                        "n_samples": r["n_samples"],
                        "n_features": r["n_features"],
                        "model_id": r["model_id"],
                        "observed_train_seconds": r.get("observed_train_seconds"),
                        "observed_wall_seconds": r.get("observed_wall_seconds"),
                    },
                    label=lbl,
                    label_origin=LabelOrigin.EXECUTION_VERIFIED,
                    license_spdx="internal-observed",
                    is_synthetic=False,
                    is_mock=False,
                    content_sha256=record_content_hash(
                        component=IntelligenceComponent.EXPERIMENT_PREDICTOR,
                        source_id=f"p5-pred-{r['record_id']}",
                        group_id=f"ds:{r['dataset_id']}",
                        text=text_s,
                        label=lbl,
                    ),
                )
            )

        # 2. Phase 6 predictor trial observations (10 observed)
        p6_pred = json.loads(
            (root / "phase6" / "hpo_pilot" / "phase6_predictor_observations.json").read_text(
                encoding="utf-8"
            )
        )
        for idx, r in enumerate(p6_pred):
            text_s = f"phase6_hpo trial={idx} dataset={r['dataset_id']} model={r['model_id']}"
            lbl = str(r["observed_macro_f1"]) if r.get("observed_macro_f1") is not None else None
            _add(
                TrainingRecord(
                    component=IntelligenceComponent.EXPERIMENT_PREDICTOR,
                    source_id=f"p6-pred-{r['record_id']}",
                    group_id=f"ds:{r['dataset_id']}:p6",
                    text=text_s,
                    features={
                        "dataset_id": r["dataset_id"],
                        "model_id": r["model_id"],
                        "observed_train_seconds": r.get("observed_train_seconds"),
                        "observed_wall_seconds": r.get("observed_wall_seconds"),
                    },
                    label=lbl,
                    label_origin=LabelOrigin.EXECUTION_VERIFIED,
                    license_spdx="internal-observed",
                    is_synthetic=False,
                    is_mock=False,
                    content_sha256=record_content_hash(
                        component=IntelligenceComponent.EXPERIMENT_PREDICTOR,
                        source_id=f"p6-pred-{r['record_id']}",
                        group_id=f"ds:{r['dataset_id']}:p6",
                        text=text_s,
                        label=lbl,
                    ),
                )
            )

        # 3. Phase 6 synthetic debugger records (12 synthetic)
        p6_dbg = json.loads(
            (root / "phase6" / "failure_benchmark" / "debugger_training_records.json").read_text(
                encoding="utf-8"
            )
        )
        for r in p6_dbg:
            text_s = f"failure={r['failure_id']} category={r['category']} outcome={r['outcome']}"
            _add(
                TrainingRecord(
                    component=IntelligenceComponent.DEBUGGER,
                    source_id=f"p6-dbg-{r['failure_id']}",
                    group_id=f"fx:{r['failure_id']}",
                    text=text_s,
                    label=str(r["category"]),
                    label_origin=LabelOrigin.SYNTHETIC_LABEL,
                    license_spdx="internal-observed",
                    is_synthetic=True,
                    is_mock=False,
                    content_sha256=record_content_hash(
                        component=IntelligenceComponent.DEBUGGER,
                        source_id=f"p6-dbg-{r['failure_id']}",
                        group_id=f"fx:{r['failure_id']}",
                        text=text_s,
                        label=str(r["category"]),
                    ),
                )
            )

        # 4. Phase 7 verifier claim records (5 deterministically verified)
        p7_ver = json.loads(
            (root / "phase7" / "verifier_training_records.json").read_text(encoding="utf-8")
        )
        for idx, r in enumerate(p7_ver):
            text_s = f"{r['claim_text']} | {r['evidence_text']}"
            _add(
                TrainingRecord(
                    component=IntelligenceComponent.VERIFIER,
                    source_id=f"p7-ver-{idx}",
                    group_id=f"claim:{idx}",
                    text=text_s,
                    label=str(r["relation_label"]),
                    label_origin=LabelOrigin.DETERMINISTICALLY_VERIFIED,
                    license_spdx="internal-observed",
                    is_synthetic=False,
                    is_mock=False,
                    content_sha256=record_content_hash(
                        component=IntelligenceComponent.VERIFIER,
                        source_id=f"p7-ver-{idx}",
                        group_id=f"claim:{idx}",
                        text=text_s,
                        label=str(r["relation_label"]),
                    ),
                )
            )

        # Export JSONL per component (honest empty files excluded — only real records written)
        for comp in IntelligenceComponent:
            c_recs = [r for r in all_records if r.component == comp]
            if c_recs:
                export_records_jsonl(c_recs, out_dir / f"{comp.value.lower()}_records.jsonl")

        readiness = [
            assess_component_readiness(comp, all_records).model_dump(mode="json")
            for comp in IntelligenceComponent
        ]
        bench = evaluate_training_data_benchmark()

        # Public dataset catalog CSV & license registry JSON
        cat_rows = [
            {
                "source_id": s.source_id,
                "name": s.name,
                "target_component": str(s.target_component),
                "version": s.version,
                "license": s.license.spdx_id,
                "training_permitted": s.license.training_permitted,
                "approx_records": s.approx_records,
                "approx_download_mb": s.approx_download_mb,
                "status": str(s.status),
                "official_url": s.official_url,
            }
            for s in PUBLIC_DATASET_CATALOG
        ]
        with (out_dir / "public_dataset_catalog.csv").open(
            "w", newline="", encoding="utf-8"
        ) as fh:
            w = csv.DictWriter(fh, fieldnames=list(cat_rows[0].keys()))
            w.writeheader()
            w.writerows(cat_rows)

        (out_dir / "dataset_license_registry.json").write_text(
            json.dumps({k: v.model_dump(mode="json") for k, v in LICENSE_REGISTRY.items()}, indent=2),
            encoding="utf-8",
        )
        (out_dir / "data_quality_report.json").write_text(
            json.dumps(bench, indent=2), encoding="utf-8"
        )
        (out_dir / "training_readiness_report.json").write_text(
            json.dumps(readiness, indent=2), encoding="utf-8"
        )
        manifest: dict[str, Any] = {
            "schema_version": store.get_schema_version(),
            "total_records_inventoried": len(all_records),
            "inserted_count": inserted,
            "duplicate_count": dups,
            "validation_benchmark_accuracy": bench["accuracy"],
            "external_datasets_acquired": 0,
            "readiness_summary": {r["component"]: r["status"] for r in readiness},
            "generated_at": utc_now().isoformat(),
        }
        (out_dir / "phase9_manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        print(json.dumps(manifest, indent=2))
    finally:
        store.close()


if __name__ == "__main__":
    main()
