"""Integration tests for Gate C/E: ExperimentRunner, SequentialScheduler, and new CLI commands."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from researchforge.cli.main import app
from researchforge.core.errors import SecurityError
from researchforge.execution.contracts import (
    ExecutionRequest,
    ExecutionResult,
    ExecutionStatus,
    ExecutionTelemetry,
    ResultClassification,
)
from researchforge.execution.readiness import ExecutionReadinessRecord, save_readiness
from researchforge.experiments import (
    APPROVED_IMAGE_ID,
    ExperimentRunner,
    ExperimentStatus,
    ExperimentStore,
    SequentialScheduler,
    create_group_approval,
    expand_experiment_matrix,
)

pytestmark = pytest.mark.integration


class _FakeWslRunner:
    """Offline double simulating container outputs without touching Docker."""

    def __init__(self, mode: str = "ok") -> None:
        self.mode = mode
        self.calls: int = 0

    def run_container(
        self,
        request: ExecutionRequest,
        *,
        source_dir: Path | str,
        output_dir: Path | str,
        input_dir: Path | str | None = None,
    ) -> ExecutionResult:
        self.calls += 1
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        if self.mode == "timeout":
            return ExecutionResult(
                execution_id=request.execution_id,
                backend_name="docker_wsl2",
                status=ExecutionStatus.TIMED_OUT,
                classification=ResultClassification.FAILED_EXECUTION,
                is_mock=False,
                stdout="",
                stderr="timeout",
                telemetry=ExecutionTelemetry(duration_seconds=1.0, is_measured=True),
                error="Exceeded wall_timeout_seconds",
            )
        # Write valid metrics, split_manifest, and predictions.csv
        metrics = {
            "accuracy": 1.0 if self.mode == "ok" else 0.5,
            "balanced_accuracy": 1.0,
            "macro_f1": 1.0,
            "weighted_f1": 1.0,
            "precision_macro": 1.0,
            "recall_macro": 1.0,
            "roc_auc": 1.0,
            "log_loss": 0.105361,
            "train_seconds": 0.01,
            "inference_seconds": 0.005,
        }
        (out / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
        (out / "split_manifest.json").write_text(
            json.dumps({"split_sha256": "a" * 64, "overlap_count": 0}),
            encoding="utf-8",
        )
        (out / "predictions.csv").write_text(
            "sample_index,y_true,y_pred,prob_class_0,prob_class_1\n0,0,0,0.9,0.1\n1,1,1,0.1,0.9\n",
            encoding="utf-8",
        )
        return ExecutionResult(
            execution_id=request.execution_id,
            backend_name="docker_wsl2",
            status=ExecutionStatus.COMPLETED,
            classification=ResultClassification.OBSERVED_RESULT,
            is_mock=False,
            stdout="{}",
            stderr="",
            telemetry=ExecutionTelemetry(duration_seconds=0.1, exit_code=0, is_measured=True),
        )


def _seed_readiness(runtime_root: Path) -> None:
    rec = ExecutionReadinessRecord(
        image_id=APPROVED_IMAGE_ID,
        docker_version="29.10.2",
        policy_version="1.0.0",
        controls_verified={
            "non_root": True,
            "readonly_rootfs": True,
            "network_disabled": True,
            "caps_dropped": True,
            "no_new_privileges": True,
            "no_docker_socket": True,
            "resource_limits": True,
            "timeout_cleanup": True,
        },
    )
    save_readiness(runtime_root / "execution_readiness.json", rec)


def test_runner_and_scheduler_happy_restart_and_failures(tmp_path: Path) -> None:
    runtime_root = tmp_path / "runtime"
    db_path = runtime_root / "data" / "exp.db"
    store = ExperimentStore(db_path)
    store.initialize()
    try:
        # 1. Fail closed without readiness file
        group, runs = expand_experiment_matrix(
            name="sched-ok",
            datasets=("breast_cancer",),
            models=("logistic_regression",),
            seeds=(42, 123),
        )
        store.save_group(group, runs)
        approval = create_group_approval(group, runs, approved_by="tester")
        store.save_group_approval(approval)
        fake = _FakeWslRunner(mode="ok")
        runner = ExperimentRunner(
            store=store,
            runtime_root=runtime_root,
            wsl_runner=fake,  # type: ignore[arg-type]
        )
        scheduler = SequentialScheduler(store=store, runner=runner)

        with pytest.raises(SecurityError, match="not marked approved"):
            scheduler.run_group(group_id=group.group_id, approval=approval)

        store.update_group(
            group.model_copy(
                update={
                    "approval_granted": True,
                    "approved_by": "tester",
                    "status": ExperimentStatus.APPROVED,
                }
            )
        )
        with pytest.raises(SecurityError, match="readiness"):
            scheduler.run_group(group_id=group.group_id, approval=approval)

        # 2. Run 1st run with limit=1, then resume 2nd (restart recovery)
        _seed_readiness(runtime_root)
        res1 = scheduler.run_group(
            group_id=group.group_id, approval=approval, run_tag="t1", limit=1
        )
        assert res1.executed_count == 1
        assert res1.group_status == ExperimentStatus.PARTIALLY_COMPLETED

        res2 = scheduler.run_group(group_id=group.group_id, approval=approval, run_tag="t1")
        assert res2.executed_count == 1
        assert res2.completed_count == 2
        assert res2.group_status == ExperimentStatus.COMPLETED

        # Re-running discovers 0 pending (duplicate prevention)
        res3 = scheduler.run_group(group_id=group.group_id, approval=approval, run_tag="t1")
        assert res3.executed_count == 0
        assert fake.calls == 2

        # 3. Verification failure path
        g_bad, r_bad = expand_experiment_matrix(
            name="sched-bad",
            datasets=("breast_cancer",),
            models=("logistic_regression",),
            seeds=(42,),
        )
        store.save_group(g_bad, r_bad)
        a_bad = create_group_approval(g_bad, r_bad, approved_by="tester")
        store.save_group_approval(a_bad)
        store.update_group(
            g_bad.model_copy(update={"approval_granted": True, "status": ExperimentStatus.APPROVED})
        )
        sched_bad = SequentialScheduler(
            store=store,
            runner=ExperimentRunner(
                store=store,
                runtime_root=runtime_root,
                wsl_runner=_FakeWslRunner(mode="mismatch"),  # type: ignore[arg-type]
            ),
        )
        out_bad = sched_bad.run_group(group_id=g_bad.group_id, approval=a_bad, run_tag="t2")
        assert out_bad.failed_count == 1
        assert out_bad.group_status == ExperimentStatus.FAILED

        # 4. Timeout path
        g_to, r_to = expand_experiment_matrix(
            name="sched-to",
            datasets=("breast_cancer",),
            models=("logistic_regression",),
            seeds=(42,),
        )
        store.save_group(g_to, r_to)
        a_to = create_group_approval(g_to, r_to, approved_by="tester")
        store.save_group_approval(a_to)
        store.update_group(
            g_to.model_copy(update={"approval_granted": True, "status": ExperimentStatus.APPROVED})
        )
        sched_to = SequentialScheduler(
            store=store,
            runner=ExperimentRunner(
                store=store,
                runtime_root=runtime_root,
                wsl_runner=_FakeWslRunner(mode="timeout"),  # type: ignore[arg-type]
            ),
        )
        out_to = sched_to.run_group(group_id=g_to.group_id, approval=a_to, run_tag="t3")
        assert out_to.failed_count == 1
        assert store.get_run(r_to[0].run_id).status == ExperimentStatus.TIMED_OUT
    finally:
        store.close()


def test_new_benchmark_and_experiment_cli_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RF_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RF_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("RF_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("RF_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("RF_CONFIG_DIR", str(tmp_path / "config"))

    cli = CliRunner()
    prep = cli.invoke(app, ["benchmark", "prepare", "--name", "cli-test-bench"])
    assert prep.exit_code == 0, prep.output
    data: dict[str, Any] = json.loads(prep.output)
    group_id = data["group"]["group_id"]

    appr = cli.invoke(
        app,
        ["benchmark", "approve", group_id, "--approved-by", "cli-tester", "--note", "ok"],
    )
    assert appr.exit_code == 0, appr.output

    st = cli.invoke(app, ["benchmark", "status", group_id])
    assert st.exit_code == 0, st.output
    assert json.loads(st.output)["approval_granted"] is True

    rep = cli.invoke(app, ["benchmark", "report", group_id])
    assert rep.exit_code == 0, rep.output

    insp = cli.invoke(app, ["benchmark", "inspect", group_id])
    assert insp.exit_code == 0, insp.output
    run_id = json.loads(insp.output)["runs"][0]["run_id"]

    e_insp = cli.invoke(app, ["experiment", "inspect", run_id])
    assert e_insp.exit_code == 0, e_insp.output

    e_met = cli.invoke(app, ["experiment", "metrics", run_id])
    assert e_met.exit_code == 0, e_met.output
