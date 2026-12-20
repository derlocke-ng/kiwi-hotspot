"""The root daemon's start and stop against a fake machine: it changes only
what it records, undoes exactly that, keeps protection while the access point
may be up, and leaves everyone else's routes, rules and settings alone.

No root, no NetworkManager, no Wi-Fi card: every command the daemon runs is
answered by FakeMachine, which keeps the state those commands change."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import re
import subprocess
from pathlib import Path

import pytest

_path = Path(__file__).resolve().parents[2] / "daemon" / "kiwi-hotspotd"
_loader = importlib.machinery.SourceFileLoader("kiwi_hotspotd_lifecycle", str(_path))
_spec = importlib.util.spec_from_loader("kiwi_hotspotd_lifecycle", _loader)
d = importlib.util.module_from_spec(_spec)
_loader.exec_module(d)

MARK = "synthetic-pw-marker-7"
GOOD = {"ssid": "kiwi-papaya", "password": MARK + "x", "socks_port": "40123", "exit": "tor",
        "socks_user": "kiwi", "socks_password": MARK + "s"}  # fmt: skip
DEV = "wlp4s0"
OTHER_RULE = "200:\tfrom all fwmark 0x1 lookup 51820"  # someone else's, at another preference


class FakeMachine:
    def __init__(self):
        self.radio = "enabled"
        self.device_state = 100
        self.rules = [OTHER_RULE]
        self.routes = {"177": [], "51820": ["default dev wg0 scope link"]}
        self.nft = {"inet other_fw"}
        self.units: set[str] = set()
        self.connections: dict[str, str] = {"11111111-aaaa": "home-wifi"}
        self.active: set[str] = {"11111111-aaaa"}
        self.sysctl = {"net.ipv4.conf.all.rp_filter": "2"}
        self.tun = False
        self.fail_on: str | None = None  # a command (joined) that fails
        self.ap_sticks = False  # `connection down` leaves it up
        self.nm_silent = False  # NetworkManager does not answer `show --active`
        self.ran: list[str] = []

    # what a test compares before and after
    def snapshot(self):
        return {
            "radio": self.radio, "rules": list(self.rules),
            "routes": {k: list(v) for k, v in self.routes.items()}, "nft": set(self.nft),
            "units": set(self.units), "connections": dict(self.connections),
            "active": set(self.active), "sysctl": dict(self.sysctl), "tun": self.tun,
        }  # fmt: skip

    def run(self, cmd, check=False, timeout=30, **_kw):
        line = " ".join(cmd)
        self.ran.append(line)
        if self.fail_on and line.startswith(self.fail_on):
            return self._done(cmd, 1, "", f"{cmd[0]}: failed (fake)", check)
        rc, out = self._answer(cmd)
        return self._done(cmd, rc, out, "" if rc == 0 else "error (fake)", check)

    def _done(self, cmd, rc, out, err, check):
        if check and rc:
            raise subprocess.CalledProcessError(rc, cmd, out, err)
        return subprocess.CompletedProcess(cmd, rc, out, err)

    def _answer(self, cmd):  # noqa: C901 - one branch per command the daemon runs
        c = cmd
        if c[:5] == ["nmcli", "-t", "-f", "DEVICE,TYPE", "device"]:
            return 0, f"{DEV}:wifi\nenp3s0:ethernet\n"
        if c[:4] == ["nmcli", "-t", "-f", "WIFI-PROPERTIES.AP"]:
            return 0, "WIFI-PROPERTIES.AP:yes\n"
        if c[:5] == ["nmcli", "-t", "-f", "WIFI", "radio"]:
            return 0, self.radio + "\n"
        if c[:3] == ["nmcli", "radio", "wifi"]:
            self.radio = "enabled" if c[3] == "on" else "disabled"
            return 0, ""
        if c[:4] == ["nmcli", "-t", "-f", "GENERAL.STATE"]:
            return 0, f"GENERAL.STATE:{self.device_state if self.radio == 'enabled' else 20} (x)\n"
        if c[:5] == ["nmcli", "-t", "-f", "UUID,NAME", "connection"]:
            if "--active" in c:
                if self.nm_silent:
                    return 1, ""
                return 0, "".join(f"{u}:{self.connections[u]}\n" for u in sorted(self.active))
            return 0, "".join(f"{u}:{n}\n" for u, n in self.connections.items())
        if c[:3] == ["nmcli", "connection", "load"]:
            text = Path(c[3]).read_text()
            uid = re.search(r"^uuid=(\S+)", text, re.M)
            self.connections[uid.group(1) if uid else "legacy-uuid"] = d.CON_NAME
            return 0, ""
        if c[:3] == ["nmcli", "connection", "up"]:
            self.active.add(c[4])
            return 0, ""
        if c[:3] == ["nmcli", "connection", "down"]:
            uid = self._uuid(c[3:])
            if uid is None or uid not in self.active:
                return 10, ""
            if not self.ap_sticks:
                self.active.discard(uid)
            return 0, ""
        if c[:3] == ["nmcli", "connection", "delete"]:
            uid = self._uuid(c[3:])
            if uid is None:
                return 10, ""
            self.connections.pop(uid)
            self.active.discard(uid)
            return 0, ""
        if c[:2] == ["nft", "-f"]:
            self.nft.add(f"inet {d.TABLE}")
            return 0, ""
        if c[:3] == ["nft", "delete", "table"]:
            name = f"{c[3]} {c[4]}"
            if name not in self.nft:
                return 1, ""
            self.nft.discard(name)
            return 0, ""
        if c[:3] == ["nft", "list", "table"]:
            return (0 if f"{c[3]} {c[4]}" in self.nft else 1), ""
        if c[0] == "systemd-run":
            self.units.add(d.TUNNEL_UNIT)
            self.tun = True
            return 0, ""
        if c[:2] == ["systemctl", "is-failed"]:
            return 1, ""
        if c[:2] == ["systemctl", "is-active"]:
            return (0 if d.TUNNEL_UNIT in self.units else 3), ""
        if c[:2] == ["systemctl", "stop"]:
            self.units.discard(c[2])
            self.tun = False
            # a device's own settings go with the device
            self.sysctl = {k: v for k, v in self.sysctl.items() if f".{d.TUN}." not in k}
            return 0, ""
        if c[:2] == ["systemctl", "reset-failed"]:
            return 0, ""
        if c[:3] == ["ip", "link", "set"]:
            return (0 if self.tun else 1), ""
        if c[:3] == ["ip", "route", "show"]:
            return 0, "".join(line + "\n" for line in self.routes.get(c[-1], []))
        if c[:3] == ["ip", "route", "add"]:
            table = self.routes.setdefault(c[-1], [])
            if any(line.split()[0] == "default" for line in table):
                return 2, ""
            table.append(f"default dev {c[5]} scope link")
            return 0, ""
        if c[:3] == ["ip", "route", "del"]:
            table = self.routes.setdefault(c[-1], [])
            mine = [line for line in table if line.split()[:3] == ["default", "dev", c[5]]]
            if not mine:
                return 2, ""
            table.remove(mine[0])
            return 0, ""
        if c[:3] == ["ip", "rule", "show"]:
            pref = c[-1]
            return 0, "".join(r + "\n" for r in self.rules if r.startswith(f"{pref}:"))
        if c[:3] == ["ip", "rule", "add"]:
            self.rules.append(f"{c[-1]}:\tfrom all iif {c[4]} lookup {c[6]}")
            return 0, ""
        if c[:3] == ["ip", "rule", "del"]:
            want = f"{c[-1]}:\tfrom all iif {c[4]} lookup {c[6]}"
            if want not in self.rules:
                return 2, ""
            self.rules.remove(want)
            return 0, ""
        if c[:2] == ["sysctl", "-n"]:
            return 0, self.sysctl.get(c[2], "0") + "\n"
        if c[:2] == ["sysctl", "-qw"]:
            key, _, value = c[2].partition("=")
            self.sysctl[key] = value
            return 0, ""
        if c[:2] == ["iw", "dev"]:
            return 0, ""
        raise AssertionError(f"the fake machine does not know: {' '.join(c)}")

    def _uuid(self, args):
        if args and args[0] == "uuid":
            return args[1] if args[1] in self.connections else None
        return next((u for u, n in self.connections.items() if n == args[0]), None)


@pytest.fixture
def m(monkeypatch, tmp_path):
    machine = FakeMachine()
    run_dir = tmp_path / "run"
    nm_dir = tmp_path / "nm"
    nm_dir.mkdir()
    tunnel = tmp_path / "hev-socks5-tunnel"
    tunnel.write_text("#!/bin/sh\n")
    tunnel.chmod(0o755)
    for name, value in {
        "RUN": str(run_dir), "STATE": f"{run_dir}/state.json", "OWNED": f"{run_dir}/owned.json",
        "TUNNEL_CONF": f"{run_dir}/tunnel.yml", "RULESET": f"{run_dir}/ruleset.nft",
        "FIREWALL": f"{run_dir}/firewall.json", "CON_FILE": f"{nm_dir}/kiwi-hotspot.nmconnection",
        "TUNNEL_BIN": str(tunnel),
    }.items():  # fmt: skip
        monkeypatch.setattr(d, name, value)
    monkeypatch.setattr(d, "run", machine.run)
    monkeypatch.setattr(d, "tun_exists", lambda: machine.tun)
    monkeypatch.setattr(d.subprocess, "run", lambda *a, **k: None)  # the sleeps
    machine.logs = []
    monkeypatch.setattr(d, "log", machine.logs.append)
    machine.run_dir, machine.con_file = run_dir, Path(d.CON_FILE)
    return machine


def files(m):
    found = sorted(p.name for p in m.run_dir.glob("*")) if m.run_dir.exists() else []
    return found + (["kiwi-hotspot.nmconnection"] if m.con_file.exists() else [])


def everything_written(m, h):
    """Every place a secret could land: files, logs, status, the record."""
    texts = [p.read_text() for p in m.run_dir.glob("*.json")] if m.run_dir.exists() else []
    return "\n".join(texts + m.logs + [json.dumps(h.status())])


# ─────────────────────────────────────────────────────────────── start, stop
def test_start_then_stop_leaves_the_machine_as_it_was(m):
    before = m.snapshot()
    h = d.Hotspot()
    h.start(GOOD)
    st = h.status()
    assert st["state"] == "on"
    assert m.rules[-1] == f"177:\tfrom all iif {DEV} lookup 177"
    assert m.routes["177"] == ["default dev kh-tun scope link"]
    owned = json.loads((m.run_dir / "owned.json").read_text())
    assert owned["started"] and owned["connection"] in m.active
    h.stop()
    assert m.snapshot() == before
    assert files(m) == []


def test_a_second_stop_does_nothing(m):
    h = d.Hotspot()
    h.start(GOOD)
    h.stop()
    m.ran.clear()
    h.stop()
    assert m.ran == [], "nothing to undo, nothing run"


def test_stop_with_nothing_started_does_nothing(m):
    d.Hotspot().stop()
    assert m.ran == []


def test_no_secret_reaches_files_logs_or_status(m):
    h = d.Hotspot()
    h.start(GOOD)
    assert MARK not in everything_written(m, h)
    assert MARK in (m.run_dir / "tunnel.yml").read_text(), "only where the tunnel needs it"
    h.stop()
    assert MARK not in everything_written(m, h)


# ───────────────────────────────────────────────────── someone else's things
def test_an_occupied_route_slot_refuses_and_changes_nothing(m):
    m.routes["177"] = ["default via 192.168.9.1 dev enp3s0"]
    before = m.snapshot()
    with pytest.raises(d.Refused, match="routing table 177 is in use"):
        d.Hotspot().start(GOOD)
    assert m.snapshot() == before and files(m) == []


def test_an_occupied_rule_preference_refuses_and_changes_nothing(m):
    m.rules.append("177:\tfrom 10.9.0.0/16 lookup main")
    before = m.snapshot()
    with pytest.raises(d.Refused, match="preference 177 is in use"):
        d.Hotspot().start(GOOD)
    assert m.snapshot() == before and files(m) == []


def test_a_foreign_connection_with_our_name_refuses(m):
    m.connections["22222222-bbbb"] = d.CON_NAME
    before = m.snapshot()
    with pytest.raises(d.Refused, match="not this daemon's"):
        d.Hotspot().start(GOOD)
    assert m.snapshot() == before


def test_our_leftovers_from_a_crash_are_cleared_not_refused(m):
    m.routes["177"] = ["default dev kh-tun scope link"]
    m.rules.append(f"177:\tfrom all iif {DEV} lookup 177")
    h = d.Hotspot()
    h.start(GOOD)
    assert m.routes["177"] == ["default dev kh-tun scope link"]
    assert m.rules.count(f"177:\tfrom all iif {DEV} lookup 177") == 1
    h.stop()
    assert m.routes["177"] == [] and m.rules == [OTHER_RULE]


def test_a_rule_that_only_looks_like_ours_stays_and_is_named(m):
    """The same numbers without our tunnel device's route: somebody else's."""
    theirs = f"177:\tfrom all iif {DEV} lookup 177"
    m.rules.append(theirs)
    before = m.snapshot()
    with pytest.raises(d.Refused, match="ip rule del pref 177"):
        d.Hotspot().start(GOOD)
    assert m.snapshot() == before and theirs in m.rules


def test_stop_without_the_service_is_the_same_stop(m, monkeypatch):
    monkeypatch.setattr(d.os, "geteuid", lambda: 0)
    monkeypatch.setattr(d.sys, "argv", ["kiwi-hotspotd", "--stop"])
    before = m.snapshot()
    d.Hotspot().start(GOOD)
    m.ap_sticks = True
    with pytest.raises(SystemExit, match="did not go down"):
        d.main()
    assert f"inet {d.TABLE}" in m.nft, "its firewall stays"
    m.ap_sticks = False
    d.main()
    assert m.snapshot() == before
    d.main()  # nothing up: nothing to do
    assert m.snapshot() == before


# ─────────────────────────────────────────────── a start that fails anywhere
PHASES = [
    "nft -f",
    "systemd-run",
    "ip link set kh-tun up",
    "ip route add",
    "ip rule add",
    "sysctl -qw net.ipv4.conf.kh-tun",
    "nmcli connection load",
    "nmcli connection up",
]


@pytest.mark.parametrize("phase", PHASES)
def test_a_start_that_fails_at_any_step_leaves_nothing_behind(m, phase):
    before = m.snapshot()
    m.fail_on = phase
    h = d.Hotspot()
    with pytest.raises(d.Refused, match="did not start"):
        h.start(GOOD)
    m.fail_on = None
    assert m.snapshot() == before, f"after a failure at {phase}"
    assert files(m) == []
    assert h.status()["state"] == "off" and h.status()["error"]
    assert MARK not in everything_written(m, h)


def test_a_tunnel_that_never_appears_is_undone(m, monkeypatch):
    monkeypatch.setattr(d, "tun_exists", lambda: False)
    before = m.snapshot()
    with pytest.raises(d.Refused, match="tunnel program did not start"):
        d.Hotspot().start(GOOD)
    assert m.snapshot() == before and files(m) == []


def test_wifi_switched_on_for_a_failed_start_is_switched_off_again(m):
    m.radio = "disabled"
    m.fail_on = "nmcli connection up"
    with pytest.raises(d.Refused):
        d.Hotspot().start(GOOD)
    assert m.radio == "disabled"


# ─────────────────────────────────────────── an access point that stays up
def test_an_access_point_that_stays_up_keeps_its_protection(m):
    h = d.Hotspot()
    h.start(GOOD)
    m.ap_sticks = True
    with pytest.raises(d.StillUp):
        h.stop()
    assert f"inet {d.TABLE}" in m.nft, "the firewall stays"
    assert d.TUNNEL_UNIT in m.units and m.routes["177"], "the path stays closed to the tunnel"
    assert (m.run_dir / "owned.json").exists(), "and what to undo is remembered"
    assert not (m.run_dir / "firewall.json").exists(), "other firewalls close what they opened"
    assert h.status()["state"] != "off"
    m.ap_sticks = False
    h.stop()  # tried again, it finishes
    assert f"inet {d.TABLE}" not in m.nft and files(m) == []


def test_networkmanager_not_answering_is_not_taken_for_down(m):
    h = d.Hotspot()
    h.start(GOOD)
    m.nm_silent = True
    with pytest.raises(d.StillUp):
        h.stop()
    assert f"inet {d.TABLE}" in m.nft
    assert h.status()["state"] in ("blocked", "unprotected"), "never off when not known"


def test_a_new_start_refuses_while_the_old_access_point_will_not_go_down(m):
    h = d.Hotspot()
    h.start(GOOD)
    m.ap_sticks = True
    with pytest.raises(d.Refused, match="could not be stopped"):
        h.start(GOOD)
    assert f"inet {d.TABLE}" in m.nft


# ─────────────────────────────────────────────────── a daemon that restarts
def test_a_restarted_daemon_keeps_a_running_hotspot(m):
    d.Hotspot().start(GOOD)
    h = d.Hotspot()  # systemd restarted the daemon
    assert h.status()["state"] == "on"
    h.stop()
    assert files(m) == [] and f"inet {d.TABLE}" not in m.nft


def test_a_restarted_daemon_undoes_an_interrupted_start(m):
    before = m.snapshot()
    m.fail_on = "nmcli connection up"
    h = d.Hotspot()
    # the daemon "dies" in the middle: its own rollback never runs
    h._undo_start = lambda owned: None
    with pytest.raises(d.Refused):
        h.start(GOOD)
    m.fail_on = None
    assert f"inet {d.TABLE}" in m.nft  # half a hotspot
    d.Hotspot()  # the next daemon finds the record of an unfinished start
    assert m.snapshot() == before and files(m) == []


def test_a_hotspot_from_0_1_6_is_stopped_from_its_state_file(m):
    # 0.1.6 kept no record, only state.json; its connection had no UUID of ours
    m.run_dir.mkdir()
    (m.run_dir / "state.json").write_text(json.dumps({"device": DEV, "ssid": "s", "band": "bg",
                                                      "exit": "tor", "socks_port": 1}))  # fmt: skip
    m.connections["legacy-uuid"] = d.CON_NAME
    m.active.add("legacy-uuid")
    m.con_file.write_text("[connection]\n")
    m.nft.add(f"inet {d.TABLE}")
    m.units.add(d.TUNNEL_UNIT)
    m.routes["177"] = ["default dev kh-tun scope link"]
    m.rules.append(f"177:\tfrom all iif {DEV} lookup 177")
    h = d.Hotspot()
    h.stop()
    assert m.rules == [OTHER_RULE] and m.routes["177"] == [] and f"inet {d.TABLE}" not in m.nft
    assert "legacy-uuid" not in m.connections and files(m) == []


# ──────────────────────────────────────────────────────────────── forwarding
def test_the_tunnel_device_forwards_and_the_machine_is_left_alone(m):
    """NetworkManager 1.54+ switches forwarding on for the access point only; a
    machine with ip_forward 0 then dropped every reply from the tunnel."""
    h = d.Hotspot()
    h.start(GOOD)
    assert m.sysctl[f"net.ipv4.conf.{d.TUN}.forwarding"] == "1"
    assert not any("ip_forward" in r or "conf.all.forwarding" in r for r in m.ran)
    h.stop()


# ─────────────────────────────────────────────────────── reverse-path filter
def test_a_loose_or_off_reverse_path_filter_is_left_alone(m):
    for value in ("2", "0"):
        m.sysctl["net.ipv4.conf.all.rp_filter"] = value
        h = d.Hotspot()
        h.start(GOOD)
        assert m.sysctl["net.ipv4.conf.all.rp_filter"] == value
        h.stop()
        assert not any("conf.all.rp_filter=" in r for r in m.ran)


def test_a_strict_reverse_path_filter_is_loosened_and_put_back(m):
    m.sysctl["net.ipv4.conf.all.rp_filter"] = "1"
    h = d.Hotspot()
    h.start(GOOD)
    assert m.sysctl["net.ipv4.conf.all.rp_filter"] == "2"
    assert any("rp_filter was strict" in line for line in m.logs), "said, not done quietly"
    h.stop()
    assert m.sysctl["net.ipv4.conf.all.rp_filter"] == "1"


def test_an_admins_change_meanwhile_is_kept(m):
    m.sysctl["net.ipv4.conf.all.rp_filter"] = "1"
    h = d.Hotspot()
    h.start(GOOD)
    m.sysctl["net.ipv4.conf.all.rp_filter"] = "0"  # an admin, while it ran
    h.stop()
    assert m.sysctl["net.ipv4.conf.all.rp_filter"] == "0"
