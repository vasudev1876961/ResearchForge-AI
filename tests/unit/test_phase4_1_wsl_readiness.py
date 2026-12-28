"""Unit tests for Windows-to-WSL path translation, argv builder, and readiness gate."""

from __future__ import annotations

from pathlib import Path

import pytest

from researchforge.core.errors import PathSecurityError, SecurityError
from researchforge.execution.contracts import ExecutionRequest
from researchforge.execution.readiness import (
    ExecutionReadinessRecord,
    load_readiness,
    save_readiness,
)
from researchforge.execution.wsl import (
    WslDockerConfig,
    WslDockerRunner,
    truncate_utf8_bytes,
    windows_path_to_wsl,
)

pytestmark = pytest.mark.unit


def test_windows_path_translation_and_guards() -> None:
    assert (
        windows_path_to_wsl(r"C:\Users\vasud\My Data\run 1") == "/mnt/c/Users/vasud/My Data/run 1"
    )
    assert windows_path_to_wsl("D:/work/out") == "/mnt/d/work/out"
    assert windows_path_to_wsl("/tmp/rf_out") == "/tmp/rf_out"

    for bad in ("relative/path", "C:drive_rel", r"\\server\share\x", "C:/a/../b", "C:/a\x00b"):
        with pytest.raises(PathSecurityError):
            windows_path_to_wsl(bad)


def test_wsl_docker_argv_hardening_and_truncation() -> None:
    req = ExecutionRequest(
        workflow_id="wf-1",
        plan_sha256="a" * 64,
        project_id="p1",
        project_sha256="b" * 64,
        file_manifest_sha256="c" * 64,
        dependency_manifest_sha256="d" * 64,
        image_digest="researchforge-sandbox:phase4.1",
        entrypoint="run.py",
    )
    runner = WslDockerRunner(WslDockerConfig(distro="Ubuntu"))
    argv = runner.build_wsl_docker_argv(
        req,
        container_name="rf-test123",
        source_dir=r"C:\Temp\my code",
        output_dir=r"C:\Temp\my out",
    )
    assert argv[:4] == ["wsl.exe", "-d", "Ubuntu", "--"]
    assert "--read-only" in argv
    assert "--cap-drop=ALL" in argv
    assert "--network=none" in argv
    assert "--user=65534:65534" in argv
    assert "/mnt/c/Temp/my code:/workspace:ro" in argv
    assert "/mnt/c/Temp/my out:/output:rw" in argv
    assert "OMP_NUM_THREADS=1" in argv

    with pytest.raises(SecurityError):
        WslDockerConfig(distro="Ubuntu; rm -rf /")
    with pytest.raises(SecurityError):
        runner.build_wsl_docker_argv(
            req,
            container_name="bad;name",
            source_dir=r"C:\a",
            output_dir=r"C:\b",
        )

    txt, n = truncate_utf8_bytes(b"abcdefghij", 4)
    assert n == 10
    assert "TRUNCATED" in txt


def test_execution_readiness_gate(tmp_path: Path) -> None:
    all_ok = {
        "non_root": True,
        "readonly_rootfs": True,
        "network_disabled": True,
        "caps_dropped": True,
        "no_new_privileges": True,
        "no_docker_socket": True,
        "resource_limits": True,
        "timeout_cleanup": True,
    }
    rec = ExecutionReadinessRecord(
        image_id="sha256:abc", docker_version="29.10.2", controls_verified=all_ok
    )
    assert rec.is_ready_for(image_id="sha256:abc") is True
    assert rec.is_ready_for(image_id="sha256:different") is False
    rec_fail = rec.model_copy(update={"controls_verified": {**all_ok, "network_disabled": False}})
    assert rec_fail.is_ready_for(image_id="sha256:abc") is False

    path = tmp_path / "readiness.json"
    assert load_readiness(path) is None
    save_readiness(path, rec)
    assert load_readiness(path) == rec
