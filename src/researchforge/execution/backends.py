"""Execution backend abstraction, non-executing mock, and hardened Docker builder."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Protocol

from researchforge.core.errors import SecurityError
from researchforge.execution.contracts import (
    BackendCapabilities,
    BackendHealth,
    ExecutionRequest,
    ExecutionResult,
    ExecutionStatus,
    ExecutionTelemetry,
    ResultClassification,
)


class ExecutionBackend(Protocol):
    @property
    def name(self) -> str: ...

    def capabilities(self) -> BackendCapabilities: ...

    def health(self) -> BackendHealth: ...

    def execute(self, request: ExecutionRequest) -> ExecutionResult: ...


class MockExecutionBackend:
    """Non-executing deterministic simulator (NEVER runs generated code)."""

    def __init__(
        self,
        *,
        simulated_status: ExecutionStatus = ExecutionStatus.COMPLETED,
        simulated_stdout: str = '{"status": "simulated_mock"}',
        simulated_error: str | None = None,
    ) -> None:
        self._status = simulated_status
        self._stdout = simulated_stdout
        self._error = simulated_error

    @property
    def name(self) -> str:
        return "mock"

    def capabilities(self) -> BackendCapabilities:
        return BackendCapabilities(
            backend_name=self.name,
            is_mock=True,
            supports_network_isolation=False,
            supports_readonly_rootfs=False,
            supports_non_root=False,
            supports_resource_limits=False,
            supports_gpu=False,
        )

    def health(self) -> BackendHealth:
        return BackendHealth(
            backend_name=self.name,
            available=True,
            execution_enabled=False,
            is_mock=True,
            detail="Non-executing mock backend (simulated results ONLY).",
        )

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        cls = (
            ResultClassification.MOCK_EXECUTION
            if self._status == ExecutionStatus.COMPLETED
            else ResultClassification.FAILED_EXECUTION
        )
        return ExecutionResult(
            execution_id=request.execution_id,
            backend_name=self.name,
            status=self._status,
            classification=cls,
            is_mock=True,
            stdout=self._stdout,
            telemetry=ExecutionTelemetry(
                exit_code=0 if self._status == ExecutionStatus.COMPLETED else 1,
                duration_seconds=0.0,
                stdout_bytes=len(self._stdout.encode("utf-8")),
                is_measured=False,
            ),
            error=self._error,
        )


class DockerExecutionBackend:
    """Hardened Docker command builder (fails closed when Docker is unavailable).

    Never uses `shell=True`, never uses `--privileged`, never mounts Docker socket,
    always drops capabilities, runs non-root, enforces read-only rootfs & `--network=none`.
    """

    def __init__(self, *, docker_executable: str = "docker") -> None:
        self._docker_exe = docker_executable

    @property
    def name(self) -> str:
        return "docker"

    def capabilities(self) -> BackendCapabilities:
        return BackendCapabilities(
            backend_name=self.name,
            is_mock=False,
            supports_network_isolation=True,
            supports_readonly_rootfs=True,
            supports_non_root=True,
            supports_resource_limits=True,
            supports_gpu=False,
        )

    def health(self) -> BackendHealth:
        found = shutil.which(self._docker_exe)
        if not found:
            return BackendHealth(
                backend_name=self.name,
                available=False,
                execution_enabled=False,
                is_mock=False,
                detail=(
                    "Docker CLI not installed. Real execution DISABLED - INFRASTRUCTURE PENDING."
                ),
                unsupported_controls=("container_runtime", "cgroup_limits", "network_namespace"),
            )
        return BackendHealth(
            backend_name=self.name,
            available=True,
            execution_enabled=False,
            is_mock=False,
            detail="Docker CLI found; requires smoke-test validation before enabling execution.",
        )

    def build_run_command(
        self,
        request: ExecutionRequest,
        *,
        source_dir: Path,
        output_dir: Path,
        input_dir: Path | None = None,
    ) -> list[str]:
        """Build a hardened fixed argv list (never shell-interpolated)."""
        if not request.limits.network_disabled:
            raise SecurityError("Network-enabled container execution is prohibited in Phase 4.")
        if "sha256:" not in request.image_digest and request.image_digest == "latest":
            raise SecurityError("Unpinned ':latest' container image tag is prohibited.")

        resolved_src = source_dir.resolve(strict=False)
        resolved_out = output_dir.resolve(strict=False)
        if resolved_src == Path(resolved_src.anchor) or resolved_out == Path(resolved_out.anchor):
            raise SecurityError("Mounting filesystem root is strictly prohibited.")

        cmd = [
            self._docker_exe,
            "run",
            "--rm",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",
            "--network=none",
            "--ipc=none",
            f"--cpus={request.limits.cpus}",
            f"--memory={request.limits.memory_mb}m",
            f"--memory-swap={request.limits.memory_mb}m",
            f"--pids-limit={request.limits.pids_limit}",
            f"--tmpfs=/tmp:rw,noexec,nosuid,size={request.limits.tmpfs_mb}m",
            "-v",
            f"{resolved_src}:/workspace:ro",
            "-v",
            f"{resolved_out}:/output:rw",
            "--workdir=/workspace",
        ]
        if input_dir is not None:
            resolved_in = input_dir.resolve(strict=False)
            cmd.extend(["-v", f"{resolved_in}:/input:ro"])

        cmd.extend([request.image_digest, "python", request.entrypoint, *request.arguments])
        return cmd

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        _ = request
        raise SecurityError(
            "Real Docker execution is DISABLED — INFRASTRUCTURE PENDING "
            "(explicit approval, Docker setup, image build, and smoke test required)."
        )
