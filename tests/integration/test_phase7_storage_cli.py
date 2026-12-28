"""Integration tests for Phase 7 SQLite v7 storage & stats/verify/integrity CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from researchforge.cli.main import app
from researchforge.core.config import load_config
from researchforge.evaluation import EvaluationStore

pytestmark = pytest.mark.integration


def test_phase7_cli_and_sqlite_v7_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RF_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RF_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("RF_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("RF_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("RF_CONFIG_DIR", str(tmp_path / "config"))

    cli = CliRunner()
    assert cli.invoke(app, ["stats", "methods"]).exit_code == 0
    desc = cli.invoke(app, ["stats", "describe", "[1.0, 2.0, 3.0, 4.0]"])
    assert desc.exit_code == 0
    assert json.loads(desc.output)["mean"] == pytest.approx(2.5)

    corr = cli.invoke(app, ["stats", "correct", "[0.01, 0.03, 0.2]", "--method", "HOLM"])
    assert corr.exit_code == 0

    vb = cli.invoke(app, ["verify", "benchmark"])
    assert vb.exit_code == 0
    assert json.loads(vb.output)["total_cases"] == 60

    aud = cli.invoke(
        app,
        ["integrity", "audit", "--ref", "test-study", "--overlap", "1", "--no-baseline"],
    )
    assert aud.exit_code == 0
    items = json.loads(aud.output)
    assert len(items) == 2

    fnd = cli.invoke(app, ["integrity", "findings"])
    assert fnd.exit_code == 0
    assert len(json.loads(fnd.output)) == 2

    store = EvaluationStore(load_config().paths.database_path)
    store.initialize()
    try:
        assert store.get_schema_version() == "7.0.0"
    finally:
        store.close()
