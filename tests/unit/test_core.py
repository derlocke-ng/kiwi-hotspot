"""The user part's core: reading kiwi-proxy's exits, describing a hotspot."""

from __future__ import annotations

from kiwi_hotspot.core import exits, hotspot

ENTRY = {
    "name": "tor",
    "running": True,
    "endpoint": {"host": "10.89.0.2", "module": "tor"},
    "dns": {"blocklists": ["oisd-big"]},
    "expose": {"bind": "127.0.0.1", "port": 40123, "username": None},
}


def test_an_exposed_running_exit_is_usable():
    e = exits.parse(ENTRY)
    assert e.usable and e.port == 40123 and e.kind == "tor" and e.blocklists == ("oisd-big",)


def test_an_exit_that_is_not_on_loopback_says_why():
    assert "yet" in exits.parse({**ENTRY, "expose": None}).why_not
    other = exits.parse({**ENTRY, "expose": {"bind": "0.0.0.0", "port": 1, "username": None}})
    assert other.port is None and "127.0.0.1" in other.why_not
    user = exits.parse({**ENTRY, "expose": {"bind": "127.0.0.1", "port": 1, "username": "u"}})
    assert user.port is None and "user" in user.why_not


def test_a_down_exit_is_not_usable_yet():
    assert not exits.parse({**ENTRY, "running": False}).usable


def test_kinds():
    assert exits.parse({"name": "d", "endpoint": {"host": "direct"}}).kind == "direct"
    assert exits.parse({"name": "p", "endpoint": {"host": "1.2.3.4"}}).kind == "proxy"


def test_a_made_password_fits_wpa2():
    for _ in range(20):
        pw = hotspot.new_password()
        assert 8 <= len(pw) <= 63 and pw.isascii()


def test_describe():
    assert hotspot.describe({"state": "off"}) == "Off"
    assert "boom" in hotspot.describe({"state": "off", "error": "boom"})
    on = hotspot.describe({"state": "on", "ssid": "kiwi-x", "exit": "tor", "clients": 2})
    assert "kiwi-x" in on and "tor" in on and "2 devices" in on
    assert "nothing" in hotspot.describe({"state": "blocked", "clients": 1})
    assert "NOT PROTECTED" in hotspot.describe({"state": "unprotected"})
    assert len(hotspot.default_ssid().encode()) <= 32
