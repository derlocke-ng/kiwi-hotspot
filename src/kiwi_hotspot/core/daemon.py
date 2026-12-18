"""Talking to kiwi-hotspotd, the root part, over the system bus. The bus
policy lets the machine's admins call it without a password."""

from __future__ import annotations

from gi.repository import Gio, GLib

BUS_NAME = "eu.kiwinetwork.Hotspot"
OBJ_PATH = "/eu/kiwinetwork/Hotspot"


class DaemonError(RuntimeError):
    pass


class DaemonTimeout(DaemonError):
    """No reply in time: the call may or may not have happened. Ask status()."""


def _call(method: str, params: GLib.Variant | None, reply: str | None, timeout_ms: int = 90_000):
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        return bus.call_sync(
            BUS_NAME,
            OBJ_PATH,
            BUS_NAME,
            method,
            params,
            GLib.VariantType(reply) if reply else None,
            Gio.DBusCallFlags.NONE,
            timeout_ms,
            None,
        )
    except GLib.Error as exc:
        text = exc.message or ""
        if "ServiceUnknown" in text or "was not provided" in text or "Could not connect" in text:
            raise DaemonError(
                "the root part of kiwi-hotspot is not running (kiwi install kiwi-hotspot installs it; "
                "then: systemctl status kiwi-hotspotd)"
            ) from None
        if "Timeout" in text or "NoReply" in text:
            raise DaemonTimeout(f"the root part did not answer in time ({method})") from None
        if "AccessDenied" in text:
            raise DaemonError("only this machine's admins may run the hotspot") from None
        # the daemon's own message, without D-Bus's prefix
        raise DaemonError(
            text.split(": ", 2)[-1]
            if any(k in text for k in ("Refused", "Failed", "StillUp"))
            else text
        ) from None


def start(config: dict[str, str]) -> None:
    _call("Start", GLib.Variant("(a{ss})", ({k: str(v) for k, v in config.items()},)), None)


def stop() -> None:
    _call("Stop", None, None)


def status() -> dict:
    return _call("GetStatus", None, "(a{sv})", 15_000).unpack()[0]


def devices() -> list[str]:
    return list(_call("ListDevices", None, "(as)", 15_000).unpack()[0])
