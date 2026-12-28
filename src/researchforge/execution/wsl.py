"""Safe Windows-to-WSL2 Docker integration (WP4.1.8, WP4.1.17, WP4.1.18).

Uses fixed `wsl.exe -d <distro> -- docker ...` argument arrays (NEVER `shell=True`).
Never exposes arbitrary WSL or shell commands to LLM agents.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from researchforge.core.errors import PathSecurityError, SecurityError
from researchforge.execution.contracts import (
    ExecutionRequest,
    ExecutionResult,
    ExecutionStatus,
    ExecutionTelemetry,
    ResultClassification,
)

_WIN_ABS_DRIVE_RE = re.compile(r"^([A-Za-z]):[\\/](.*)$")
_WSL_DISTRO_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_CONTAINER_NAME_RE = re.compile(r"^rf-[a-z0-9][a-z0-9_.-]{1,60}$")


def windows_path_to_wsl(win_path: Path | str) -> str:
    """Deterministically translate an absolute Windows path to a WSL `/mnt/<drive>/...` path.

    Preserves spaces safely (passed as a single argv element, never shell-parsed).
    Rejects relative, drive-relative, UNC, and null-byte paths.
    """
    raw = str(win_path).strip()
    if not raw or "\x00" in raw:
        raise PathSecurityError(f"Invalid path for WSL translation: {raw!r}")
    if raw.startswith("\\\\") or raw.startswith("//"):
        raise PathSecurityError(f"UNC paths cannot be mounted into WSL sandbox: {raw!r}")
    match = _WIN_ABS_DRIVE_RE.match(raw)
    if not match:
        if raw.startswith("/mnt/") or raw.startswith("/tmp/"):
            return raw
        raise PathSecurityError(f"Expected absolute Windows drive path for WSL mount: {raw!r}")
    drive = match.group(1).lower()
    rest = match.group(2).replace("\\", "/").lstrip("/")
    if any(part == ".." for part in rest.split("/")):
        raise PathSecurityError(f"Parent traversal not allowed in WSL mount path: {raw!r}")
    return f"/mnt/{drive}/{rest}" if rest else f"/mnt/{drive}"


def truncate_utf8_bytes(data: bytes, max_bytes: int) -> tuple[str, int]:
    """Decode at most `max_bytes` of UTF-8 safely without unbounded buffering."""
    total = len(data)
    if total <= max_bytes:
        return data.decode("utf-8", errors="replace"), total
    return (
        data[:max_bytes].decode("utf-8", errors="replace") + "\n...[TRUNCATED]...",
        total,
    )


@dataclass(frozen=True, slots=True)
class WslDockerConfig:
    distro: str = "Ubuntu"
    wsl_executable: str = "wsl.exe"
    container_prefix: str = "rf-"

    def __post_init__(self) -> None:
        if not _WSL_DISTRO_RE.match(self.distro):
            raise SecurityError(f"Invalid WSL distribution name: {self.distro!r}")


class WslDockerRunner:
    """Trusted controller launching hardened containers inside WSL2 Docker Engine."""

    def __init__(self, config: WslDockerConfig | None = None) -> None:
        self._cfg = config or WslDockerConfig()

    def is_available(self) -> bool:
        return shutil.which(self._cfg.wsl_executable) is not None

    def build_wsl_docker_argv(
        self,
        request: ExecutionRequest,
        *,
        container_name: str,
        source_dir: Path | str,
        output_dir: Path | str,
        input_dir: Path | str | None = None,
    ) -> list[str]:
        """Construct fixed hardened `wsl.exe -d <distro> -- docker run ...` argv list."""
        if not _CONTAINER_NAME_RE.match(container_name):
            raise SecurityError(f"Invalid container name: {container_name!r}")
        if not request.limits.network_disabled:
            raise SecurityError("Network-enabled container execution is prohibited.")
        if "sha256:" not in request.image_digest and request.image_digest.endswith(":latest"):
            raise SecurityError("Unpinned ':latest' container image tag is prohibited.")

        src_wsl = windows_path_to_wsl(source_dir)
        out_wsl = windows_path_to_wsl(output_dir)

        argv = [
            self._cfg.wsl_executable,
            "-d",
            self._cfg.distro,
            "--",
            "docker",
            "run",
            "--rm",
            "--name",
            container_name,
            "--label",
            "researchforge.managed=true",
            "--label",
            f"researchforge.execution_id={request.execution_id}",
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
            "-e",
            "OMP_NUM_THREADS=1",
            "-e",
            "OPENBLAS_NUM_THREADS=1",
            "-e",
            "MKL_NUM_THREADS=1",
            "-e",
            "NUMEXPR_NUM_THREADS=1",
            "-v",
            f"{src_wsl}:/workspace:ro",
            "-v",
            f"{out_wsl}:/output:rw",
            "--workdir=/workspace",
        ]
        if input_dir is not None:
            argv.extend(["-v", f"{windows_path_to_wsl(input_dir)}:/input:ro"])
        argv.extend([request.image_digest, "python", request.entrypoint, *request.arguments])
        return argv

    def force_remove_container(self, container_name: str) -> None:
        """Best-effort cleanup of a ResearchForge-managed container only."""
        if not _CONTAINER_NAME_RE.match(container_name):
            return
        subprocess.run(
            [
                self._cfg.wsl_executable,
                "-d",
                self._cfg.distro,
                "--",
                "docker",
                "rm",
                "-f",
                container_name,
            ],
            capture_output=True,
            timeout=15,
            check=False,
        )

    def run_container(
        self,
        request: ExecutionRequest,
        *,
        source_dir: Path | str,
        output_dir: Path | str,
        input_dir: Path | str | None = None,
    ) -> ExecutionResult:
        """Execute an already-approved hardened container with timeout & cleanup."""
        safe_id = re.sub(r"[^a-z0-9]", "", request.execution_id.lower())[:24] or "job"
        container_name = f"{self._cfg.container_prefix}{safe_id}"
        argv = self.build_wsl_docker_argv(
            request,
            container_name=container_name,
            source_dir=source_dir,
            output_dir=output_dir,
            input_dir=input_dir,
        )
        start = time.monotonic()
        try:
            proc = subprocess.run(
                argv,
                capture_output=True,
                timeout=request.limits.wall_timeout_seconds,
                check=False,
            )
            dur = time.monotonic() - start
            stdout_s, stdout_n = truncate_utf8_bytes(proc.stdout, request.limits.max_log_bytes)
            stderr_s, stderr_n = truncate_utf8_bytes(proc.stderr, request.limits.max_log_bytes)
            status = (
                ExecutionStatus.COMPLETED
                if proc.returncode == 0
                else ExecutionStatus.RESOURCE_EXCEEDED
                if proc.returncode == 137
                else ExecutionStatus.FAILED
            )
            cls = (
                ResultClassification.OBSERVED_RESULT
                if status == ExecutionStatus.COMPLETED
                else ResultClassification.FAILED_EXECUTION
            )
            return ExecutionResult(
                execution_id=request.execution_id,
                backend_name="docker_wsl2",
                status=status,
                classification=cls,
                is_mock=False,
                stdout=stdout_s,
                stderr=stderr_s,
                telemetry=ExecutionTelemetry(
                    duration_seconds=round(dur, 4),
                    exit_code=proc.returncode,
                    container_id=container_name,
                    image_digest=request.image_digest,
                    stdout_bytes=stdout_n,
                    stderr_bytes=stderr_n,
                    is_measured=True,
                ),
                error=None
                if status == ExecutionStatus.COMPLETED
                else f"exit_code={proc.returncode}",
            )
        except subprocess.TimeoutExpired as exc:
            dur = time.monotonic() - start
            self.force_remove_container(container_name)
            out_b = exc.stdout if isinstance(exc.stdout, bytes) else b""
            err_b = exc.stderr if isinstance(exc.stderr, bytes) else b""
            stdout_s, stdout_n = truncate_utf8_bytes(out_b, request.limits.max_log_bytes)
            stderr_s, stderr_n = truncate_utf8_bytes(err_b, request.limits.max_log_bytes)
            return ExecutionResult(
                execution_id=request.execution_id,
                backend_name="docker_wsl2",
                status=ExecutionStatus.TIMED_OUT,
                classification=ResultClassification.FAILED_EXECUTION,
                is_mock=False,
                stdout=stdout_s,
                stderr=stderr_s,
                telemetry=ExecutionTelemetry(
                    duration_seconds=round(dur, 4),
                    exit_code=None,
                    container_id=container_name,
                    image_digest=request.image_digest,
                    stdout_bytes=stdout_n,
                    stderr_bytes=stderr_n,
                    is_measured=True,
                ),
                error=f"Exceeded wall_timeout_seconds={request.limits.wall_timeout_seconds}",
            )
