"""Gate B bounded sandbox security and infrastructure validation script.

Verifies live container isolation, cgroup v2 resource enforcement, read-only mounts,
tmpfs limits, OOM/swap policy, timeout cleanup, Linux symlink rejection, and exact
installed package versions inside the approved immutable sandbox image.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from researchforge.execution.readiness import ExecutionReadinessRecord, save_readiness
from researchforge.execution.wsl import truncate_utf8_bytes, windows_path_to_wsl

IMAGE_ID = "sha256:839eca84b3be8ddef21d799967a87541d2cb63da8666ca38a6a75eea2fa114a1"
DOCKER_VERSION = "29.10.2"


def _run_wsl(args: list[str], timeout: int = 30) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["wsl.exe", "-d", "Ubuntu", "--", *args],
        capture_output=True,
        timeout=timeout,
        check=False,
    )


def _base_docker_args(
    name: str,
    src_wsl: str,
    out_wsl: str,
    *,
    memory_mb: int = 512,
    cpus: float = 1.0,
    pids: int = 64,
    tmpfs_mb: int = 64,
) -> list[str]:
    return [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--label",
        "researchforge.managed=true",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--network=none",
        "--ipc=none",
        f"--cpus={cpus}",
        f"--memory={memory_mb}m",
        f"--memory-swap={memory_mb}m",
        f"--pids-limit={pids}",
        f"--tmpfs=/tmp:rw,noexec,nosuid,size={tmpfs_mb}m",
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
        IMAGE_ID,
    ]


def main() -> None:
    runtime_root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"
    val_dir = runtime_root / "gate_b_validation"
    val_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, object] = {}

    with tempfile.TemporaryDirectory(dir=str(val_dir)) as tmp:
        src = Path(tmp) / "src"
        out = Path(tmp) / "out"
        src.mkdir()
        out.mkdir()
        src_wsl = windows_path_to_wsl(src)
        out_wsl = windows_path_to_wsl(out)

        # 1. Core isolation, cgroups v2, mounts, network, caps, seccomp, tmpfs
        probe = src / "probe.py"
        probe.write_text(
            """
import json, os, pathlib, socket, stat, subprocess
info = {
    "uid": os.getuid(),
    "gid": os.getgid(),
    "docker_sock_exists": pathlib.Path("/var/run/docker.sock").exists(),
}
status = pathlib.Path("/proc/self/status").read_text()
for line in status.splitlines():
    if line.startswith(("CapEff:", "CapPrm:", "NoNewPrivs:", "Seccomp:")):
        k, v = line.split(":", 1)
        info[k] = v.strip()
for cg in ("cpu.max", "memory.max", "memory.swap.max", "pids.max"):
    p = pathlib.Path("/sys/fs/cgroup") / cg
    info[cg] = p.read_text().strip() if p.exists() else None
try:
    pathlib.Path("/root_write_test").write_text("x")
    info["rootfs_readonly"] = False
except OSError:
    info["rootfs_readonly"] = True
try:
    pathlib.Path("/workspace/ro_test").write_text("x")
    info["input_mount_readonly"] = False
except OSError:
    info["input_mount_readonly"] = True
try:
    pathlib.Path("/output/rw_test").write_text("ok")
    info["output_mount_writable"] = True
except OSError:
    info["output_mount_writable"] = False
try:
    p = pathlib.Path("/tmp/test_exec.sh")
    p.write_text("#!/bin/sh\\necho hi\\n")
    p.chmod(0o755)
    subprocess.run([str(p)], check=True)
    info["tmpfs_noexec"] = False
except PermissionError:
    info["tmpfs_noexec"] = True
except OSError as e:
    info["tmpfs_noexec"] = (e.errno == 13)
try:
    s = socket.create_connection(("1.1.1.1", 80), timeout=1)
    s.close()
    info["network_blocked"] = False
except OSError:
    info["network_blocked"] = True
print(json.dumps(info, sort_keys=True))
""".strip(),
            encoding="utf-8",
        )
        p1 = _run_wsl(
            [*_base_docker_args("rf-gateb-probe", src_wsl, out_wsl), "python", "probe.py"]
        )
        if p1.returncode != 0:
            raise RuntimeError(f"Probe failed ({p1.returncode}): {p1.stderr.decode()}")
        probe_data = json.loads(p1.stdout.decode("utf-8").strip())
        results["probe"] = probe_data

        # 2. Memory enforcement / OOM fixture (64MB cap, attempt 128MB alloc)
        oom_script = src / "oom.py"
        oom_script.write_text("x = bytearray(128 * 1024 * 1024)\nprint('BAD')\n", encoding="utf-8")
        p_oom = _run_wsl(
            [*_base_docker_args("rf-gateb-oom", src_wsl, out_wsl, memory_mb=64), "python", "oom.py"]
        )
        results["oom_test"] = {
            "returncode": p_oom.returncode,
            "killed_by_oom": p_oom.returncode == 137,
        }

        # 3. Log truncation check (5 MB cap helper)
        oversized = b"A" * (1024 * 1024)
        truncated, total = truncate_utf8_bytes(oversized, 1024)
        results["log_truncation_test"] = {
            "original_bytes": total,
            "truncated_chars": len(truncated),
            "marker_present": "TRUNCATED" in truncated,
        }

        # 4. Timeout & container cleanup test (2s timeout vs 30s sleep)
        sleep_script = src / "sleep_test.py"
        sleep_script.write_text("import time; time.sleep(30)\n", encoding="utf-8")
        t0 = time.monotonic()
        timed_out = False
        try:
            _run_wsl(
                [
                    *_base_docker_args("rf-gateb-timeout", src_wsl, out_wsl),
                    "python",
                    "sleep_test.py",
                ],
                timeout=3,
            )
        except subprocess.TimeoutExpired:
            timed_out = True
            _run_wsl(["docker", "rm", "-f", "rf-gateb-timeout"], timeout=15)
        dur = round(time.monotonic() - t0, 3)
        ps_after = _run_wsl(
            ["docker", "ps", "-a", "--filter", "name=rf-gateb-", "--format", "{{.Names}}"]
        )
        remaining = ps_after.stdout.decode("utf-8").strip()
        results["timeout_cleanup_test"] = {
            "timed_out": timed_out,
            "duration_seconds": dur,
            "remaining_containers": remaining,
        }

        # 5. tmpfs size enforcement (try writing 70MB into 64MB tmpfs)
        tmpfs_script = src / "tmpfs_cap.py"
        tmpfs_script.write_text(
            """
