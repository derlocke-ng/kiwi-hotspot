"""The user part's core: reading kiwi-proxy's exits, describing a hotspot."""

from __future__ import annotations

import json

import pytest

from kiwi_hotspot.core import daemon, exits, hotspot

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
    """kiwi-proxy's acquire/relinquish as Hotspot calls them, with the state they
    keep: lent handles, and whether a lend started the gateway."""

    def __init__(self, *, own_port=None, busy=None, can=True):
        self.handles: dict[str, dict] = {}
        self.own_port, self.busy, self.can = own_port, busy, can
        self.calls: list[tuple] = []
        self.next = 0

    def run(self, *args, timeout=120):
        self.calls.append(args)
        if args[0] == "acquire":
            if self.busy:
                raise exits.ExitError(self.busy)
            self.next += 1
            handle = f"h{self.next}"
            port = self.own_port or 40100 + self.next
            self.handles[handle] = {"port": port, "temporary": self.own_port is None}
            return json.dumps({
                "handle": handle, "exit_id": "e1d", "exit": args[1], "owner": "kiwi-hotspot",
                "listener": f"127.0.0.1:{port}", "mode": "sealed", "ready": True,
                "temporary": self.own_port is None, "started": True,
                **({"username": "lent", "password": "made-for-it"}
                   if "--with-password" in args and self.own_port is None else {})})  # fmt: skip
        if args[0] == "relinquish":
            self.handles.pop(args[1], None)
            return "{}"
        raise AssertionError(f"unexpected kiwi-proxy {args}")


class FakeDaemon:
    def __init__(self):
        self.state = "off"
        self.start_error: Exception | None = None
        self.stop_error: Exception | None = None
        self.state_after_failed_start = "off"
        self.silent = False
        self.started: list[dict] = []

    def start(self, config):
        self.started.append(config)
        if self.start_error:
            self.state = self.state_after_failed_start
            raise self.start_error
        self.state = "on"

    def stop(self):
        if self.stop_error:
            raise self.stop_error
        self.state = "off"

    def status(self):
        if self.silent:
            raise daemon.DaemonError("the root part is not running")
        return {"state": self.state, "socks_port": "40101"}


