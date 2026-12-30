"""Zero-dependency local HTTP workbench server for human evidence annotation (Phase 10.2.5)."""

from __future__ import annotations

import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from researchforge.annotation.assistance import (
    analyze_claim_evidence,
    build_stratified_pilot,
    prioritize_queue,
)
from researchforge.annotation.contracts import AnnotationLabel, AnnotationRecord
from researchforge.annotation.storage import AnnotationStore, split_abstract_sentences
from researchforge.core.errors import ValidationError

_STATIC_INDEX = Path(__file__).parent / "static" / "index.html"


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def load_review_queue(dataset_jsonl: Path) -> list[dict[str, Any]]:
    """Load the complete eligible unreviewed weak-negative queue (all 304 train rows)."""
    rows = [
        json.loads(ln)
        for ln in dataset_jsonl.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    queue: list[dict[str, Any]] = []
    for idx, row in enumerate(rows):
        if row.get("label_provenance") != "WEAK_NEGATIVE_UNREVIEWED":
            continue
        sentences = split_abstract_sentences(str(row.get("abstract_text", "")))
        queue.append(
            {
                "index": len(queue),
                "source_row": idx,
                "record_id": str(row["source_id"]),
                "claim_id": str(row["claim_id"]),
                "document_id": str(row["doc_id"]),
                "claim_text": str(row["claim_text"]),
                "title": str(row.get("title", "")),
                "abstract_text": str(row.get("abstract_text", "")),
                "sentences": sentences,
                "retrieval_score": row.get("retrieval_score"),
                "dataset_source": "scifact-v2-bm25-full-abstract",
            }
        )
    return queue


def build_blind_item(
    raw_item: dict[str, Any],
    latest: AnnotationRecord | None,
    *,
    blind: bool = True,
) -> dict[str, Any]:
    """Strip weak/prior labels before the reviewer submits an independent judgment."""
    base: dict[str, Any] = {
        "index": raw_item["index"],
        "record_id": raw_item["record_id"],
        "claim_id": raw_item["claim_id"],
        "document_id": raw_item["document_id"],
        "claim_text": raw_item["claim_text"],
        "title": raw_item["title"],
        "abstract_text": raw_item["abstract_text"],
        "sentences": raw_item["sentences"],
        "dataset_source": raw_item["dataset_source"],
        "review_status": "UNREVIEWED"
        if blind
        else (str(latest.review_status) if latest else "UNREVIEWED"),
        "has_prior_annotation": latest is not None,
    }
    if not blind:
        base["latest_annotation"] = latest.model_dump(mode="json") if latest else None
    return base


def make_handler(
    *,
    store: AnnotationStore,
    queue: list[dict[str, Any]],
) -> type[BaseHTTPRequestHandler]:
    by_id = {item["record_id"]: item for item in queue}

    class WorkbenchHandler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: object) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return  # keep terminal clean

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                html = _STATIC_INDEX.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return
            if parsed.path == "/api/stats":
                self._send_json(200, store.summary_stats(total_queue=len(queue)))
                return
            if parsed.path == "/api/pilot":
                self._send_json(200, build_stratified_pilot(queue, pilot_size=30, seed=42))
                return
            if parsed.path.startswith("/api/assist/"):
                rid = parsed.path.removeprefix("/api/assist/")
                raw = by_id.get(rid)
                if raw is None:
                    self._send_json(404, {"error": "Unknown record_id"})
                    return
                rep = analyze_claim_evidence(raw["claim_text"], raw["sentences"], top_k=3)
                self._send_json(200, rep.to_dict())
                return
            if parsed.path == "/api/queue":
                qs = parse_qs(parsed.query)
                flt = (qs.get("filter") or ["all"])[0].lower()
                search = (qs.get("search") or [""])[0].strip().lower()
                pilot = (qs.get("pilot") or ["0"])[0] == "1"
                strategy = (qs.get("strategy") or ["sequential"])[0].lower()
                latest_map = store.list_latest_by_record()
                items = []
                if pilot:
                    pilot_ids = set(
                        build_stratified_pilot(queue, pilot_size=30, seed=42)["record_ids"]
                    )
                    source_list = [q for q in queue if q["record_id"] in pilot_ids]
                else:
                    source_list = prioritize_queue(queue, strategy=strategy)
                for raw in source_list:
                    latest = latest_map.get(raw["record_id"])
                    status = str(latest.review_status).lower() if latest else "unreviewed"
                    if (
                        flt != "all"
                        and flt not in status
                        and not (flt == "expert" and status == "expert_review")
                    ):
                        continue
                    if search and search not in (
                        f"{raw['claim_text']} {raw['title']} {raw['record_id']}".lower()
                    ):
                        continue
                    items.append(build_blind_item(raw, latest))
                self._send_json(200, {"total_full_queue": len(queue), "items": items})
                return
            if parsed.path.startswith("/api/history/"):
                rid = parsed.path.removeprefix("/api/history/")
                hist = [r.model_dump(mode="json") for r in store.history_for_record(rid)]
                self._send_json(200, {"record_id": rid, "revisions": hist})
                return
            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:
            if self.path != "/api/annotate":
                self._send_json(404, {"error": "Not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                data = json.loads(self.rfile.read(length).decode("utf-8"))
                raw = by_id.get(str(data.get("record_id", "")))
                if raw is None:
                    self._send_json(404, {"error": "Unknown record_id"})
                    return
                rec = AnnotationRecord(
                    record_id=raw["record_id"],
                    claim_id=raw["claim_id"],
                    document_id=raw["document_id"],
                    claim_text_hash=_sha256_text(raw["claim_text"]),
                    evidence_text_hash=_sha256_text(raw["abstract_text"]),
                    reviewer_id=str(data.get("reviewer_id") or "reviewer-1"),
                    assigned_label=AnnotationLabel(str(data["assigned_label"])),
                    selected_sentence_ids=[int(i) for i in data.get("selected_sentence_ids", [])],
                    confidence=int(data.get("confidence", 3)),
                    rationale=str(data.get("rationale", "")),
                    notes=str(data.get("notes", "")),
                    review_duration_seconds=max(
                        0.0, float(data.get("review_duration_seconds", 0.0))
                    ),
                )
                saved = store.save_revision(rec, n_sentences=len(raw["sentences"]))
                self._send_json(
                    200,
                    {
                        "saved": saved.model_dump(mode="json"),
                        "stats": store.summary_stats(total_queue=len(queue)),
                    },
                )
            except (ValidationError, ValueError, KeyError) as exc:
                self._send_json(400, {"error": str(exc)})

    return WorkbenchHandler


def run_workbench(
    *,
    dataset_jsonl: Path,
    db_path: Path,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> None:
    store = AnnotationStore(db_path)
    store.initialize()
    queue = load_review_queue(dataset_jsonl)
    server = ThreadingHTTPServer((host, port), make_handler(store=store, queue=queue))
    print(
        f"[ResearchForge Annotation Workbench] http://{host}:{port} "
        f"| queue={len(queue)} records | blind mode=ON | Ctrl+C to stop",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down workbench.")
    finally:
        server.server_close()
        store.close()
