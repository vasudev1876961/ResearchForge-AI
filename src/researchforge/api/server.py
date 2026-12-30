"""Localhost-only ResearchForge AI Web API server (Phase 10.2.7).

Zero unapproved dependencies; serves ``/api/v1/*`` and the redesigned multi-page
ResearchForge AI workspace SPA on ``http://127.0.0.1:8000``.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from researchforge.annotation.contracts import AnnotationLabel, AnnotationRecord
from researchforge.api.data_service import ResearchForgeDataService
from researchforge.core.errors import ValidationError

_STATIC_DIR = Path(__file__).parent / "static"


def make_api_handler(service: ResearchForgeDataService) -> type[BaseHTTPRequestHandler]:
    class ApiHandler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: object, req_id: str = "") -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Request-ID", req_id or str(uuid.uuid4()))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _send_static(self, rel_path: str) -> None:
            target = (_STATIC_DIR / rel_path).resolve()
            try:
                target.relative_to(_STATIC_DIR.resolve())
            except ValueError:
                self._send_json(403, {"error": "Forbidden"})
                return
            if not target.exists() or not target.is_file():
                target = _STATIC_DIR / "index.html"
            ctype = "text/html; charset=utf-8"
            if target.suffix == ".css":
                ctype = "text/css; charset=utf-8"
            elif target.suffix == ".js":
                ctype = "application/javascript; charset=utf-8"
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args: object) -> None:
            return

        def do_GET(self) -> None:
            req_id = str(uuid.uuid4())
            parsed = urlparse(self.path)
            p = parsed.path
            qs = parse_qs(parsed.query)
            if p == "/api/v1/health":
                self._send_json(200, service.health(), req_id)
            elif p == "/api/v1/capabilities":
                self._send_json(200, service.capabilities(), req_id)
            elif p == "/api/v1/overview":
                self._send_json(200, service.overview(), req_id)
            elif p == "/api/v1/experiments":
                self._send_json(
                    200,
                    service.list_experiments(
                        dataset=(qs.get("dataset") or [""])[0],
                        model=(qs.get("model") or [""])[0],
                        status=(qs.get("status") or [""])[0],
                        search=(qs.get("search") or [""])[0],
                    ),
                    req_id,
                )
            elif p == "/api/v1/models":
                self._send_json(200, service.list_models(), req_id)
            elif p == "/api/v1/datasets":
                self._send_json(200, service.list_datasets(), req_id)
            elif p == "/api/v1/memory":
                self._send_json(
                    200, service.list_memory(search=(qs.get("search") or [""])[0]), req_id
                )
            elif p == "/api/v1/knowledge-graph":
                self._send_json(200, service.knowledge_graph(), req_id)
            elif p == "/api/v1/sandbox":
                self._send_json(200, service.sandbox_status(), req_id)
            elif p == "/api/v1/annotations/queue":
                self._send_json(
                    200,
                    service.annotation_queue(
                        flt=(qs.get("filter") or ["all"])[0].lower(),
                        search=(qs.get("search") or [""])[0],
                        pilot=(qs.get("pilot") or ["0"])[0] == "1",
                        strategy=(qs.get("strategy") or ["sequential"])[0].lower(),
                    ),
                    req_id,
                )
            elif p.startswith("/api/v1/annotations/assist/"):
                rid = p.removeprefix("/api/v1/annotations/assist/")
                rep = service.annotation_assist(rid)
                if rep is None:
                    self._send_json(404, {"error": "Unknown record_id"}, req_id)
                else:
                    self._send_json(200, rep, req_id)
            elif p.startswith("/api/"):
                self._send_json(404, {"error": f"Unknown API endpoint: {p}"}, req_id)
            else:
                rel = "index.html" if p in ("/", "") else p.lstrip("/")
                self._send_static(rel)

        def do_POST(self) -> None:
            req_id = str(uuid.uuid4())
            if self.path != "/api/v1/annotations":
                self._send_json(404, {"error": "Not found"}, req_id)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                data = json.loads(self.rfile.read(length).decode("utf-8"))
                raw = next(
                    (
                        q
                        for q in service.get_queue()
                        if q["record_id"] == str(data.get("record_id", ""))
                    ),
                    None,
                )
                if raw is None:
                    self._send_json(404, {"error": "Unknown record_id"}, req_id)
                    return
                rec = AnnotationRecord(
                    record_id=raw["record_id"],
                    claim_id=raw["claim_id"],
                    document_id=raw["document_id"],
                    claim_text_hash=hashlib.sha256(raw["claim_text"].encode("utf-8")).hexdigest(),
                    evidence_text_hash=hashlib.sha256(
                        raw["abstract_text"].encode("utf-8")
                    ).hexdigest(),
                    reviewer_id=str(data.get("reviewer_id") or "vasud"),
                    assigned_label=AnnotationLabel(str(data["assigned_label"])),
                    selected_sentence_ids=[int(i) for i in data.get("selected_sentence_ids", [])],
                    confidence=int(data.get("confidence", 3)),
                    rationale=str(data.get("rationale", "")),
                    notes=str(data.get("notes", "")),
                    review_duration_seconds=max(
                        0.0, float(data.get("review_duration_seconds", 0.0))
                    ),
                )
                res = service.save_annotation(rec, n_sentences=len(raw["sentences"]))
                self._send_json(200, res, req_id)
            except (ValidationError, ValueError, KeyError) as exc:
                self._send_json(400, {"error": str(exc)}, req_id)

    return ApiHandler


def run_platform_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8000,
    runtime_root: Path | None = None,
) -> None:
    service = ResearchForgeDataService(runtime_root=runtime_root)
    server = ThreadingHTTPServer((host, port), make_api_handler(service))
    print(
        f"[ResearchForge AI Platform] http://{host}:{port} "
        f"| API=/api/v1/* | localhost-only | Ctrl+C to stop",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down ResearchForge AI platform server.")
    finally:
        server.server_close()
        service.close()
