"""Starting and describing a hotspot: what the command and the window share."""

from __future__ import annotations

import secrets
import socket

from . import daemon, exits

WORDS = (
    "kiwi",
    "mango",
    "papaya",
    "lychee",
    "quince",
    "guava",
    "melon",
    "peach",
    "plum",
    "fig",
    "lime",
    "pear",
)

STATES = {
    "on": "On",
    "off": "Off",
    "blocked": "Blocking: the exit is not answering, clients get nothing",
    "unprotected": "NOT PROTECTED: the access point is up without its firewall",
}


def default_ssid() -> str:
    return f"kiwi-{socket.gethostname().split('.')[0]}"[:32]


def new_password() -> str:
    """Three words and a number: typed on a phone, 8 to 63 characters."""
    return "-".join(secrets.choice(WORDS) for _ in range(3)) + f"-{secrets.randbelow(90) + 10}"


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
