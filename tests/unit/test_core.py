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


def test_a_made_password_is_twenty_independent_draws_from_32_characters(monkeypatch):
    """100 bits: 20 characters, each drawn on its own from 32 that are easy to
    type on a phone (no capitals, nothing that looks like 1, l, I or O)."""
    assert len(hotspot.ALPHABET) == 32 == len(set(hotspot.ALPHABET))
    assert not set(hotspot.ALPHABET) & set("1liIoO")
    assert all(c.islower() or c.isdigit() for c in hotspot.ALPHABET)
    draws = []

    def choice(seq):
        draws.append(seq)
        return seq[len(draws) % len(seq)]

    monkeypatch.setattr(hotspot.secrets, "choice", choice)
    pw = hotspot.new_password()
    assert len(draws) == 20 and all(d == hotspot.ALPHABET for d in draws)
    groups = pw.split("-")
    assert [len(g) for g in groups] == [5, 5, 5, 5], "grouped for reading it out"
    assert all(c in hotspot.ALPHABET for c in "".join(groups))


def test_made_passwords_differ():
    assert len({hotspot.new_password() for _ in range(200)}) == 200


def test_describe():
    assert hotspot.describe({"state": "off"}) == "Off"
    assert "boom" in hotspot.describe({"state": "off", "error": "boom"})
    on = hotspot.describe({"state": "on", "ssid": "kiwi-x", "exit": "tor", "clients": 2})
    assert "kiwi-x" in on and "tor" in on and "2 devices" in on
    assert "nothing" in hotspot.describe({"state": "blocked", "clients": 1})
    assert "NOT PROTECTED" in hotspot.describe({"state": "unprotected"})
    assert len(hotspot.default_ssid().encode()) <= 32


class FakeProxy:
    """kiwi-proxy as `prepare` sees it: `set` saves a host port, `up` gives a
    gateway that port unless something uses the exit as it was started."""

    def __init__(self, *, running, exposed, live, in_use=False):
        self.running, self.live, self.in_use = running, live, in_use
        self.port = 4000 if exposed else None
        self.calls = []

    def run(self, *args, timeout=120):
        self.calls.append(args[0])
        if args[0] == "set":
            self.port = int(args[-1].rpartition(":")[2])
        elif args[0] == "up":
            if self.running and not self.live and self.in_use:
                raise exits.ExitError("exit 'tor' is up with other settings and in use (fox)")
            self.running = self.live = True
        return ""

    def find(self, name):
        return exits.Exit(name, "tor", self.running, self.port, ())


def _prepare(monkeypatch, fake):
    monkeypatch.setattr(exits, "_run", fake.run)
    monkeypatch.setattr(exits, "find", fake.find)
    monkeypatch.setattr(exits, "listening", lambda port, tries=20: fake.live)
    return exits.prepare("tor")


def test_an_exit_already_up_without_a_host_port_is_started_again_with_one(monkeypatch):
    fake = FakeProxy(running=True, exposed=False, live=False)
    e = _prepare(monkeypatch, fake)
    assert fake.calls == ["set", "up"] and e.usable and fake.live


def test_an_exit_up_with_its_host_port_is_left_as_it_is(monkeypatch):
    fake = FakeProxy(running=True, exposed=True, live=True)
    assert _prepare(monkeypatch, fake).port == 4000 and fake.calls == ["up"]


def test_an_exit_in_use_without_the_port_is_refused_with_the_way_out(monkeypatch):
    import pytest

    fake = FakeProxy(running=True, exposed=True, live=False, in_use=True)
    with pytest.raises(exits.ExitError, match="kiwi-proxy up --replace tor"):
        _prepare(monkeypatch, fake)


def test_listening_is_about_the_port_itself():
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        assert exits.listening(s.getsockname()[1], tries=1)
    assert not exits.listening(exits.free_port(), tries=1)


def test_the_window_never_passes_a_proposal_off_as_the_networks_password():
    assert hotspot.password_field(on=False, mine=False) == (
        "New Password (8 to 63 characters)",
        True,
    )
    assert hotspot.password_field(on=True, mine=True) == ("Password of This Network", True)
    title, shown = hotspot.password_field(on=True, mine=False)
    assert not shown and "Not Shown" in title
