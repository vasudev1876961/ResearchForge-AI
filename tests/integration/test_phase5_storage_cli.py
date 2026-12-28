"""Integration tests for Phase 4->5 SQLite migration and dataset/model/benchmark CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from researchforge.cli.main import app
from researchforge.core.models import ResearchProject
from researchforge.execution import ExecutionStore
from researchforge.experiments import (
    EXPERIMENTS_SCHEMA_VERSION,
    MVP_BENCHMARK_DATASETS,
    MVP_BENCHMARK_MODELS,
    MVP_BENCHMARK_SEEDS,
    ExperimentStatus,
    ExperimentStore,
    expand_experiment_matrix,
)
from researchforge.storage.database import MetadataDatabase

pytestmark = pytest.mark.integration
runner = CliRunner()


def test_phase4_to_phase5_migration_and_cli(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "db" / "researchforge.sqlite"
    p1 = MetadataDatabase(db_path)
    p1.initialize()
    proj = ResearchProject(name="Legacy Before v5")
    p1.create_project(proj)
    p1.close()

    p4 = ExecutionStore(db_path)
    p4.initialize()
    p4.close()

    store = ExperimentStore(db_path)
    store.initialize()
    assert store.get_schema_version() == EXPERIMENTS_SCHEMA_VERSION

    # Phase 1 record preserved
    p1_check = MetadataDatabase(db_path)
    p1_check.initialize()
    assert p1_check.get_project(proj.project_id).name == "Legacy Before v5"
    p1_check.close()

    group, runs = expand_experiment_matrix(
        name="mig-group",
        datasets=MVP_BENCHMARK_DATASETS,
        models=MVP_BENCHMARK_MODELS,
        seeds=MVP_BENCHMARK_SEEDS,
    )
    store.save_group(group, runs)
    assert store.get_group(group.group_id).total_runs == 27
    assert len(store.list_group_runs(group.group_id)) == 27
    store.record_transition(
        runs[0].run_id, ExperimentStatus.AWAITING_APPROVAL, ExperimentStatus.APPROVED
    )
    store.close()

    env = {
        "RF_DATA_DIR": str(tmp_path / "data"),
        "RF_CACHE_DIR": str(tmp_path / "cache"),
        "RF_LOG_DIR": str(tmp_path / "logs"),
        "RF_ARTIFACT_DIR": str(tmp_path / "artifacts"),
        "RF_CONFIG_DIR": str(tmp_path / "config"),
    }
    assert runner.invoke(app, ["dataset", "list"], env=env).exit_code == 0
    assert runner.invoke(app, ["dataset", "inspect", "wine"], env=env).exit_code == 0
    assert runner.invoke(app, ["model", "list"], env=env).exit_code == 0
    assert runner.invoke(app, ["model", "inspect", "svm"], env=env).exit_code == 0
    assert (
        runner.invoke(
            app,
            ["model", "validate-config", "logistic_regression", "--params", '{"C": 1.0}'],
            env=env,
        ).exit_code
        == 0
    )
    prep = runner.invoke(app, ["benchmark", "prepare", "--name", "cli-27"], env=env)
    assert prep.exit_code == 0
    gid = json.loads(prep.stdout)["group"]["group_id"]
    insp = runner.invoke(app, ["benchmark", "inspect", gid], env=env)
    assert insp.exit_code == 0
    assert json.loads(insp.stdout)["run_count"] == 27
    assert runner.invoke(app, ["benchmark", "list"], env=env).exit_code == 0
