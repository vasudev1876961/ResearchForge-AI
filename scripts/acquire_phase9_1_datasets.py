"""Bounded HTTPS acquisition & normalization of approved Phase 9.1 public datasets.

Approved budget: <= 512 MiB total download, <= 2 GiB total extracted.
Stores all raw/normalized data outside OneDrive under `%LOCALAPPDATA%\\ResearchForgeAI\\`.
Never downloads model weights, never clones full BugsInPy repos, never executes patches.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

import httpx

from researchforge.core.models import utc_now
from researchforge.training_data import (
    DatasetManifest,
    IntelligenceComponent,
    TrainingDataStore,
    TrainingRecord,
    adapt_bugsinpy_metadata,
    adapt_openml_run_record,
    adapt_scifact_record,
    assess_component_readiness,
    deduplicate_training_records,
    detect_split_contamination,
    export_records_jsonl,
    group_aware_split,
    safe_extract_archive,
    sha256_file,
    validate_training_record,
)

MAX_TOTAL_DOWNLOAD_BYTES = 512 * 1024 * 1024
MAX_TOTAL_EXTRACTED_BYTES = 2 * 1024 * 1024 * 1024


def _runtime_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"


def _download_https(url: str, dest: Path, *, max_bytes: int, timeout_s: float = 60.0) -> int:
    if not url.startswith("https://"):
        raise ValueError(f"Non-HTTPS URL rejected: {url}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with (
        httpx.stream(
            "GET",
            url,
            follow_redirects=True,
            timeout=timeout_s,
            headers={"User-Agent": "ResearchForgeAI/0.1 (research dataset acquisition)"},
        ) as resp,
        dest.open("wb") as fh,
    ):
        resp.raise_for_status()
        for chunk in resp.iter_bytes(chunk_size=65_536):
            written += len(chunk)
            if written > max_bytes:
                dest.unlink(missing_ok=True)
                raise ValueError(f"Download exceeded max_bytes={max_bytes} for {url}")
            fh.write(chunk)
    return written


def _manifest_for(
    component: IntelligenceComponent,
    version: str,
    records: list[TrainingRecord],
) -> DatasetManifest:
    import hashlib

    eligible = sum(1 for r in records if r.training_eligible)
    quarantined = sum(1 for r in records if r.quarantined)
    synthetic = sum(1 for r in records if r.is_synthetic)
    observed = sum(1 for r in records if not r.is_synthetic and not r.is_mock)
    human = sum(1 for r in records if r.human_reviewed)
    digest = hashlib.sha256(
        "\n".join(sorted(r.content_sha256 for r in records)).encode("utf-8")
    ).hexdigest()
    return DatasetManifest(
        component=component,
        version=version,
        total_records=len(records),
        eligible_records=eligible,
        quarantined_records=quarantined,
        synthetic_records=synthetic,
        observed_records=observed,
        human_reviewed_records=human,
        content_sha256=digest,
    )


def main() -> None:
    root = _runtime_root()
    raw_dir = root / "datasets" / "raw"
    out_dir = root / "phase9_1" / "final"
    raw_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    acq_log: list[dict[str, Any]] = []
    total_dl = 0
    store = TrainingDataStore(root / "data" / "researchforge.sqlite3")
    store.initialize()

    try:
        # ------------------------------------------------------------------
        # 1. SciFact v1.0 (CC-BY-4.0, official AllenAI release tarball)
        # ------------------------------------------------------------------
        scifact_url = "https://scifact.s3-us-west-2.amazonaws.com/release/latest/data.tar.gz"
        scifact_tar = raw_dir / "scifact_data.tar.gz"
        scifact_records: list[TrainingRecord] = []
        try:
            if not scifact_tar.exists():
                nbytes = _download_https(scifact_url, scifact_tar, max_bytes=128 * 1024 * 1024)
            else:
                nbytes = scifact_tar.stat().st_size
            total_dl += nbytes
            sf_sha = sha256_file(scifact_tar)
            sf_ext = raw_dir / "scifact_extracted"
            if not sf_ext.exists():
                safe_extract_archive(
                    scifact_tar, sf_ext, max_extracted_bytes=512 * 1024 * 1024
                )
            corpus_path = next(sf_ext.rglob("corpus.jsonl"), None)
            claims_path = next(sf_ext.rglob("claims_train.jsonl"), None)
            dev_claims_path = next(sf_ext.rglob("claims_dev.jsonl"), None)
            corpus_map: dict[str, str] = {}
            if corpus_path is not None:
                for line in corpus_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    obj = json.loads(line)
                    corpus_map[str(obj["doc_id"])] = " ".join(obj.get("abstract", []))
            for split_name, cpath in (("train", claims_path), ("dev", dev_claims_path)):
                if cpath is None:
                    continue
                for line in cpath.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    obj = json.loads(line)
                    ev_map = obj.get("evidence", {})
                    if ev_map:
                        for doc_id, _ev_list in ev_map.items():
                            label = (
                                _ev_list[0].get("label", "NO_INFO") if _ev_list else "NO_INFO"
                            )
                            rec = adapt_scifact_record(
                                {
                                    "id": f"{split_name}:{obj['id']}:{doc_id}",
                                    "claim": obj["claim"],
                                    "evidence_text": corpus_map.get(str(doc_id), ""),
                                    "label": label,
                                    "doc_id": str(doc_id),
                                }
                            )
                            clean, _ = validate_training_record(rec)
                            scifact_records.append(clean)
                    else:
                        rec = adapt_scifact_record(
                            {
                                "id": f"{split_name}:{obj['id']}:none",
                                "claim": obj["claim"],
                                "evidence_text": "",
                                "label": "NO_INFO",
                                "doc_id": f"unlinked-{obj['id']}",
                            }
                        )
                        clean, _ = validate_training_record(rec)
                        scifact_records.append(clean)
            scifact_dedup, sf_dups = deduplicate_training_records(scifact_records)
            for r in scifact_dedup:
                store.save_record(r)
            sf_split = group_aware_split(
                scifact_dedup,
                component=IntelligenceComponent.VERIFIER,
                dataset_version="scifact-1.0",
            )
            store.save_split_manifest(sf_split)
            sf_manifest = _manifest_for(
                IntelligenceComponent.VERIFIER, "scifact-1.0", scifact_dedup
            )
            store.save_manifest(sf_manifest)
            export_records_jsonl(scifact_dedup, out_dir / "scifact_verifier_records.jsonl")
            (out_dir / "verifier_dataset_manifest.json").write_text(
                sf_manifest.model_dump_json(indent=2), encoding="utf-8"
            )
            acq_log.append(
                {
                    "source_id": "scifact",
                    "status": "ACQUIRED_AND_NORMALIZED",
                    "url": scifact_url,
                    "license": "CC-BY-4.0",
                    "download_bytes": nbytes,
                    "sha256": sf_sha,
                    "raw_records": len(scifact_records),
                    "dedup_records": len(scifact_dedup),
                    "duplicate_groups": len(sf_dups),
                    "split_overlap": sf_split.overlap_count,
                    "contamination_findings": len(detect_split_contamination(sf_split)),
                }
            )
        except Exception as exc:
            acq_log.append({"source_id": "scifact", "status": "FAILED", "error": str(exc)})

        # ------------------------------------------------------------------
        # 2. OpenML-CC18 run metadata (REST API JSON, CC-BY-4.0 — metadata only)
        # ------------------------------------------------------------------
        oml_url = "https://www.openml.org/api/v1/json/run/list/task/3/limit/50"
        oml_file = raw_dir / "openml_task3_runs.json"
        oml_records: list[TrainingRecord] = []
        try:
            if not oml_file.exists():
                nbytes = _download_https(oml_url, oml_file, max_bytes=16 * 1024 * 1024)
            else:
                nbytes = oml_file.stat().st_size
            total_dl += nbytes
            oml_sha = sha256_file(oml_file)
            payload = json.loads(oml_file.read_text(encoding="utf-8"))
            runs = payload.get("runs", {}).get("run", [])
            for run in runs:
                rec = adapt_openml_run_record(
                    {
                        "run_id": run["run_id"],
                        "task_id": run["task_id"],
                        "flow_name": f"flow_{run.get('flow_id', 'unknown')}",
                        "predictive_accuracy": None,
                        "hardware_context": "external_openml_metadata",
                    }
                )
                clean, _ = validate_training_record(rec)
                oml_records.append(clean)
            export_records_jsonl(oml_records, out_dir / "openml_run_metadata.jsonl")
            acq_log.append(
                {
                    "source_id": "openml-cc18-runs",
                    "status": "ACQUIRED_METADATA_ONLY",
                    "url": oml_url,
                    "license": "CC-BY-4.0",
                    "download_bytes": nbytes,
                    "sha256": oml_sha,
                    "raw_records": len(oml_records),
                    "note": (
                        "Run ID/flow metadata only; predictive_accuracy requires per-run fetch."
                    ),
                }
            )
        except Exception as exc:
            acq_log.append({"source_id": "openml-cc18-runs", "status": "FAILED", "error": str(exc)})

        # ------------------------------------------------------------------
        # 3. BugsInPy metadata ONLY (GitHub API listing — zero repos cloned!)
        # ------------------------------------------------------------------
        bp_url = "https://api.github.com/repos/soarsmu/BugsInPy/contents/projects"
        bp_file = raw_dir / "bugsinpy_projects_metadata.json"
        bp_records: list[TrainingRecord] = []
        try:
            if not bp_file.exists():
                nbytes = _download_https(bp_url, bp_file, max_bytes=4 * 1024 * 1024)
            else:
                nbytes = bp_file.stat().st_size
            total_dl += nbytes
            bp_sha = sha256_file(bp_file)
            entries = json.loads(bp_file.read_text(encoding="utf-8"))
            if isinstance(entries, list):
                for idx, entry in enumerate(entries):
                    if entry.get("type") != "dir":
                        continue
                    rec = adapt_bugsinpy_metadata(
                        {
                            "project": entry["name"],
                            "bug_id": idx,
                            "summary": (
                                f"Metadata index entry for {entry['name']} (no patch executed)"
                            ),
                            "category": "SOURCE_CODE",
                        }
                    )
                    clean, _ = validate_training_record(rec)
                    bp_records.append(clean)
            export_records_jsonl(bp_records, out_dir / "bugsinpy_projects_metadata.jsonl")
            acq_log.append(
                {
                    "source_id": "bugsinpy-metadata",
                    "status": "ACQUIRED_PROJECT_INDEX_ONLY",
                    "url": bp_url,
                    "license": "MIT",
                    "download_bytes": nbytes,
                    "sha256": bp_sha,
                    "projects_indexed": len(bp_records),
                    "note": "Metadata index only; no repositories cloned and no patches executed.",
                }
            )
        except Exception as exc:
            acq_log.append(
                {"source_id": "bugsinpy-metadata", "status": "FAILED", "error": str(exc)}
            )

        # Final readiness snapshot across all records in SQLite v9
        all_db = store.list_records()
        readiness = [
            assess_component_readiness(comp, all_db).model_dump(mode="json")
            for comp in IntelligenceComponent
        ]
        summary = {
            "total_download_bytes": total_dl,
            "budget_download_bytes": MAX_TOTAL_DOWNLOAD_BYTES,
            "acquisitions": acq_log,
            "db_total_records": len(all_db),
            "readiness_summary": {r["component"]: r["status"] for r in readiness},
            "generated_at": utc_now().isoformat(),
        }
        (out_dir / "dataset_acquisition_manifest.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
        (out_dir / "training_readiness_report.json").write_text(
            json.dumps(readiness, indent=2), encoding="utf-8"
        )
        print(json.dumps(summary, indent=2))
    finally:
        store.close()


if __name__ == "__main__":
    main()
