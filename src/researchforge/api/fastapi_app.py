"""FastAPI production-structured local backend wrapping ResearchForgeDataService (Phase 10.2.8).

Serves ``/api/v1/*``, OpenAPI at ``/docs``, and the production-built React SPA
from ``frontend/dist`` when present (falling back to ``src/researchforge/api/static``).
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from researchforge.annotation.contracts import AnnotationLabel, AnnotationRecord
from researchforge.api.data_service import ResearchForgeDataService
from researchforge.core.errors import ValidationError

_REPO_ROOT = Path(__file__).resolve().parents[3]
_REACT_DIST = _REPO_ROOT / "frontend" / "dist"
_FALLBACK_STATIC = Path(__file__).parent / "static"


class AnnotationSubmitBody(BaseModel):
    record_id: str = Field(min_length=1)
    reviewer_id: str = Field(default="vasud", min_length=1)
    assigned_label: AnnotationLabel
    selected_sentence_ids: list[int] = Field(default_factory=list)
    confidence: int = Field(default=3, ge=1, le=5)
    rationale: str = ""
    notes: str = ""
    review_duration_seconds: float = Field(default=0.0, ge=0.0)


def create_fastapi_app(
    *,
    runtime_root: Path | None = None,
    service: ResearchForgeDataService | None = None,
) -> FastAPI:
    svc = service or ResearchForgeDataService(runtime_root=runtime_root)
    app = FastAPI(
        title="ResearchForge AI API",
        version="1.0.0",
        description="Local-first autonomous scientific research & evidence review API.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:8000",
            "http://localhost:8000",
        ],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.middleware("http")
    async def security_and_request_id(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        req_id = str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/api/v1/health")
    def health() -> dict[str, Any]:
        return svc.health()

    @app.get("/api/v1/capabilities")
    def capabilities() -> dict[str, Any]:
        return svc.capabilities()

    @app.get("/api/v1/overview")
    def overview() -> dict[str, Any]:
        return svc.overview()

    @app.get("/api/v1/experiments")
    def experiments(
        dataset: str = Query(default=""),
        model: str = Query(default=""),
        status: str = Query(default=""),
        search: str = Query(default=""),
        limit: int = Query(default=250, ge=1, le=500),
    ) -> dict[str, Any]:
        return svc.list_experiments(
            dataset=dataset, model=model, status=status, search=search, limit=limit
        )

    @app.get("/api/v1/models")
    def models() -> dict[str, Any]:
        return svc.list_models()

    @app.get("/api/v1/datasets")
    def datasets() -> dict[str, Any]:
        return svc.list_datasets()

    @app.get("/api/v1/memory")
    def memory(
        search: str = Query(default=""),
        limit: int = Query(default=60, ge=1, le=200),
    ) -> dict[str, Any]:
        return svc.list_memory(search=search, limit=limit)

    @app.get("/api/v1/knowledge-graph")
    def knowledge_graph() -> dict[str, Any]:
        return svc.knowledge_graph()

    @app.get("/api/v1/sandbox")
    def sandbox() -> dict[str, Any]:
        return svc.sandbox_status()

    @app.get("/api/v1/annotations/queue")
    def annotation_queue(
        filter_status: str = Query(default="all", alias="filter"),
        search: str = Query(default=""),
        pilot: bool = Query(default=False),
        strategy: str = Query(default="sequential"),
        mode: str = Query(default="blind"),
    ) -> dict[str, Any]:
        return svc.annotation_queue(
            flt=filter_status.lower(),
            search=search,
            pilot=pilot,
            strategy=strategy.lower(),
            blind=mode.lower() not in ("revision", "adjudication"),
        )

    @app.get("/api/v1/annotations/assist/{record_id}")
    def annotation_assist(record_id: str) -> dict[str, Any]:
        rep = svc.annotation_assist(record_id)
        if rep is None:
            raise HTTPException(status_code=404, detail="Unknown record_id")
        return rep

    @app.post("/api/v1/annotations")
    def save_annotation(body: AnnotationSubmitBody) -> JSONResponse:
        raw = next((q for q in svc.get_queue() if q["record_id"] == body.record_id), None)
        if raw is None:
            raise HTTPException(status_code=404, detail="Unknown record_id")
        try:
            rec = AnnotationRecord(
                record_id=raw["record_id"],
                claim_id=raw["claim_id"],
                document_id=raw["document_id"],
                claim_text_hash=hashlib.sha256(raw["claim_text"].encode("utf-8")).hexdigest(),
                evidence_text_hash=hashlib.sha256(raw["abstract_text"].encode("utf-8")).hexdigest(),
                reviewer_id=body.reviewer_id,
                assigned_label=body.assigned_label,
                selected_sentence_ids=body.selected_sentence_ids,
                confidence=body.confidence,
                rationale=body.rationale,
                notes=body.notes,
                review_duration_seconds=body.review_duration_seconds,
            )
            res = svc.save_annotation(rec, n_sentences=len(raw["sentences"]))
            return JSONResponse(status_code=200, content=res)
        except ValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Serve production-built React SPA (or Phase 10.2.7 fallback static assets)
    spa_dir = _REACT_DIST if (_REACT_DIST / "index.html").exists() else _FALLBACK_STATIC
    assets_dir = spa_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> Response:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Unknown API endpoint")
        candidate = (spa_dir / full_path).resolve()
        try:
            candidate.relative_to(spa_dir.resolve())
            if full_path and candidate.exists() and candidate.is_file():
                return FileResponse(str(candidate))
        except ValueError:
            pass
        return FileResponse(str(spa_dir / "index.html"))

    return app
