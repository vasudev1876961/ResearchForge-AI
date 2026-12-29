"""Integration tests for Phase 8 SQLite v8 MemoryStore & memory/snapshot/reproduce CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from researchforge.cli.main import app
from researchforge.core.config import load_config
from researchforge.memory import (
    MemoryEpistemicLevel,
    MemoryProvenance,
    MemoryStatus,
    MemoryStore,
    MemoryType,
    ReproducibilityManifest,
    build_admitted_memory_record,
)

pytestmark = pytest.mark.integration


def test_memory_store_idempotency_transitions_and_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RF_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RF_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("RF_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("RF_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("RF_CONFIG_DIR", str(tmp_path / "config"))

    db_path = load_config().paths.database_path
    store = MemoryStore(db_path)
    store.initialize()
    try:
        assert store.get_schema_version() == "8.0.0"
        rec = build_admitted_memory_record(
            memory_type=MemoryType.NEGATIVE_RESULT,
            title="Pilot negative result",
            content="No macro F1 improvement over baseline on breast_cancer.",
            dataset_id="breast_cancer",
            model_id="logistic_regression",
            provenance=MemoryProvenance(
                source_type="optimization",
                source_id="p6-neg",
                project_id="proj-1",
                epistemic_level=MemoryEpistemicLevel.INDEPENDENTLY_VERIFIED,
            ),
        )
        _, created1 = store.ingest(rec)
        _, created2 = store.ingest(rec)
        assert created1 is True and created2 is False

        moved = store.transition_status(rec.memory_id, MemoryStatus.STALE)
        assert moved.status == MemoryStatus.STALE

        store.save_repro_manifest(
            ReproducibilityManifest(
                source_run_id="r1",
                dataset_id="breast_cancer",
                model_id="logistic_regression",
                config_sha256="a" * 64,
                image_id="sha256:test",
            )
        )
    finally:
        store.close()

    cli = CliRunner()
    assert cli.invoke(app, ["memory", "benchmark"]).exit_code == 0
    lst = cli.invoke(app, ["memory", "list", "--project", "proj-1"])
    assert lst.exit_code == 0
    assert len(json.loads(lst.output)) == 1

    srch = cli.invoke(app, ["memory", "search", "negative breast_cancer", "--project", "proj-1"])
    assert srch.exit_code == 0
    assert len(json.loads(srch.output)["results"]) == 1

    # Cross-project search returns 0
    srch_other = cli.invoke(
        app, ["memory", "search", "negative breast_cancer", "--project", "proj-other"]
    )
    assert srch_other.exit_code == 0
    assert len(json.loads(srch_other.output)["results"]) == 0

    snap = cli.invoke(app, ["snapshot", "create", "--project", "proj-1"])
    assert snap.exit_code == 0
    assert json.loads(snap.output)["memory_count"] == 1
    assert cli.invoke(app, ["snapshot", "list"]).exit_code == 0
    assert cli.invoke(app, ["reproduce", "list"]).exit_code == 0
