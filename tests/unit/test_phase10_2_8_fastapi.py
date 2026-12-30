"""Phase 10.2.8 FastAPI integration tests using isolated disposable temp runtime."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from researchforge.api.fastapi_app import create_fastapi_app

pytestmark = pytest.mark.unit


def test_fastapi_routes_and_annotation_save(tmp_path: Path) -> None:
    ds_dir = tmp_path / "phase10_2_4" / "verifier_dataset_v2"
    ds_dir.mkdir(parents=True)
    row = {
        "source_id": "scifact_v2:train:1:100",
        "claim_id": "1",
        "doc_id": "100",
        "claim_text": "Drug X reduces tumor size by 25%.",
        "title": "Trial X",
        "abstract_text": "Drug X reduced tumor size by 25%. Safety was acceptable.",
        "label": "INSUFFICIENT_EVIDENCE",
        "label_provenance": "WEAK_NEGATIVE_UNREVIEWED",
        "retrieval_score": 9.5,
    }
    (ds_dir / "verifier_dataset_v2_train.jsonl").write_text(
        json.dumps(row) + "\n", encoding="utf-8"
    )
    (tmp_path / "data").mkdir(parents=True)
    app = create_fastapi_app(runtime_root=tmp_path)
    app.state = getattr(app, "state", None)
    from researchforge.api import ResearchForgeDataService

    svc = ResearchForgeDataService(runtime_root=tmp_path)
    svc.ann_store.initialize()
    client = TestClient(create_fastapi_app(service=svc))
    try:
        for path in (
            "/api/v1/health",
            "/api/v1/capabilities",
            "/api/v1/overview",
            "/api/v1/experiments",
            "/api/v1/models",
            "/api/v1/datasets",
            "/api/v1/memory",
            "/api/v1/knowledge-graph",
            "/api/v1/sandbox",
            "/api/v1/annotations/queue",
            "/api/v1/annotations/assist/scifact_v2:train:1:100",
        ):
            res = client.get(path)
            assert res.status_code == 200, f"{path} failed: {res.text}"
            assert "x-request-id" in res.headers

        assert client.get("/api/v1/annotations/assist/missing").status_code == 404
        assert client.get("/api/v1/nope").status_code == 404
        assert client.get("/").status_code == 200

        post = client.post(
            "/api/v1/annotations",
            json={
                "record_id": "scifact_v2:train:1:100",
                "reviewer_id": "test",
                "assigned_label": "INSUFFICIENT_EVIDENCE",
                "confidence": 4,
            },
        )
        assert post.status_code == 200
        assert post.json()["saved"]["revision_number"] == 1
        assert (
            client.post(
                "/api/v1/annotations",
                json={"record_id": "missing", "assigned_label": "SKIP"},
            ).status_code
            == 404
        )
    finally:
        svc.close()
