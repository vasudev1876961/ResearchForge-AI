"""CLI tests using Typer CliRunner with isolated temporary runtime dirs (WP1.16)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from researchforge.cli.main import app

pytestmark = pytest.mark.integration
runner = CliRunner()


def _env_for(tmp_path: Path) -> dict[str, str]:
    return {
        "RF_DATA_DIR": str(tmp_path / "data"),
        "RF_CACHE_DIR": str(tmp_path / "cache"),
        "RF_LOG_DIR": str(tmp_path / "logs"),
        "RF_ARTIFACT_DIR": str(tmp_path / "artifacts"),
        "RF_CONFIG_DIR": str(tmp_path / "config"),
    }


def test_cli_help_and_version() -> None:
    res_help = runner.invoke(app, ["--help"])
    assert res_help.exit_code == 0
    assert "researchforge" in res_help.stdout.lower()

    res_ver = runner.invoke(app, ["--version"])
    assert res_ver.exit_code == 0
    assert "0.1.0" in res_ver.stdout


def test_cli_full_workflow(tmp_path: Path) -> None:
    env = _env_for(tmp_path)

    # Init twice (idempotent)
    r1 = runner.invoke(app, ["init", "--json"], env=env)
    assert r1.exit_code == 0
    assert json.loads(r1.stdout)["status"] == "initialized"

    r2 = runner.invoke(app, ["init", "--json"], env=env)
    assert r2.exit_code == 0
    assert json.loads(r2.stdout)["status"] == "already_initialized"

    # Status
    st = runner.invoke(app, ["status", "--json"], env=env)
    assert st.exit_code == 0
    assert json.loads(st.stdout)["initialized"] is True

    # Verify env
    ve = runner.invoke(app, ["verify-env", "--json"], env=env)
    assert ve.exit_code == 0
    assert json.loads(ve.stdout)["phase1_usable"] is True

    # Config show
    cs = runner.invoke(app, ["config", "show", "--json"], env=env)
    assert cs.exit_code == 0
    assert json.loads(cs.stdout)["allow_untrusted_execution"] is False

    # Project create / list / show
    pc = runner.invoke(
        app, ["project", "create", "Demo Study", "--domain", "cv", "--json"], env=env
    )
    assert pc.exit_code == 0
    project_id = json.loads(pc.stdout)["project_id"]

    pl = runner.invoke(app, ["project", "list", "--json"], env=env)
    assert pl.exit_code == 0
    assert len(json.loads(pl.stdout)) == 1

    ps = runner.invoke(app, ["project", "show", project_id, "--json"], env=env)
    assert ps.exit_code == 0
    assert json.loads(ps.stdout)["name"] == "Demo Study"

    # Missing project exits non-zero
    pm = runner.invoke(app, ["project", "show", "missing-id"], env=env)
    assert pm.exit_code != 0

    # Artifact add / list / verify
    sample = tmp_path / "sample.txt"
    sample.write_text("hello researchforge", encoding="utf-8")
    aa = runner.invoke(
        app, ["artifact", "add", str(sample), "--project-id", project_id, "--json"], env=env
    )
    assert aa.exit_code == 0
    sha = json.loads(aa.stdout)["sha256"]

    al = runner.invoke(app, ["artifact", "list", "--json"], env=env)
    assert al.exit_code == 0
    assert len(json.loads(al.stdout)) == 1

    av = runner.invoke(app, ["artifact", "verify", sha, "--json"], env=env)
    assert av.exit_code == 0
    assert json.loads(av.stdout)["valid"] is True

    # Missing digest fails verification
    av_bad = runner.invoke(app, ["artifact", "verify", "f" * 64, "--json"], env=env)
    assert av_bad.exit_code == 1
    assert json.loads(av_bad.stdout)["valid"] is False