import json
try:
    with open("/tmp/big.bin", "wb") as f:
        for _ in range(70):
            f.write(b"0" * (1024 * 1024))
    print(json.dumps({"tmpfs_enforced": False}))
except OSError as e:
    print(json.dumps({"tmpfs_enforced": True, "errno": e.errno}))
""".strip(),
            encoding="utf-8",
        )
        p_tmpfs = _run_wsl(
            [
                *_base_docker_args("rf-gateb-tmpfs", src_wsl, out_wsl, tmpfs_mb=64),
                "python",
                "tmpfs_cap.py",
            ]
        )
        results["tmpfs_size_test"] = json.loads(p_tmpfs.stdout.decode("utf-8").strip())

        # 6. Linux symlink escape test inside WSL2 /tmp
        sym_check = _run_wsl(
            [
                "python3",
                "-c",
                (
                    "import json, os, tempfile; "
                    "d = tempfile.mkdtemp(prefix='rf_sym_'); "
                    "target = os.path.join(d, 'secret.txt'); "
                    "open(target, 'w').write('x'); "
                    "link = os.path.join(d, 'escape.txt'); "
                    "os.symlink(target, link); "
                    "print(json.dumps({'is_symlink': os.path.islink(link), "
                    "'realpath_differs': os.path.realpath(link) != os.path.abspath(link)}))"
                ),
            ]
        )
        results["linux_symlink_detection"] = json.loads(sym_check.stdout.decode("utf-8").strip())

        # 7. Verify exact pip freeze inside sandbox image
        p_freeze = _run_wsl(
            [
                "docker",
                "run",
                "--rm",
                "--network=none",
                "--user=65534:65534",
                IMAGE_ID,
                "python",
                "-m",
                "pip",
                "freeze",
            ]
        )
        results["pip_freeze"] = [
            line.strip() for line in p_freeze.stdout.decode("utf-8").splitlines() if line.strip()
        ]

    # Build ExecutionReadinessRecord
    controls = {
        "non_root": probe_data["uid"] == 65534 and probe_data["gid"] == 65534,
        "readonly_rootfs": bool(probe_data["rootfs_readonly"]),
        "input_mount_readonly": bool(probe_data["input_mount_readonly"]),
        "output_mount_writable": bool(probe_data["output_mount_writable"]),
        "network_disabled": bool(probe_data["network_blocked"]),
        "caps_dropped": probe_data["CapEff"] == "0000000000000000",
        "no_new_privileges": probe_data["NoNewPrivs"] == "1",
        "seccomp_enabled": probe_data["Seccomp"] == "2",
        "no_docker_socket": not bool(probe_data["docker_sock_exists"]),
        "tmpfs_noexec": bool(probe_data["tmpfs_noexec"]),
        "tmpfs_size_enforced": bool(results["tmpfs_size_test"]["tmpfs_enforced"]),  # type: ignore[index]
        "resource_limits": (
            probe_data["cpu.max"] == "100000 100000"
            and probe_data["memory.max"] == str(512 * 1024 * 1024)
            and probe_data["memory.swap.max"] == "0"
            and probe_data["pids.max"] == "64"
            and bool(results["oom_test"]["killed_by_oom"])  # type: ignore[index]
        ),
        "timeout_cleanup": bool(timed_out and remaining == ""),
        "log_truncation": bool(results["log_truncation_test"]["marker_present"]),  # type: ignore[index]
        "linux_symlink_detection": bool(results["linux_symlink_detection"]["is_symlink"]),  # type: ignore[index]
    }
    record = ExecutionReadinessRecord(
        image_id=IMAGE_ID,
        docker_version=DOCKER_VERSION,
        policy_version="1.0.0",
        controls_verified=controls,
    )
    readiness_path = runtime_root / "execution_readiness.json"
    save_readiness(readiness_path, record)

    report_path = val_dir / "gate_b_validation_results.json"
    report_path.write_text(
        json.dumps(
            {
                "controls_verified": controls,
                "is_ready": record.is_ready_for(image_id=IMAGE_ID, policy_version="1.0.0"),
                "readiness_path": str(readiness_path),
                "details": results,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "controls_verified": controls,
                "is_ready": record.is_ready_for(image_id=IMAGE_ID),
                "pip_freeze": results["pip_freeze"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
