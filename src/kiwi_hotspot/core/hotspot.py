"""Starting and describing a hotspot: what the command and the window share."""

from __future__ import annotations

import secrets
import socket

from . import daemon, exits

# 32 characters easy to read out and type on a phone: lower case and digits,
# without 1, l, i and o, which look alike. 20 draws give 100 bits.
ALPHABET = "abcdefghjkmnpqrstuvwxyz023456789"
DRAWS = 20
GROUP = 5

STATES = {
    "on": "On",
    "off": "Off",
    "blocked": "Blocking: the exit is not answering, clients get nothing",
    "unprotected": "NOT PROTECTED: the access point is up without its firewall",
}


def default_ssid() -> str:
    return f"kiwi-{socket.gethostname().split('.')[0]}"[:32]


def new_password() -> str:
    """20 characters, each drawn on its own (secrets), in groups of five:
    "k3vqa-9mxdt-…", 23 characters with the dashes, well within WPA2's 8 to 63."""
    chars = "".join(secrets.choice(ALPHABET) for _ in range(DRAWS))
    return "-".join(chars[i : i + GROUP] for i in range(0, DRAWS, GROUP))


def password_field(on: bool, mine: bool) -> tuple[str, bool]:
    """What the window's password row says, and whether it shows its text.

    Off: the row holds a proposal for the next start. On, started from this
    window: the text is the network's password. On, started elsewhere (the
    command, or before the window opened): the password is not known here, and
    a fresh proposal must not pass for it."""
    if not on:
        return "New Password (8 to 63 characters)", True
    if mine:
        return "Password of This Network", True
    return "Password: Set When It Started, Not Shown Here", False


def start(
    exit_name: str, *, ssid: str, password: str, band: str = "bg", device: str = ""
) -> exits.Exit:
    """Bring the exit up (kiwi-proxy), then the hotspot through it (the daemon)."""
    e = exits.prepare(exit_name)
    daemon.start(
        {
            "ssid": ssid,
            "password": password,
            "band": band,
            "device": device,
            "socks_port": str(e.port),
            "exit": e.name,
        }
    )
    return e


def describe(st: dict) -> str:
    state = st.get("state", "off")
    if state == "off":
        return "Off" + (f" — last try: {st['error']}" if st.get("error") else "")
    n = int(st.get("clients", 0))
    who = f"{n} device{'s' if n != 1 else ''}"
    text = STATES.get(state, state)
    if state == "on":
        text = f"On — {st.get('ssid', '')} through {st.get('exit') or 'an exit'}, {who}"
    return text
