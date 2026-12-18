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
