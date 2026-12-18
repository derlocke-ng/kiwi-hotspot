"""The root daemon's own decisions: what it accepts, and the three files it
writes. Nothing here needs root, NetworkManager or a Wi-Fi card."""

from __future__ import annotations

import importlib.machinery
import importlib.util
from pathlib import Path

import pytest

_path = Path(__file__).resolve().parents[2] / "daemon" / "kiwi-hotspotd"
_loader = importlib.machinery.SourceFileLoader("kiwi_hotspotd", str(_path))
_spec = importlib.util.spec_from_loader("kiwi_hotspotd", _loader)
d = importlib.util.module_from_spec(_spec)
_loader.exec_module(d)

GOOD = {
    "ssid": "kiwi-papaya",
    "password": "mango-plum-fig-42",
    "socks_port": "40123",
    "exit": "tor",
}


def test_a_good_config_is_taken_with_defaults():
    cfg = d.clean_config(GOOD, ["wlp4s0"])
    assert cfg["device"] == "wlp4s0" and cfg["band"] == "bg" and cfg["socks_port"] == 40123


@pytest.mark.parametrize(
    "change,word",
    [
        ({"ssid": ""}, "network name"),
        ({"ssid": "x" * 33}, "network name"),
        ({"ssid": "bad\nname"}, "network name"),
        ({"password": "short"}, "password"),
        ({"password": "pässword-long"}, "password"),
        ({"band": "ax"}, "band"),
        ({"device": "eth0"}, "access point"),
        ({"device": "wlan0; reboot"}, "access point"),
        ({"socks_port": "0"}, "socks_port"),
        ({"socks_port": "70000"}, "socks_port"),
        ({"socks_port": "1080; x"}, "socks_port"),
        ({"socks_user": "u"}, "needs a password"),
        ({"socks_user": "u", "socks_password": "a'b"}, "needs a password"),
        ({"socks_host": "10.0.0.1"}, "unknown setting"),
        ({"exit": "x" * 65}, "exit"),
    ],
)
def test_bad_values_are_refused(change, word):
    with pytest.raises(d.Refused, match=word):
        d.clean_config({**GOOD, **change}, ["wlp4s0"])


def test_no_wifi_device_is_refused():
    with pytest.raises(d.Refused, match="access point"):
        d.clean_config(GOOD, [])


def test_the_daemon_never_takes_a_host_for_the_socks_side():
    cfg = d.clean_config(GOOD, ["wlp4s0"])
    conf = d.tunnel_config(cfg)
    assert "address: 127.0.0.1" in conf and "port: 40123" in conf
    assert "mapdns:" in conf and f"address: {d.MAPDNS_ADDR}" in conf
    assert "username" not in conf


def test_tunnel_config_carries_a_user_when_given():
    cfg = d.clean_config({**GOOD, "socks_user": "kiwi", "socks_password": "s3cret-pw"}, ["wlp4s0"])
    conf = d.tunnel_config(cfg)
    assert "username: 'kiwi'" in conf and "password: 's3cret-pw'" in conf


def test_the_ruleset_lets_clients_reach_the_tunnel_and_nothing_else():
    rules = d.ruleset("wlp4s0")
    assert f'iifname "wlp4s0" oifname "{d.TUN}" accept' in rules
    assert 'iifname "wlp4s0" drop' in rules
    # DNS goes to the tunnel's own answerer, whatever server the client asked
    assert f"dport 53 dnat ip to {d.MAPDNS_ADDR}:53" in rules
    # the machine itself is closed to clients, except for handing out addresses
    assert 'iifname "wlp4s0" udp dport 67 accept' in rules
    # ... and for answers to what the machine itself started
    assert 'iifname "wlp4s0" ct state established,related accept' in rules
    # before the chains of NetworkManager's sharing and of firewalld
    assert rules.count("priority filter - 10") == 2 and "priority dstnat - 10" in rules
    # the accept for the tunnel comes before the drop
    assert rules.index(f'oifname "{d.TUN}" accept') < rules.index('iifname "wlp4s0" drop')
    # no chain is named after an nftables keyword (fwd is one)
    assert "chain fwd" not in rules