@pytest.fixture
def world(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    proxy, d = FakeProxy(), FakeDaemon()
    monkeypatch.setattr(exits, "_run", proxy.run)
    proxy.help = "usage: … --for OWNER [--with-password]"
    monkeypatch.setattr(exits, "_acquire_help", lambda: proxy.help if proxy.can else "")
    monkeypatch.setattr(exits, "listening", lambda port, tries=20: True)
    for name in ("start", "stop", "status"):
        monkeypatch.setattr(daemon, name, getattr(d, name))
    return proxy, d


def start(**kw):
    return hotspot.start("tor", ssid="kiwi-x", password="k3vqa-9mxdt-aaaaa-bbbbb", **kw)


def test_a_session_borrows_a_port_and_gives_it_back_on_stop(world):
    proxy, d = world
    lent = start()
    assert d.started[0]["socks_port"] == str(lent.port) and proxy.handles
    assert hotspot.session_file().exists()
    hotspot.stop()
    assert d.state == "off" and not proxy.handles and not hotspot.session_file().exists()


def test_the_borrowed_port_asks_for_a_login_only_the_hotspot_has(world):
    proxy, d = world
    lent = start()
    assert (d.started[0]["socks_user"], d.started[0]["socks_password"]) == ("lent", "made-for-it")
    assert "made-for-it" not in hotspot.session_file().read_text() + repr(lent)
    hotspot.stop()
    proxy.help = "usage: … --for OWNER"  # kiwi-proxy 0.30 to 0.32
    start()
    assert "socks_user" not in d.started[1] and "--with-password" not in proxy.calls[-1]


def test_an_exit_with_its_own_port_is_used_as_it_is(world):
    proxy, d = world
    proxy.own_port = 1095
    lent = start()
    assert lent.port == 1095 and d.started[0]["socks_port"] == "1095"
    hotspot.stop()
    assert not proxy.handles


def test_a_busy_exit_is_refused_and_no_access_point_starts(world):
    proxy, d = world
    proxy.busy = "tor is in use (kf-br-x) without a port on this machine; it is not restarted"
    with pytest.raises(exits.ExitError, match="not restarted"):
        start()
    assert d.started == [] and not hotspot.session_file().exists()


def test_a_port_kiwi_proxy_cannot_find_starts_nothing(world):
    proxy, d = world
    proxy.busy = "tor: no free port on this machine"
    with pytest.raises(exits.ExitError, match="no free port"):
        start()
    assert d.started == []


def test_a_refused_start_gives_the_port_back_once_the_access_point_is_down(world):
    proxy, d = world
    d.start_error = daemon.DaemonError("'wlp9' is not a Wi-Fi device")
    with pytest.raises(daemon.DaemonError):
        start()
    assert not proxy.handles and not hotspot.session_file().exists()


def test_a_failed_start_whose_access_point_may_be_up_keeps_the_port(world):
    proxy, d = world
    d.start_error = daemon.DaemonError("the access point did not go down")
    d.state_after_failed_start = "blocked"
    with pytest.raises(daemon.DaemonError):
        start()
    assert proxy.handles and hotspot.session_file().exists(), "shared state kept, said"
    d.state = "off"
    assert "gave back" in hotspot.recover()
    assert not proxy.handles


def test_a_lost_reply_is_settled_by_asking(world):
    proxy, d = world
    d.start_error = daemon.DaemonTimeout("no reply")
    d.state_after_failed_start = "on"  # it did start
    lent = start()
    assert lent.handle in proxy.handles
    d.start_error, d.state_after_failed_start, d.state = daemon.DaemonTimeout("x"), "off", "off"
    proxy.handles.clear()
    with pytest.raises(daemon.DaemonTimeout):
        start()
    assert not proxy.handles, "it did not start: given back"


def test_after_a_crash_the_next_run_gives_the_port_back(world):
    proxy, d = world
    start()
    d.state = "off"  # the machine rebooted, or the window was killed
    assert "gave back" in hotspot.recover()
    assert not proxy.handles and not hotspot.session_file().exists()


def test_two_stops_give_back_once(world):
    proxy, d = world
    start()
    hotspot.stop()
    proxy.calls.clear()
    hotspot.stop()
    assert proxy.calls == []


def test_a_stop_that_does_not_take_the_access_point_down_keeps_the_port(world):
    proxy, d = world
    start()
    d.stop_error = daemon.DaemonError("the access point did not go down")
    with pytest.raises(daemon.DaemonError):
        hotspot.stop()
    assert proxy.handles
    d.stop_error = None
    hotspot.stop()
    assert not proxy.handles


def test_a_silent_root_part_never_lets_a_port_go(world):
    proxy, d = world
    start()
    d.silent = True
    assert hotspot.recover() == ""
    assert proxy.handles


def test_the_session_keeps_the_handle_not_the_name(world):
    proxy, d = world
    lent = start()
    saved = json.loads(hotspot.session_file().read_text())
    assert saved == {"handle": lent.handle, "exit_id": "e1d", "exit": "tor"}
    hotspot.stop()  # the exit renamed meanwhile changes nothing: the handle is given back
    assert ("relinquish", lent.handle, "--for", "kiwi-hotspot", "--json") in proxy.calls


def test_with_an_older_kiwi_proxy_nothing_is_changed_for_the_user(world, monkeypatch):
    proxy, d = world
    proxy.can = False
    monkeypatch.setattr(
        exits, "find", lambda name: exits.Exit(name, "tor", False, None, (), "x", True)
    )
    with pytest.raises(exits.ExitError, match="older than 0.30.*kiwi-proxy set tor --expose"):
        start()
    assert proxy.calls == [] and d.started == []
    monkeypatch.setattr(exits, "find", lambda name: exits.Exit(name, "tor", True, 1095, ()))
    assert start().port == 1095 and proxy.calls == []


def test_status_says_when_the_exit_is_not_answering():
    st = {"state": "on", "ssid": "kiwi-x", "exit": "tor", "clients": 1, "exit_answers": False}
    assert "tor is not answering" in hotspot.describe(st)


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


def test_isolation_is_sent_only_when_asked(world):
    """A root part from before 0.2 refuses keys it does not know: a start
    without isolation sends nothing new."""
    _proxy, d = world
    start()
    assert "isolate" not in d.started[-1]
    hotspot.stop()
    start(isolate=True)
    assert d.started[-1]["isolate"] == "1"
