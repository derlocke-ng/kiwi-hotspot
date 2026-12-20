"""The command's start: where a password comes from, and where it shows."""

from __future__ import annotations

import io
import types

import pytest

from kiwi_hotspot import cli
from kiwi_hotspot.core import daemon, hotspot

MARK = "synthetic-pw-marker-0001"


@pytest.fixture
def started(monkeypatch):
    got = {}

    def start(exit_name, *, ssid, password, band, device, isolate=False):
        got.update(exit=exit_name, ssid=ssid, password=password, isolate=isolate)
        return types.SimpleNamespace(name=exit_name, kind="proxy", mode="sealed")

    monkeypatch.setattr(hotspot, "start", start)
    return got


def test_a_made_password_is_printed_once_after_the_start(started, capsys, monkeypatch):
    monkeypatch.setattr(hotspot, "new_password", lambda: MARK)
    assert cli.main(["start", "work"]) == 0
    out = capsys.readouterr().out
    assert started["password"] == MARK and out.count(MARK) == 1
    assert out.index("hotspot up") < out.index(MARK)


def test_a_made_password_is_not_shown_when_the_start_fails(monkeypatch, capsys):
    monkeypatch.setattr(hotspot, "new_password", lambda: MARK)

    def refuse(*_a, **_k):
        raise daemon.DaemonError("no Wi-Fi device can be an access point")

    monkeypatch.setattr(hotspot, "start", refuse)
    assert cli.main(["start", "work"]) == 1
    out, err = capsys.readouterr()
    assert MARK not in out and MARK not in err


def test_a_given_password_is_used_and_never_printed(started, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(MARK + "\n"))
    assert cli.main(["start", "work", "--password-stdin"]) == 0
    assert started["password"] == MARK
    out, err = capsys.readouterr()
    assert MARK not in out and MARK not in err


def test_password_stdin_with_nothing_on_it_is_refused(started, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("\n"))
    assert cli.main(["start", "work", "--password-stdin"]) == 1
    assert "nothing on stdin" in capsys.readouterr().err
    assert not started, "no hotspot with a made-up password instead"


def test_a_password_two_ways_is_refused(started, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(MARK + "\n"))
    assert cli.main(["start", "work", "--password", "x" * 10, "--password-stdin"]) == 1
    err = capsys.readouterr().err
    assert "one way" in err and MARK not in err and "x" * 10 not in err
    assert not started


def test_isolate_guests_reaches_the_start(started, capsys):
    assert (
        cli.main(["start", "tor", "--password", "k3vqa-9mxdt-aaaaa-bbbbb", "--isolate-guests"]) == 0
    )
    assert started["isolate"] is True


def test_password_alone_asks_without_showing_it(started, capsys, monkeypatch):
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: MARK)
    assert cli.main(["start", "work", "--password"]) == 0
    assert started["password"] == MARK
    out, err = capsys.readouterr()
    assert MARK not in out + err and not err


def test_a_password_in_the_command_still_works_and_says_who_sees_it(started, capsys):
    assert cli.main(["start", "work", "--password", MARK]) == 0
    assert started["password"] == MARK
    err = capsys.readouterr().err
    assert "other users of this computer can see" in err and MARK not in err
