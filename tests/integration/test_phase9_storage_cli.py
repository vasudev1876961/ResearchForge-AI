"""Integration tests for Phase 9 SQLite v9 TrainingDataStore & CLI commands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from researchforge.cli.main import app
from researchforge.core.config import load_config
from researchforge.training_data import (
    IntelligenceComponent,
    LabelOrigin,
    TrainingDataStore,
    TrainingRecord,
    record_content_hash,
)

pytestmark = pytest.mark.integration


def test_training_data_store_and_cli_end_to_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RF_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RF_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("RF_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("RF_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("RF_CONFIG_DIR", str(tmp_path / "config"))

    store = TrainingDataStore(load_config().paths.database_path)
    store.initialize()
    try:
        assert store.get_schema_version() == "9.0.0"
        rec = TrainingRecord(
            component=IntelligenceComponent.EXPERIMENT_PREDICTOR,
            source_id="p5-r1",
            group_id="ds:iris",
            text="iris logistic regression",
            label="0.95",
            label_origin=LabelOrigin.EXECUTION_VERIFIED,
            license_spdx="internal-observed",
            training_eligible=True,
            content_sha256=record_content_hash(
                component=IntelligenceComponent.EXPERIMENT_PREDICTOR,
                source_id="p5-r1",
                group_id="ds:iris",
                text="iris logistic regression",
                label="0.95",
            ),
        )
        assert store.save_record(rec) is True
        assert store.save_record(rec) is False
    finally:
        store.close()

    cli = CliRunner()
    assert cli.invoke(app, ["training-data", "sources"]).exit_code == 0
    assert cli.invoke(app, ["training-data", "benchmark"]).exit_code == 0
    inv = cli.invoke(app, ["training-data", "inventory"])
    assert inv.exit_code == 0 and len(json.loads(inv.output)) == 1
    rd = cli.invoke(app, ["training-data", "readiness"])
    assert rd.exit_code == 0 and len(json.loads(rd.output)) == 6
    ann = cli.invoke(
        app,
        ["annotation", "record", rec.record_id, "--reviewer", "human-1", "--status", "APPROVED"],
    )
    assert ann.exit_code == 0
