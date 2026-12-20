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


ROOT_FILES = (
    "etc/dbus-1/system.d/eu.kiwinetwork.Hotspot.conf",
    "etc/systemd/system/kiwi-hotspotd.service",
    "usr/local/libexec/kiwi-hotspot/hev-socks5-tunnel",
    "run/kiwi-hotspot/owned.json",
)
STILL_UP = "GDBus.Error:eu.kiwinetwork.Hotspot.StillUp: the access point did not go down"
NOBODY = "GDBus.Error:org.freedesktop.DBus.Error.ServiceUnknown: The name is not activatable"


def _uninstall(tmp_path, *, bus="", daemon=True, direct_ok=True):
    """install.sh uninstall in a folder that stands for /. `bus`: what asking the daemon
    fails with; `direct_ok`: whether this release's own copy gets the hotspot down."""
    bin_dir, root, calls = tmp_path / "bin", tmp_path / "root", tmp_path / "calls"
    bin_dir.mkdir()
    for name, error in (("systemctl", ""), ("nft", ""), ("gdbus", bus),
                        ("python3", "" if direct_ok else "the access point did not go down")):  # fmt: skip
        fails = f'echo "{error}" >&2; exit 1' if error else "exit 0"
        (bin_dir / name).write_text(f'#!/bin/sh\necho "{name} $*" >> {calls}\n{fails}\n')
        (bin_dir / name).chmod(0o755)
    for rel in ROOT_FILES:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("x")
    if daemon:
        path = root / "usr/local/sbin/kiwi-hotspotd"
        path.parent.mkdir(parents=True)
        path.write_text("#!/bin/sh\n")
        path.chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "KIWI_SCOPE": "system",
           "KIWI_HOTSPOT_ROOT": str(root)}  # fmt: skip
    proc = subprocess.run(
        ["unshare", "-r", "bash", str(REPO / "install.sh"), "uninstall"],
        env=env, capture_output=True, text=True,
    )  # fmt: skip
    left = [rel for rel in ROOT_FILES if (root / rel).exists()]
    return proc, calls.read_text().splitlines(), left


def _kept_all(proc, calls, left):
    assert proc.returncode == 1 and "did not stop, so nothing was removed" in proc.stderr
    assert "access point did not go down" in proc.stderr
    assert not any("disable" in c or c.startswith("nft") for c in calls), calls
    assert left == list(ROOT_FILES)


def test_a_hotspot_that_does_not_stop_stops_the_uninstall(tmp_path):
    proc, calls, left = _uninstall(tmp_path, bus=STILL_UP)
    _kept_all(proc, calls, left)
    assert not any(c.startswith("python3") for c in calls), "the daemon said so: that is it"


def test_the_daemon_stops_it_and_everything_goes(tmp_path):
    proc, calls, left = _uninstall(tmp_path)
    assert proc.returncode == 0 and left == [], proc.stderr
    assert any("Hotspot.Stop" in c for c in calls)


@pytest.mark.parametrize(("daemon", "bus"), [(False, ""), (True, NOBODY)])
def test_without_a_daemon_to_ask_the_access_point_still_goes_first(tmp_path, daemon, bus):
    """A damaged install: the firewall used to go at once, the access point stayed up."""
    proc, calls, left = _uninstall(tmp_path, bus=bus, daemon=daemon)
    assert proc.returncode == 0 and left == [], proc.stderr
    assert any(c.endswith("daemon/kiwi-hotspotd --stop") for c in calls)
    assert not any(c.startswith("nft") for c in calls), "the teardown does it, last"


def test_without_a_daemon_an_access_point_that_stays_keeps_its_firewall(tmp_path):
    _kept_all(*_uninstall(tmp_path, daemon=False, direct_ok=False))
