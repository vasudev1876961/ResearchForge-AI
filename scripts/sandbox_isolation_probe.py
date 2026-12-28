"""Trusted sandbox validation fixture (Gate 6 + Gate 8 NumPy check)."""

from __future__ import annotations

import json
import os
import pathlib
import socket
import subprocess

import numpy as np


def main() -> None:
    res: dict[str, object] = {}
    res["uid"] = os.getuid()
    res["gid"] = os.getgid()
    res["docker_sock_exists"] = os.path.exists("/var/run/docker.sock")

    try:
        pathlib.Path("/rootfs_probe").write_text("x", encoding="utf-8")
        res["rootfs_readonly"] = False
    except OSError:
        res["rootfs_readonly"] = True

    try:
        socket.create_connection(("1.1.1.1", 53), timeout=2)
        res["network_blocked"] = False
    except OSError:
        res["network_blocked"] = True

    with open("/proc/self/status", encoding="utf-8") as fh:
        st = {line.split(":", 1)[0]: line.split(":", 1)[1].strip() for line in fh if ":" in line}
    res["cap_eff"] = st.get("CapEff")
    res["no_new_privs"] = st.get("NoNewPrivs")
    res["seccomp"] = st.get("Seccomp")

    probe = pathlib.Path("/tmp/probe.sh")
    probe.write_text("#!/bin/sh\necho hi\n", encoding="utf-8")
    probe.chmod(0o755)
    try:
        subprocess.run([str(probe)], check=True)
        res["tmpfs_noexec"] = False
    except OSError:
        res["tmpfs_noexec"] = True
    res["tmpfs_writable"] = probe.exists()

    # Deterministic NumPy matrix computation (WP4.1.20)
    a = np.array([[1.0, 2.0], [3.0, 4.0]])
    b = np.array([[5.0, 6.0], [7.0, 8.0]])
    prod = a @ b
    res["numpy_matmul"] = prod.tolist()
    res["numpy_det_a"] = float(round(np.linalg.det(a), 8))
    res["numpy_version"] = np.__version__

    out_file = pathlib.Path("/output/isolation_and_numpy.json")
    out_file.write_text(json.dumps(res, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(res, sort_keys=True))


if __name__ == "__main__":
    main()
