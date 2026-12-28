"""Integration tests for Phase 6 SQLite v6 storage & debug/optimize CLI commands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from researchforge.cli.main import app
from researchforge.core.config import load_config
from researchforge.debugging import (
    DebuggerTrainingRecord,
    DebuggingStore,
    FailureCategory,
    FailureRecord,
    collect_failure_evidence,
    diagnose_failure,
)
from researchforge.optimization import OptimizationStore, RouterTrainingRecord

pytestmark = pytest.mark.integration


def test_debug_and_optimize_cli_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RF_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RF_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("RF_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("RF_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("RF_CONFIG_DIR", str(tmp_path / "config"))

    db_path = load_config().paths.database_path
    dstore = DebuggingStore(db_path)
    dstore.initialize()
    try:
        ev = collect_failure_evidence(exit_code=1, stderr="SyntaxError: invalid syntax")
        rec = FailureRecord(
            category=FailureCategory.SOURCE_CODE, summary="Syntax error", evidence=ev
        )
        dstore.save_failure(rec)
        dstore.save_training_record(
            DebuggerTrainingRecord(
                failure_id=rec.failure_id,
                category=rec.category,
                is_synthetic=True,
                ineligibility_reason="synthetic fixture",
            )
        )
        diag = diagnose_failure(rec)
        dstore.save_diagnosis(diag)
    finally:
        dstore.close()

    ostore = OptimizationStore(db_path)
    ostore.initialize()
    try:
        ostore.save_router_record(
            RouterTrainingRecord(
                available_strategies=("random_search", "grid_search"),
                selected_strategy="random_search",
                budget_trials=5,
            )
        )
    finally:
        ostore.close()

    cli = CliRunner()
    assert cli.invoke(app, ["debug", "fixtures"]).exit_code == 0
    assert cli.invoke(app, ["debug", "list"]).exit_code == 0
    assert cli.invoke(app, ["debug", "inspect", rec.failure_id]).exit_code == 0
    assert cli.invoke(app, ["debug", "diagnose", rec.failure_id]).exit_code == 0
    assert cli.invoke(app, ["debug", "training-records"]).exit_code == 0

    strats = cli.invoke(app, ["optimize", "strategies"])
    assert strats.exit_code == 0
    assert "optuna_tpe" in strats.output

    assert cli.invoke(app, ["optimize", "spaces"]).exit_code == 0

    prep = cli.invoke(app, ["optimize", "prepare", "--name", "cli-opt-test", "--trials", "4"])
    assert prep.exit_code == 0, prep.output
    study_id = json.loads(prep.output)["study"]["study_id"]

    assert cli.invoke(app, ["optimize", "inspect", study_id]).exit_code == 0
    assert (
        cli.invoke(app, ["optimize", "approve", study_id, "--approved-by", "tester"]).exit_code == 0
    )
    assert cli.invoke(app, ["optimize", "status", study_id]).exit_code == 0
    assert cli.invoke(app, ["optimize", "best", study_id]).exit_code == 0
    assert cli.invoke(app, ["optimize", "cancel", study_id]).exit_code == 0