def test_the_keyfile_has_the_password_and_never_autoconnects():
    cfg = d.clean_config({**GOOD, "ssid": "a;b", "band": "a"}, ["wlp4s0"])
    text = d.keyfile(cfg)
    assert "mode=ap" in text and "band=a" in text and "autoconnect=false" in text
    assert "ssid=a\\;b" in text and "psk=mango-plum-fig-42" in text
    assert "method=shared" in text and f"address1={d.AP_ADDR}/24" in text
    assert "[ipv6]\nmethod=disabled" in text


def test_status_without_a_hotspot_is_off():
    h = d.Hotspot.__new__(d.Hotspot)
    h.cfg, h.error = None, "boom"
    assert h.status() == {"state": "off", "error": "boom"}


class _Ran:
    def __init__(self, stdout=""):
        self.stdout, self.returncode = stdout, 0


def _fake_nmcli(monkeypatch, radio, states):
    """nmcli as the daemon asks it: the radio, then the device's state per call."""
    calls = []

    def run(cmd, **_kw):
        calls.append(" ".join(cmd))
        if cmd[:5] == ["nmcli", "-t", "-f", "WIFI", "radio"]:
            return _Ran(radio[0] + "\n")
        if cmd[:4] == ["nmcli", "radio", "wifi", "on"]:
            radio[0] = "enabled"
        if cmd[:4] == ["nmcli", "radio", "wifi", "off"]:
            radio[0] = "disabled"
        if "GENERAL.STATE" in cmd:
            code = states.pop(0) if len(states) > 1 else states[0]
            return _Ran(f"GENERAL.STATE:{code} (x)\n")
        return _Ran()

    monkeypatch.setattr(d, "run", run)
    monkeypatch.setattr(d.subprocess, "run", lambda *a, **k: None)
    return calls


def test_wifi_that_is_off_is_switched_on_and_remembered(monkeypatch):
    radio = ["disabled"]
    calls = _fake_nmcli(monkeypatch, radio, [20, 20, 30])
    assert d.wifi_on("wlp4s0") is True
    assert "nmcli radio wifi on" in calls and radio[0] == "enabled"


def test_wifi_that_is_on_is_left_alone(monkeypatch):
    radio = ["enabled"]
    calls = _fake_nmcli(monkeypatch, radio, [100])
    assert d.wifi_on("wlp4s0") is False
    assert not any("radio wifi o" in c for c in calls)


def test_wifi_that_does_not_come_on_is_refused_and_switched_off_again(monkeypatch):
    radio = ["disabled"]
    _fake_nmcli(monkeypatch, radio, [20])
    with pytest.raises(d.Refused, match="switched off"):
        d.wifi_on("wlp4s0", tries=3)
    assert radio[0] == "disabled"


# ------------------------------------------------- P3: isolating guests
def test_guests_are_isolated_only_when_asked():
    plain = d.clean_config(GOOD, ["wlp4s0"])
    assert plain["isolate"] is False and "ap-isolation" not in d.keyfile(plain)
    iso = d.clean_config({**GOOD, "isolate": "1"}, ["wlp4s0"])
    text = d.keyfile(iso)
    assert "ap-isolation=1" in text
    wifi = text.split("[wifi]")[1].split("[")[0]
    assert "ap-isolation=1" in wifi, "in the [wifi] section, where NetworkManager reads it"


@pytest.mark.parametrize("value", ["yes", "2", "true"])
def test_isolate_takes_only_0_or_1(value):
    with pytest.raises(d.Refused, match="isolate"):
        d.clean_config({**GOOD, "isolate": value}, ["wlp4s0"])
