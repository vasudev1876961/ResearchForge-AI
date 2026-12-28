"""Deterministic application-level experiment runner (Gate C1).

Reuses the existing `WslDockerRunner` and `ExecutionReadinessRecord` — never runs
scientific code directly on the Windows host.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from researchforge.core.errors import SecurityError, ValidationError
from researchforge.core.models import utc_now
from researchforge.execution.contracts import (
    ExecutionRequest,
    ExecutionResourceLimits,
    ExecutionStatus,
)
from researchforge.execution.readiness import ExecutionReadinessRecord, load_readiness
from researchforge.execution.wsl import WslDockerRunner
from researchforge.experiments.approvals import (
    APPROVED_IMAGE_ID,
    DEFAULT_ENTRYPOINT,
    ExperimentGroupApproval,
    verify_group_approval_for_run,
)
from researchforge.experiments.contracts import (
    ExperimentGroup,
    ExperimentRunRecord,
    ExperimentStatus,
)
from researchforge.experiments.metrics import load_predictions_csv, verify_reported_metrics
from researchforge.experiments.registries import get_algorithm, get_dataset, validate_model_config
from researchforge.experiments.storage import ExperimentStore
from researchforge.experiments.template import (
    TRUSTED_EXPERIMENT_TEMPLATE,
    template_sha256,
)


def _check_output_dir_safety(output_dir: Path, *, max_total_bytes: int) -> int:
    """Reject symlinks and enforce aggregate artifact byte limit."""
    total_bytes = 0
    for item in output_dir.rglob("*"):
        if item.is_symlink():
            raise SecurityError(f"Symlink artifact rejected in output directory: {item.name}")
        if item.is_file():
            total_bytes += item.stat().st_size
            if total_bytes > max_total_bytes:
                raise SecurityError(
                    f"Output artifact size ({total_bytes} B) exceeds limit ({max_total_bytes} B)."
                )
    return total_bytes


def default_runtime_root() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()))
    return base / "ResearchForgeAI"


class ExperimentRunner:
    """Runs a single approved experiment inside the hardened WSL2 Docker sandbox."""

    def __init__(
        self,
        *,
        store: ExperimentStore,
        runtime_root: Path | None = None,
        wsl_runner: WslDockerRunner | None = None,
        image_id: str = APPROVED_IMAGE_ID,
        policy_version: str = "1.0.0",
    ) -> None:
        self._store = store
        self._runtime_root = runtime_root or default_runtime_root()
        self._wsl = wsl_runner or WslDockerRunner()
        self._image_id = image_id
        self._policy_version = policy_version

    def _verify_readiness(self) -> ExecutionReadinessRecord:
        readiness_path = self._runtime_root / "execution_readiness.json"
        rec = load_readiness(readiness_path)
        if rec is None or not rec.is_ready_for(
            image_id=self._image_id, policy_version=self._policy_version
        ):
            raise SecurityError(
                "Sandbox readiness check failed or invalidated for current image/policy."
            )
        return rec

    def _transition_and_save(
        self,
        run: ExperimentRunRecord,
        new_status: ExperimentStatus,
        *,
        reason: str = "",
        **updates: Any,
    ) -> ExperimentRunRecord:
        old = run.status
        updated = run.model_copy(update={"status": new_status, "updated_at": utc_now(), **updates})
        self._store.update_run(updated)
        if old != new_status:
            self._store.record_transition(run.run_id, old, new_status, reason=reason)
        return updated

    def run_single(
        self,
        *,
        group: ExperimentGroup,
        run: ExperimentRunRecord,
        approval: ExperimentGroupApproval,
        run_tag: str = "benchmark",
    ) -> tuple[ExperimentRunRecord, Path]:
        """Validate, approve, execute, verify, and persist a single experiment run."""
        # 1. Registry and config integrity validation
        get_dataset(run.config.dataset_id)
        get_algorithm(run.config.model_id)
        errs = validate_model_config(run.config.model_id, run.config.hyperparameters)
        if errs:
            raise ValidationError("; ".join(errs))
        if run.config.config_sha256 != run.config_sha256:
            raise SecurityError(f"Config SHA-256 mismatch for run {run.run_id}.")

        # 2. Readiness & approval verification (fail-closed)
        self._verify_readiness()
        consumed = self._store.list_consumed_run_ids(approval.approval_id)
        tmpl_hash = template_sha256()
        verify_group_approval_for_run(
            approval,
            group,
            run,
            consumed_run_ids=consumed,
            current_template_sha256=tmpl_hash,
            current_image_id=self._image_id,
        )

        # 3. Record replay-protection consumption & transition lifecycle
        self._store.record_approval_consumption(approval.approval_id, run.run_id)
        if run.status == ExperimentStatus.AWAITING_APPROVAL:
            run = self._transition_and_save(
                run, ExperimentStatus.APPROVED, reason="group approval verified"
            )
        if run.status == ExperimentStatus.APPROVED:
            run = self._transition_and_save(
                run, ExperimentStatus.QUEUED, reason="queued for sequential execution"
            )
        if run.status == ExperimentStatus.QUEUED:
            run = self._transition_and_save(
                run, ExperimentStatus.PREPARING, reason="staging workspace and config"
            )

        # 4. Prepare isolated staging directories outside OneDrive
        run_dir = self._runtime_root / "experiments" / run_tag / group.group_id / run.run_id
        src_dir = run_dir / "workspace"
        out_dir = run_dir / "output"
        src_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)

        (src_dir / DEFAULT_ENTRYPOINT).write_text(TRUSTED_EXPERIMENT_TEMPLATE, encoding="utf-8")
        (src_dir / "config.json").write_text(run.config.model_dump_json(indent=2), encoding="utf-8")

        exec_req = ExecutionRequest(
            execution_id=f"exp-{run.run_id[:16]}",
            workflow_id=group.group_id,
            plan_sha256=group.group_sha256,
            project_id=group.group_id,
            project_sha256=run.config_sha256,
            file_manifest_sha256=tmpl_hash,
            dependency_manifest_sha256=tmpl_hash,
            entrypoint=DEFAULT_ENTRYPOINT,
            arguments=("config.json",),
            image_digest=self._image_id,
            limits=ExecutionResourceLimits(
                cpus=approval.cpus,
                memory_mb=approval.memory_mb,
                pids_limit=approval.pids_limit,
                tmpfs_mb=approval.tmpfs_mb,
                wall_timeout_seconds=approval.wall_timeout_seconds,
                max_log_bytes=approval.max_log_bytes,
                max_output_bytes=approval.max_artifact_bytes,
                network_disabled=True,
            ),
        )

        run = self._transition_and_save(
            run, ExperimentStatus.RUNNING, reason="launching hardened Docker container"
        )
        t_wall0 = time.monotonic()
        exec_res = self._wsl.run_container(exec_req, source_dir=src_dir, output_dir=out_dir)
        wall_s = round(time.monotonic() - t_wall0, 4)

        # Persist bounded logs
        (run_dir / "stdout.log").write_text(exec_res.stdout, encoding="utf-8")
        (run_dir / "stderr.log").write_text(exec_res.stderr, encoding="utf-8")

        if exec_res.status != ExecutionStatus.COMPLETED:
            mapped = {
                ExecutionStatus.TIMED_OUT: ExperimentStatus.TIMED_OUT,
                ExecutionStatus.RESOURCE_EXCEEDED: ExperimentStatus.RESOURCE_EXCEEDED,
                ExecutionStatus.CANCELLED: ExperimentStatus.CANCELLED,
            }.get(exec_res.status, ExperimentStatus.FAILED)
            run = self._transition_and_save(
                run,
                mapped,
                reason=exec_res.error or f"execution status={exec_res.status}",
                wall_seconds=wall_s,
                error=exec_res.error,
            )
            self._write_manifest(
                run_dir, group, run, approval, exec_res.model_dump(mode="json"), None, 0
            )
            return run, run_dir

        # 5. Output safety & independent metric verification
        artifact_bytes = _check_output_dir_safety(
            out_dir, max_total_bytes=approval.max_artifact_bytes
        )
        metrics_data = json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))
        split_data = json.loads((out_dir / "split_manifest.json").read_text(encoding="utf-8"))
        y_true, y_pred, y_prob = load_predictions_csv(out_dir / "predictions.csv")

        verification = verify_reported_metrics(
            run_id=run.run_id,
            reported=metrics_data,
            y_true=y_true,
            y_pred=y_pred,
            y_prob=y_prob,
            tolerance=1e-4,
        )
        (out_dir / "verification.json").write_text(
            verification.model_dump_json(indent=2), encoding="utf-8"
        )

        # Merge split hash into metrics dict for convenient downstream aggregation
        enriched_metrics = dict(metrics_data)
        enriched_metrics["split_sha256"] = split_data.get("split_sha256")
        enriched_metrics["artifact_bytes"] = artifact_bytes

        final_status = (
            ExperimentStatus.COMPLETED
            if verification.verified and split_data.get("overlap_count") == 0
            else ExperimentStatus.VERIFICATION_FAILED
        )
        run = self._transition_and_save(
            run,
            final_status,
            reason=(
                "metrics independently verified"
                if final_status == ExperimentStatus.COMPLETED
                else f"verification discrepancies={verification.discrepancies}"
            ),
            metrics=enriched_metrics,
            recomputed_metrics=verification.model_dump(mode="json"),
            metrics_verified=verification.verified,
            train_seconds=metrics_data.get("train_seconds"),
            inference_seconds=metrics_data.get("inference_seconds"),
            wall_seconds=wall_s,
            is_mock=False,
        )
        self._write_manifest(
            run_dir,
            group,
            run,
            approval,
            exec_res.model_dump(mode="json"),
            split_data,
            artifact_bytes,
        )
        return run, run_dir

    def _write_manifest(
        self,
        run_dir: Path,
        group: ExperimentGroup,
        run: ExperimentRunRecord,
        approval: ExperimentGroupApproval,
        exec_payload: dict[str, Any],
        split_data: dict[str, Any] | None,
        artifact_bytes: int,
    ) -> None:
        manifest = {
            "manifest_version": "1.0.0",
            "group_id": group.group_id,
            "run_id": run.run_id,
            "approval_id": approval.approval_id,
            "approval_sha256": approval.approval_sha256,
            "template_sha256": template_sha256(),
            "image_id": self._image_id,
            "config_sha256": run.config_sha256,
            "dataset_id": run.config.dataset_id,
            "model_id": run.config.model_id,
            "seed": run.config.seed,
            "status": str(run.status),
            "metrics_verified": run.metrics_verified,
            "split_sha256": split_data.get("split_sha256") if split_data else None,
            "overlap_count": split_data.get("overlap_count") if split_data else None,
            "artifact_bytes": artifact_bytes,
            "execution": exec_payload,
            "recorded_at": utc_now().isoformat(),
        }
        (run_dir / "execution_manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
