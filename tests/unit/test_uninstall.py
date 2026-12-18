"""The root part's uninstall stops when the hotspot does not: it removes
nothing, so the firewall of an access point that stayed up stays too.

Runs install.sh as root of a user namespace (unshare -r), with stand-ins for
gdbus, systemctl and nft on PATH; nothing on this machine is touched."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(
    shutil.which("unshare") is None
    or subprocess.run(["unshare", "-r", "true"], capture_output=True).returncode != 0,
    reason="needs unprivileged user namespaces (unshare -r)",
)


def _uninstall(tmp_path, *, stop_ok):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "calls"
    for name in ("systemctl", "nft", "gdbus"):
        rc = 0 if (name != "gdbus" or stop_ok) else 1
        msg = (
            ""
            if rc == 0
            else 'echo "Error: eu.kiwinetwork.Hotspot.StillUp: the access point did not go down" >&2'
        )
        (bin_dir / name).write_text(f'#!/bin/sh\necho "{name} $*" >> {calls}\n{msg}\nexit {rc}\n')
        (bin_dir / name).chmod(0o755)
    daemon = tmp_path / "kiwi-hotspotd"
    daemon.write_text("#!/bin/sh\n")
    daemon.chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "KIWI_SCOPE": "system",
           "KIWI_HOTSPOT_DAEMON": str(daemon)}  # fmt: skip
    proc = subprocess.run(
        ["unshare", "-r", "bash", str(REPO / "install.sh"), "uninstall"],
        env=env, capture_output=True, text=True,
    )  # fmt: skip
    return proc, calls.read_text().splitlines() if calls.exists() else []


def test_a_hotspot_that_does_not_stop_stops_the_uninstall(tmp_path):
    proc, calls = _uninstall(tmp_path, stop_ok=False)
    assert proc.returncode == 1
    assert "did not stop, so nothing was removed" in proc.stderr
    assert "access point did not go down" in proc.stderr
    assert not any("disable" in c or c.startswith("nft") for c in calls), calls
    assert (tmp_path / "kiwi-hotspotd").exists()
