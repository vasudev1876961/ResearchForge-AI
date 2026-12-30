"""Read-only + safe-annotation data service for the ResearchForge AI web API (Phase 10.2.7).

Connects directly to the real SQLite runtime DB and Phase 10.2.4 Dataset v2 files.
Never fabricates metrics, never executes arbitrary commands, never deserializes joblib.
"""

from __future__ import annotations

import collections
import csv
import json
import os
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

from researchforge.annotation.assistance import (
    analyze_claim_evidence,
    build_stratified_pilot,
    prioritize_queue,
)
from researchforge.annotation.contracts import AnnotationRecord
from researchforge.annotation.server import build_blind_item, load_review_queue
from researchforge.annotation.storage import AnnotationStore
from researchforge.execution.readiness import load_readiness


def default_runtime_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"


class ResearchForgeDataService:
    """Unified versioned data accessor backing ``/api/v1/*``."""

    def __init__(self, runtime_root: Path | None = None) -> None:
        self.root = runtime_root or default_runtime_root()
        self.db_path = self.root / "data" / "researchforge.sqlite3"
        self.ds_v2_train = (
            self.root / "phase10_2_4" / "verifier_dataset_v2" / "verifier_dataset_v2_train.jsonl"
        )
        self.ds_v2_dev = (
            self.root / "phase10_2_4" / "verifier_dataset_v2" / "verifier_dataset_v2_dev.jsonl"
        )
        self.ann_store = AnnotationStore(self.db_path)
        if self.db_path.exists():
            self.ann_store.initialize()
        self._queue_cache: list[dict[str, Any]] | None = None
        self._recovery_cache: dict[str, dict[str, str]] | None = None

    def _recovery_map(self) -> dict[str, dict[str, str]]:
        if self._recovery_cache is not None:
            return self._recovery_cache
        mapping: dict[str, dict[str, str]] = {}
        csv_path = self.root / "phase9_2" / "original_vs_recovered_verification.csv"
        if csv_path.exists():
            with csv_path.open("r", encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh):
                    rid = str(row.get("run_id", "")).strip()
                    if rid:
                        mapping[rid] = {
                            "original_status": str(row.get("original_status", "")),
                            "recovered_status": str(row.get("recovered_status", "")),
                            "verified_with_eps": str(row.get("verified_with_eps", "")),
                            "config_sha256": str(row.get("config_sha256", "")),
                        }
        self._recovery_cache = mapping
        return mapping

    def resolve_effective_status(
        self,
        *,
        run_id: str,
        original_status: str,
        config_sha256: str,
    ) -> dict[str, str]:
        """Unified experiment verification status resolver (non-destructive)."""
        rec = self._recovery_map().get(run_id)
        if (
            rec
            and rec.get("config_sha256") == config_sha256
            and rec.get("recovered_status") == "COMPLETED_VERIFIED"
        ):
            if original_status == "VERIFICATION_FAILED":
                return {
                    "original_status": original_status,
                    "recovery_status": "COMPLETED_VERIFIED",
                    "effective_status": "RECOVERED_VERIFIED",
                }
            return {
                "original_status": original_status,
                "recovery_status": "COMPLETED_VERIFIED",
                "effective_status": "VERIFIED",
            }
        if original_status == "COMPLETED":
            return {
                "original_status": original_status,
                "recovery_status": "NONE",
                "effective_status": "VERIFIED",
            }
        if original_status in ("VERIFICATION_FAILED", "PENDING", "RUNNING", "EXECUTION_FAILED"):
            return {
                "original_status": original_status,
                "recovery_status": "NONE",
                "effective_status": original_status,
            }
        return {
            "original_status": original_status,
            "recovery_status": "NONE",
            "effective_status": "UNKNOWN",
        }

    def close(self) -> None:
        self.ann_store.close()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        return con

    @staticmethod
    def _tables(con: sqlite3.Connection) -> set[str]:
        return {
            str(r[0])
            for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }

    def get_queue(self) -> list[dict[str, Any]]:
        if self._queue_cache is None:
            if self.ds_v2_train.exists():
                self._queue_cache = load_review_queue(self.ds_v2_train)
            else:
                self._queue_cache = []
        return self._queue_cache

    def health(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "api_version": "1.0.0",
            "mode": "local_deterministic",
            "live_llm_enabled": False,
            "promoted_models": 0,
            "db_exists": self.db_path.exists(),
        }

    def capabilities(self) -> dict[str, Any]:
        return {
            "home_overview": "operational",
            "experiments_dashboard": "read_only_operational",
            "model_registry": "read_only_operational",
            "datasets": "read_only_operational",
            "evidence_review_workbench": "operational",
            "knowledge_graph": "read_only_operational",
            "research_memory": "read_only_operational",
            "sandbox_status": "read_only_operational",
            "live_llm_chat": "unavailable_offline_mode",
            "model_training": "manual_cli_only",
        }

    def overview(self) -> dict[str, Any]:
        queue = self.get_queue()
        ann_stats = (
            self.ann_store.summary_stats(total_queue=len(queue))
            if self.db_path.exists()
            else {"reviewed_count": 0, "total_queue": len(queue), "completion_pct": 0.0}
        )
        counts: dict[str, int] = {}
        recent_runs: list[dict[str, Any]] = []
        models: list[dict[str, Any]] = []
        if self.db_path.exists():
            con = self._connect()
            try:
                tabs = self._tables(con)
                for tbl in (
                    "experiment_runs_v5",
                    "optimization_studies",
                    "optimization_trials",
                    "memory_records",
                    "scientific_claims",
                    "model_registry_entries",
                    "training_records_v9",
                ):
                    if tbl in tabs:
                        row = con.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()
                        counts[tbl] = int(row[0]) if row else 0
                    else:
                        counts[tbl] = 0
                if "experiment_runs_v5" in tabs:
                    for r in con.execute(
                        "SELECT run_id, dataset_id, model_id, seed, status, config_sha256, "
                        "updated_at FROM experiment_runs_v5 ORDER BY updated_at DESC LIMIT 6"
                    ).fetchall():
                        resolved = self.resolve_effective_status(
                            run_id=str(r["run_id"]),
                            original_status=str(r["status"]),
                            config_sha256=str(r["config_sha256"]),
                        )
                        recent_runs.append(
                            {
                                "run_id": r["run_id"],
                                "dataset_id": r["dataset_id"],
                                "model_id": r["model_id"],
                                "seed": r["seed"],
                                "status": resolved["effective_status"],
                                "original_status": resolved["original_status"],
                                "updated_at": r["updated_at"],
                            }
                        )
                if "model_registry_entries" in tabs:
                    for m in con.execute(
                        "SELECT model_id, component, model_family, version, status, is_promoted "
                        "FROM model_registry_entries ORDER BY registered_at DESC"
                    ).fetchall():
                        models.append(dict(m))
            finally:
                con.close()
        return {
            "counts": counts,
            "annotation": ann_stats,
            "recent_experiments": recent_runs,
            "models": models,
            "sandbox": self.sandbox_status(),
            "mode_notice": (
                "Offline deterministic workspace — live LLM inference disabled, "
                "all training manual-only, deterministic fallback active."
            ),
        }

    def list_experiments(
        self,
        *,
        dataset: str = "",
        model: str = "",
        status: str = "",
        search: str = "",
        limit: int = 250,
    ) -> dict[str, Any]:
        if not self.db_path.exists():
            return {"total": 0, "items": [], "datasets": [], "models": []}
        con = self._connect()
        try:
            if "experiment_runs_v5" not in self._tables(con):
                return {"total": 0, "items": [], "datasets": [], "models": []}
            rows = con.execute(
                "SELECT run_id, group_id, dataset_id, model_id, seed, status, "
                "config_sha256, run_json, updated_at "
                "FROM experiment_runs_v5 ORDER BY updated_at DESC"
            ).fetchall()
        finally:
            con.close()

        items: list[dict[str, Any]] = []
        datasets: set[str] = set()
        models: set[str] = set()
        q = search.strip().lower()
        for r in rows:
            ds = str(r["dataset_id"])
            md = str(r["model_id"])
            st = str(r["status"])
            datasets.add(ds)
            models.add(md)
            if dataset and ds != dataset:
                continue
            if model and md != model:
                continue
            if status and st != status:
                continue
            if q and q not in f"{r['run_id']} {ds} {md} {st}".lower():
                continue
            rj = json.loads(str(r["run_json"]))
            metrics = rj.get("metrics") or {}
            resolved = self.resolve_effective_status(
                run_id=str(r["run_id"]),
                original_status=st,
                config_sha256=str(r["config_sha256"]),
            )
            items.append(
                {
                    "run_id": r["run_id"],
                    "group_id": r["group_id"],
                    "dataset_id": ds,
                    "model_id": md,
                    "seed": r["seed"],
                    "status": resolved["effective_status"],
                    "original_status": resolved["original_status"],
                    "recovery_status": resolved["recovery_status"],
                    "config_sha256": str(r["config_sha256"])[:12],
                    "accuracy": metrics.get("accuracy"),
                    "macro_f1": metrics.get("macro_f1"),
                    "roc_auc": metrics.get("roc_auc"),
                    "log_loss": metrics.get("log_loss"),
                    "train_seconds": metrics.get("train_seconds"),
                    "wall_seconds": rj.get("wall_seconds"),
                    "updated_at": r["updated_at"],
                }
            )
        return {
            "total": len(items),
            "datasets": sorted(datasets),
            "models": sorted(models),
            "items": items[:limit],
        }

    def list_models(self) -> dict[str, Any]:
        if not self.db_path.exists():
            return {"total": 0, "promoted": 0, "items": []}
        con = self._connect()
        try:
            if "model_registry_entries" not in self._tables(con):
                return {"total": 0, "promoted": 0, "items": []}
            rows = con.execute(
                "SELECT record_json FROM model_registry_entries ORDER BY registered_at DESC"
            ).fetchall()
        finally:
            con.close()
        items = [json.loads(str(r[0])) for r in rows]
        return {
            "total": len(items),
            "promoted": sum(1 for i in items if i.get("is_promoted")),
            "items": items,
        }

    def list_datasets(self) -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        if self.ds_v2_train.exists():
            rows = [
                json.loads(ln)
                for ln in self.ds_v2_train.read_text(encoding="utf-8").splitlines()
                if ln.strip()
            ]
            lbls = dict(sorted(collections.Counter(r.get("label", "") for r in rows).items()))
            provs = dict(
                sorted(collections.Counter(r.get("label_provenance", "") for r in rows).items())
            )
            items.append(
                {
                    "name": "SciFact Verifier Dataset v2 (Train)",
                    "version": "scifact-v2-bm25-full-abstract",
                    "license": "CC-BY-4.0",
                    "total_records": len(rows),
                    "gold_records": provs.get("SOURCE_ANNOTATED_GOLD", 0),
                    "weak_records": provs.get("WEAK_NEGATIVE_UNREVIEWED", 0),
                    "empty_evidence": sum(
                        1 for r in rows if not str(r.get("abstract_text", "")).strip()
                    ),
                    "labels": lbls,
                    "provenance": provs,
                    "readiness": "BINARY_TASK_A_READY / 3CLASS_AWAITING_REVIEW",
                }
            )
        if self.db_path.exists():
            con = self._connect()
            try:
                if "training_records_v9" not in self._tables(con):
                    comp_rows = []
                else:
                    comp_rows = con.execute(
                        "SELECT component, COUNT(*) AS cnt, "
                        "SUM(CASE WHEN training_eligible=1 THEN 1 ELSE 0 END) AS elig "
                        "FROM training_records_v9 GROUP BY component ORDER BY component"
                    ).fetchall()
            finally:
                con.close()
            for cr in comp_rows:
                items.append(
                    {
                        "name": f"SQLite v9 Training Pool — {cr['component']}",
                        "version": "sqlite-v9-inventoried",
                        "license": "Mixed (internal-observed / CC-BY-4.0)",
                        "total_records": int(cr["cnt"]),
                        "gold_records": int(cr["elig"] or 0),
                        "weak_records": int(cr["cnt"]) - int(cr["elig"] or 0),
                        "empty_evidence": None,
                        "labels": {},
                        "provenance": {},
                        "readiness": "INVENTORIED",
                    }
                )
        return {"total": len(items), "items": items}

    def list_memory(self, *, search: str = "", limit: int = 60) -> dict[str, Any]:
        if not self.db_path.exists():
            return {"total": 0, "items": []}
        con = self._connect()
        try:
            if "memory_records" not in self._tables(con):
                return {"total": 0, "items": []}
            rows = con.execute(
                "SELECT memory_id, memory_type, scope, status, dataset_id, model_id, "
                "record_json, created_at FROM memory_records ORDER BY created_at DESC"
            ).fetchall()
        finally:
            con.close()
        q = search.strip().lower()
        items = []
        for r in rows:
            rj = json.loads(str(r["record_json"]))
            title = str(rj.get("title") or rj.get("summary") or r["memory_id"])
            if (
                q
                and q not in f"{title} {r['memory_type']} {r['dataset_id']} {r['model_id']}".lower()
            ):
                continue
            items.append(
                {
                    "memory_id": r["memory_id"],
                    "memory_type": r["memory_type"],
                    "scope": r["scope"],
                    "status": r["status"],
                    "dataset_id": r["dataset_id"],
                    "model_id": r["model_id"],
                    "title": title[:160],
                    "created_at": r["created_at"],
                }
            )
        return {"total": len(items), "items": items[:limit]}

    def knowledge_graph(self) -> dict[str, Any]:
        """Build a bounded real graph from SQLite memories, claims & registered models."""
        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, str]] = []
        node_ids: set[str] = set()

        def add_node(nid: str, label: str, kind: str) -> None:
            if nid not in node_ids and len(nodes) < 60:
                node_ids.add(nid)
                nodes.append({"id": nid, "label": label[:42], "kind": kind})

        if self.db_path.exists():
            con = self._connect()
            try:
                tabs = self._tables(con)
                if "model_registry_entries" in tabs:
                    for m in con.execute(
                        "SELECT model_id, model_family, status FROM model_registry_entries"
                    ).fetchall():
                        add_node(f"model:{m['model_id']}", str(m["model_family"]), "model")
                if "scientific_claims" in tabs:
                    for c in con.execute(
                        "SELECT claim_id, category FROM scientific_claims LIMIT 10"
                    ).fetchall():
                        add_node(f"claim:{c['claim_id']}", f"Claim ({c['category']})", "claim")
                if "memory_records" in tabs:
                    for mr in con.execute(
                        "SELECT memory_id, memory_type, dataset_id, model_id, record_json "
                        "FROM memory_records LIMIT 24"
                    ).fetchall():
                        mid = f"mem:{mr['memory_id'][:8]}"
                        if mr["dataset_id"] and mr["model_id"]:
                            mlabel = f"{mr['dataset_id']} · {mr['model_id']}"
                        elif mr["dataset_id"]:
                            mlabel = f"{mr['memory_type']} · {mr['dataset_id']}"
                        else:
                            mlabel = str(mr["memory_type"])
                        add_node(mid, mlabel, "memory")
                        if mr["dataset_id"]:
                            did = f"ds:{mr['dataset_id']}"
                            add_node(did, str(mr["dataset_id"]), "dataset")
                            if mid in node_ids and did in node_ids:
                                edges.append(
                                    {"source": mid, "target": did, "relation": "OBSERVED_ON"}
                                )
                        if mr["model_id"]:
                            alid = f"algo:{mr['model_id']}"
                            add_node(alid, str(mr["model_id"]), "algorithm")
                            if mid in node_ids and alid in node_ids:
                                edges.append(
                                    {"source": mid, "target": alid, "relation": "EVALUATED"}
                                )
            finally:
                con.close()
        return {
            "nodes": nodes,
            "edges": edges,
            "total_nodes": len(nodes),
            "total_edges": len(edges),
        }

    def sandbox_status(self) -> dict[str, Any]:
        readiness = load_readiness(self.root / "execution_readiness.json")
        if readiness is None:
            return {"ready": False, "reason": "No execution_readiness.json found."}
        from researchforge.experiments import APPROVED_IMAGE_ID

        is_ok = bool(readiness.is_ready_for(image_id=APPROVED_IMAGE_ID))
        return {
            "ready": is_ok,
            "image_id": getattr(readiness, "image_id", APPROVED_IMAGE_ID),
            "runtime_user": "65534:65534",
            "network_disabled": True,
            "limits": {"cpus": 1.0, "memory_mb": 512, "pids_limit": 64},
        }

    def annotation_queue(
        self,
        *,
        flt: str = "all",
        search: str = "",
        pilot: bool = False,
        strategy: str = "sequential",
        blind: bool = True,
    ) -> dict[str, Any]:
        queue = self.get_queue()
        latest_map = self.ann_store.list_latest_by_record() if self.db_path.exists() else {}
        if pilot:
            pids = set(build_stratified_pilot(queue, pilot_size=30, seed=42)["record_ids"])
            source = [q for q in queue if q["record_id"] in pids]
        else:
            source = prioritize_queue(queue, strategy=strategy)
        q = search.strip().lower()
        items = []
        for raw in source:
            latest = latest_map.get(raw["record_id"])
            status = str(latest.review_status).lower() if latest else "unreviewed"
            if (
                flt != "all"
                and flt not in status
                and not (flt == "expert" and status == "expert_review")
            ):
                continue
            if q and q not in f"{raw['claim_text']} {raw['title']} {raw['record_id']}".lower():
                continue
            item = build_blind_item(raw, latest, blind=blind)
            if raw["record_id"] == "scifact_v2:train:0:10608397":
                item["quality_review_flag"] = True
            items.append(item)
        return {
            "total_full_queue": len(queue),
            "stats": (
                self.ann_store.summary_stats(total_queue=len(queue))
                if self.db_path.exists()
                else {}
            ),
            "items": items,
        }

    def annotation_assist(self, record_id: str) -> dict[str, Any] | None:
        raw = next((q for q in self.get_queue() if q["record_id"] == record_id), None)
        if raw is None:
            return None
        return analyze_claim_evidence(raw["claim_text"], raw["sentences"], top_k=3).to_dict()

    def save_annotation(self, rec: AnnotationRecord, *, n_sentences: int) -> dict[str, Any]:
        saved = self.ann_store.save_revision(rec, n_sentences=n_sentences)
        return {
            "saved": saved.model_dump(mode="json"),
            "stats": self.ann_store.summary_stats(total_queue=len(self.get_queue())),
        }
