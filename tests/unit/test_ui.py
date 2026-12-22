"""GTK pieces of the window, built on a private headless display only
(docs/plan/tools/gui-tests-headless.sh); skipped without one."""

from __future__ import annotations

import os

import pytest

gi = pytest.importorskip("gi", exc_type=ImportError)
if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
    pytest.skip("no display", allow_module_level=True)
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402


def test_the_info_button_links_to_the_docs():
    from kiwi_hotspot.ui import window

    Adw.init()
    button = window._info("text", "isolate-guests")
    assert isinstance(button, Gtk.MenuButton)
    link = button.get_popover().get_child().get_last_child()
    assert link.get_uri() == "https://kiwi-network.eu/docs/clients/kiwi-hotspot/#isolate-guests"


def test_isolate_guests_is_remembered_off_by_default():
    from kiwi_hotspot.ui import window

    assert window.DEFAULTS["isolate"] is False


def test_the_window_says_what_runs_and_holds_the_rows_while_starting(monkeypatch):
    """A field edited while the hotspot starts, or after, is not the network that runs;
    a service that does not answer is not "Off"."""
    from kiwi_hotspot.core import daemon, exits, hotspot
    from kiwi_hotspot.ui import window as w
    from kiwi_hotspot.kit import worker

    def silent():
        raise daemon.DaemonError("the root part is not running")

    monkeypatch.setattr(daemon, "status", silent)
    monkeypatch.setattr(daemon, "devices", lambda: ["wlan0"])
    monkeypatch.setattr(hotspot, "recover", lambda: "")
    monkeypatch.setattr(exits, "load", lambda: [exits.parse({"name": "tor", "running": True})])
    monkeypatch.setattr(worker, "run", lambda work, done, failed=None: done(work()))
    win = w.Window()
    assert win.state_row.get_subtitle().startswith("Unavailable") and not win.toggle.get_sensitive()

    monkeypatch.setattr(
        daemon,
        "status",
        lambda: {"state": "on", "ssid": "running-net", "exit": "tor", "clients": 0},
    )
    monkeypatch.setattr(hotspot, "exit_answers", lambda st: True)
    win.ssid.set_text("typed later")
    win.refresh()
    assert win.ssid.get_text() == "running-net" and not win.ssid.get_sensitive()

    monkeypatch.setattr(daemon, "status", lambda: {"state": "off"})
    win.refresh()
    started = []
    monkeypatch.setattr(worker, "run", lambda work, done, failed=None: started.append(work))
    win.on_toggle()
    assert started and not any(
        r.get_sensitive() for r in (win.ssid, win.password, win.band, win.device, win.isolate)
    )
