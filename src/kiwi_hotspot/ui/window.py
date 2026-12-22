"""The main window: the hotspot, its exit, and who is connected.

What is the kit's and what is the app's:
  kit   header bar, menu, About, Preferences (Appearance, Window), window
        size, settings file
  app   the hotspot page; starting and stopping go through core.hotspot, the
        same as the command
"""

from __future__ import annotations

from gi.repository import Adw, Gio, GLib, Gtk

from .. import INFO
from ..core import daemon, exits, hotspot
from ..kit import geometry, header, worker
from ..kit.prefs import Preferences
from ..kit.settings import Store

DOCS = "https://kiwi-network.eu/docs/clients/kiwi-hotspot/"


def _info(text: str, anchor: str) -> Gtk.MenuButton:
    """A flat (?) that opens `text` in a popover, with a link to the docs: the
    explanation behind a short row (the kiwi UI rule)."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=10,
                  margin_bottom=10, margin_start=12, margin_end=12)  # fmt: skip
    box.append(Gtk.Label(label=text, wrap=True, max_width_chars=44, xalign=0))
    more = Gtk.LinkButton(uri=f"{DOCS}#{anchor}", label="More in the docs", halign=Gtk.Align.START)
    more.add_css_class("flat")
    box.append(more)
    mark = Gtk.Label(label="?")
    mark.add_css_class("heading")
    button = Gtk.MenuButton(child=mark, valign=Gtk.Align.CENTER, popover=Gtk.Popover(child=box),
                            tooltip_text="What is this?")  # fmt: skip
    button.add_css_class("flat")
    button.add_css_class("circular")
    button.update_property([Gtk.AccessibleProperty.LABEL], ["More about this"])
    return button


DEFAULTS = {"ssid": "", "band": "bg", "exit": "", "device": "", "isolate": False}
BANDS = [
    ("bg", "2.4 GHz — reaches further, every device knows it"),
    ("a", "5 GHz — faster, shorter range"),
]
# The root part says when it changed (its Changed signal); this is the backstop,
# and how exits made or started in Kiwi Proxy show up.
REFRESH_SECONDS = 20


class Window(Adw.ApplicationWindow):
    def __init__(self, **kwargs) -> None:
        super().__init__(title=INFO.name, **kwargs)
        self.store = Store(INFO, DEFAULTS)
        geometry.restore(self, INFO)
        self._exits: list[exits.Exit] = []
        self._ticking = False
        self._devices: list[str] = []
        self._filling = False  # the rows are being filled, not chosen from
        self._busy = False

        self.header = header.build(
            self, INFO, on_refresh=self.refresh, on_preferences=self.open_preferences
        )

        page = Adw.PreferencesPage()
        self.banner = Adw.Banner()

        state = Adw.PreferencesGroup()
        self.state_row = Adw.ActionRow(title="Hotspot", subtitle="…")
        self.state_row.add_prefix(Gtk.Image(icon_name="network-wireless-hotspot-symbolic"))
        self.toggle = Gtk.Button(label="Start", valign=Gtk.Align.CENTER)
        self.toggle.add_css_class("suggested-action")
        self.toggle.connect("clicked", lambda *_a: self.on_toggle())
        self.state_row.add_suffix(self.toggle)
        state.add(self.state_row)
        page.add(state)

        net = Adw.PreferencesGroup(
            title="Network",
            description="What devices see and type to join.",
        )
        self.ssid = Adw.EntryRow(title="Name", text=self.store["ssid"] or hotspot.default_ssid())
        self.password = Adw.PasswordEntryRow(title=hotspot.password_field(False, False)[0])
        self.password.set_text(hotspot.new_password())
        self._password_mine = False  # the running network's password is this row's text
        new_pw = Gtk.Button(
            icon_name="view-refresh-symbolic", valign=Gtk.Align.CENTER, tooltip_text="New Password"
        )
        new_pw.add_css_class("flat")
        new_pw.connect("clicked", lambda *_a: self.password.set_text(hotspot.new_password()))
        self.password.add_suffix(new_pw)
        self.band = Adw.ComboRow(
            title="Band", model=Gtk.StringList.new([label for _k, label in BANDS])
        )
        self.band.set_selected(
            [k for k, _l in BANDS].index(self.store["band"])
            if self.store["band"] in ("bg", "a")
            else 0
        )
        self.device = Adw.ComboRow(
            title="Wi-Fi Device", subtitle="…", model=Gtk.StringList.new(["…"])
        )
        self.device.connect("notify::selected", lambda *_a: self._on_device_picked())
        self.isolate = Adw.SwitchRow(
            title="Isolate Guests",
            subtitle="Devices can't reach each other",
            active=bool(self.store["isolate"]),
        )
        self.isolate.add_suffix(
            _info(
                "Each device on the hotspot reaches the exit, but not the other devices on "
                "it: no shared printers, casting or file sharing between them. The Wi-Fi "
                "driver does this; most Linux drivers do, a few ignore it.",
                "isolate-guests",
            )
        )
        for row in (self.ssid, self.password, self.band, self.device, self.isolate):
            net.add(row)
        page.add(net)

        through = Adw.PreferencesGroup(
            title="Through",
            description="Everything from the hotspot's devices leaves through this kiwi-proxy exit, "
            "names included. The exit's own settings apply: its blocklists, its countries. "
            "Change them in Kiwi Proxy.",
        )
        self.exit_row = Adw.ComboRow(title="Exit", subtitle="…")
        self.exit_row.connect("notify::selected", lambda *_a: self._on_exit_picked())
        through.add(self.exit_row)
        page.add(through)

        self.toasts = Adw.ToastOverlay(child=page)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        body.append(self.banner)
        body.append(self.toasts)
        view = Adw.ToolbarView(content=body)
        view.add_top_bar(self.header)
        self.set_content(view)

        self._closed = False
        self.connect("close-request", self._on_close)
        self.refresh()
        self._timer = GLib.timeout_add_seconds(REFRESH_SECONDS, self._tick)
        self._bus, self._signal = None, 0
        try:
            self._bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            self._signal = self._bus.signal_subscribe(
                daemon.BUS_NAME, daemon.BUS_NAME, "Changed", daemon.OBJ_PATH, None,
                Gio.DBusSignalFlags.NONE, lambda *_a: self._tick(),
            )  # fmt: skip
        except GLib.Error:
            pass  # no system bus here: the timer alone

    # ── reading ───────────────────────────────────────────────────────────
    def toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=6))

    def _tick(self) -> bool:
        if not self._busy and not self._ticking:
            self._ticking = True
            worker.run(self._read_tick, self._show_tick, self._tick_failed)
        return GLib.SOURCE_CONTINUE

    def _read_tick(self):
        """The hotspot's state, and the exits again: one may have been
        started, stopped or made in Kiwi Proxy since the window opened."""
        st = self._read_status()
        try:
            return st, exits.load()
        except exits.ExitError:
            return st, None

    def _tick_failed(self, _exc: Exception) -> None:
        self._ticking = False

    def _show_tick(self, result) -> None:
        self._ticking = False
        if self._closed:
            return
        st, found = result
        if self._busy:
            return
        if found is not None and found != self._exits:
            if [e.name for e in found] == [e.name for e in self._exits]:
                self._exits = found  # same list: only what the row says changes
                self._show_exit()
            else:
                self.refresh()  # another list: the row needs its model again
                return
        self._show_status(st)

    @staticmethod
    def _read_status():
        try:
            hotspot.recover()  # a port left lent by a crash is given back
            st = daemon.status()
            if st.get("state") == "on":
                st["exit_answers"] = hotspot.exit_answers(st)
            return st, ""
        except daemon.DaemonError as exc:
            # Not "off": nobody knows, and a hotspot may be up without its service.
            return {"state": "unavailable"}, str(exc)

    def refresh(self) -> None:
        def work():
            st = self._read_status()
            try:
                devices = daemon.devices()
            except daemon.DaemonError:
                devices = []
            try:
                return st, exits.load(), "", devices
            except exits.ExitError as exc:
                return st, [], str(exc), devices

        worker.run(work, self._show_all, lambda exc: self.toast(str(exc)))

    def _show_all(self, result) -> None:
        if self._closed:
            return
        st, found, problem, devices = result
        self._filling = True
        self._exits = found
        self._devices = devices
        self.device.set_model(Gtk.StringList.new(devices or ["none"]))
        using = st[0].get("device") or self.store["device"]
        self.device.set_selected(devices.index(using) if using in devices else 0)
        self.device.set_subtitle(
            "The card that becomes the access point."
            if devices
            else "No Wi-Fi device here can be an access point."
        )
        names = [f"{e.name} — {e.kind}" for e in found]
        self.exit_row.set_model(Gtk.StringList.new(names or ["no exits"]))
        wanted = st[0].get("exit") or self.store["exit"]
        index = next((i for i, e in enumerate(found) if e.name == wanted), 0)
        self.exit_row.set_selected(index)
        self._filling = False
        self._show_exit()
        self._show_status(st, problem)

    def _on_exit_picked(self) -> None:
        """Your choice is kept from the moment you make it, not only after a
        start that worked: a refresh after a failed start used to put the
        first exit of the list back."""
        e = self._selected()
        if not self._filling and e is not None:
            self.store.set("exit", e.name)
        self._show_exit()

    def _on_device_picked(self) -> None:
        i = self.device.get_selected()
        if not self._filling and 0 <= i < len(self._devices):
            self.store.set("device", self._devices[i])

    def _show_exit(self) -> None:
        e = self._selected()
        if e is None:
            self.exit_row.set_subtitle("make one in Kiwi Proxy first")
            return
        bits = ["up" if e.running else "down — started with the hotspot"]
        bits.append("blocks " + ", ".join(e.blocklists) if e.blocklists else "no blocklist")
        if e.port is None and e.why_not and not e.needs_port:
            bits.append(e.why_not)
        self.exit_row.set_subtitle(GLib.markup_escape_text(" · ".join(bits)))

    def _selected(self) -> exits.Exit | None:
        i = self.exit_row.get_selected()
        return self._exits[i] if 0 <= i < len(self._exits) else None

    def _show_status(self, st_and_problem, problem: str = "") -> None:
        st, daemon_problem = st_and_problem
        problem = daemon_problem or problem
        self.banner.set_title(problem)
        self.banner.set_revealed(bool(problem))
        state = st.get("state", "off")
        self.state_row.set_subtitle(GLib.markup_escape_text(hotspot.describe(st)))
        on = state not in ("off", "unavailable")
        if on and st.get("ssid") and not self._busy:
            self.ssid.set_text(st["ssid"])  # the network as it runs, not a later edit
        self.toggle.set_label("Stop" if on else "Start")
        for css, wanted in (("destructive-action", on), ("suggested-action", not on)):
            (self.toggle.add_css_class if wanted else self.toggle.remove_css_class)(css)
        self.toggle.set_sensitive(
            not self._busy
            and not daemon_problem
            and (on or (bool(self._exits) and bool(self._devices)))
        )
        for row in (self.ssid, self.password, self.band, self.device, self.isolate, self.exit_row):
            row.set_sensitive(not on and not self._busy)
        self._show_password(on)
        self.header.kit_title.set_subtitle("on" if state == "on" else "")

    def _show_password(self, on: bool) -> None:
        if self._busy:
            return  # mid-start, the daemon may say "on" before the start returns
        if not on:
            self._password_mine = False
        title, shown = hotspot.password_field(on, self._password_mine)
        self.password.set_title(title)
        if not shown:
            self.password.set_text("")
        elif not on and not self.password.get_text():
            self.password.set_text(hotspot.new_password())

    # ── acting ────────────────────────────────────────────────────────────
    def on_toggle(self) -> None:
        going_down = self.toggle.get_label() == "Stop"
        e = self._selected()
        ssid, password = self.ssid.get_text().strip(), self.password.get_text()
        band = BANDS[self.band.get_selected()][0]
        isolate = self.isolate.get_active()
        i = self.device.get_selected()
        device = self._devices[i] if 0 <= i < len(self._devices) else ""
        self._busy = True
        self.toggle.set_sensitive(False)
        # What starts is what the rows say now: they wait until it has.
        for row in (self.ssid, self.password, self.band, self.device, self.isolate, self.exit_row):
            row.set_sensitive(False)
        self.state_row.set_subtitle(
            "stopping…" if going_down else f"starting {e.name if e else ''}…"
        )

        def work():
            if going_down:
                hotspot.stop()
                return None
            return hotspot.start(
                e.name, ssid=ssid, password=password, band=band, device=device, isolate=isolate
            )

        def done(result) -> None:
            self._busy = False
            self._password_mine = result is not None
            if result is not None:
                for key, value in (
                    ("ssid", ssid),
                    ("band", band),
                    ("exit", result.name),
                    ("device", device),
                    ("isolate", isolate),
                ):
                    self.store.set(key, value)
            self.refresh()

        def failed(exc: Exception) -> None:
            self._busy = False
            self.toast(str(exc))
            self.refresh()

        worker.run(work, done, failed)

    def open_preferences(self) -> None:
        Preferences(INFO, self.store, self).present(self)

    def _on_close(self, *_a) -> bool:
        self._closed = True  # a read still running answers into nothing
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        if self._signal and self._bus:
            self._bus.signal_unsubscribe(self._signal)
            self._signal = 0
        return False
