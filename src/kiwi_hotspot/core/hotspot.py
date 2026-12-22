"""Starting and describing a hotspot: what the command and the window share."""

from __future__ import annotations

import contextlib
import json
import os
import secrets
import socket
from pathlib import Path

from . import daemon, exits

# 32 characters easy to read out and type on a phone: lower case and digits,
# without 1, l, i and o, which look alike. 20 draws give 100 bits.
ALPHABET = "abcdefghjkmnpqrstuvwxyz023456789"
DRAWS = 20
GROUP = 5


# What this user's hotspot borrowed from kiwi-proxy (the handle of a lent port),
# so a stop, a failed start or the next run after a crash gives back exactly
# that. Private: it names an exit, nothing secret.
def session_file() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "kiwi-hotspot" / "session.json"


def _session() -> dict | None:
    try:
        return json.loads(session_file().read_text())
    except (OSError, ValueError):
        return None


def _save_session(lent: exits.Lent) -> None:
    path = session_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path.with_suffix(".tmp"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(json.dumps({"handle": lent.handle, "exit_id": lent.exit_id, "exit": lent.name}))
    path.with_suffix(".tmp").replace(path)


def _give_back(session: dict) -> None:
    exits.relinquish(session.get("handle"))
    session_file().unlink(missing_ok=True)


def _ap_off() -> bool | None:
    """Is the access point down? None when the root part does not answer."""
    try:
        return daemon.status().get("state") == "off"
    except daemon.DaemonError:
        return None


def recover() -> str:
    """After a crash or a lost reply: a borrowed port whose hotspot is down is
    given back. While the access point may still be up, nothing is given back."""
    session = _session()
    if not session:
        return ""
    if _ap_off() is True:
        _give_back(session)
        return f"gave back the port of {session.get('exit')} (its hotspot is down)"
    return ""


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
    exit_name: str,
    *,
    ssid: str,
    password: str,
    band: str = "bg",
    device: str = "",
    isolate: bool = False,
) -> exits.Lent:
    """Borrow the exit's SOCKS5 port (kiwi-proxy), then start the hotspot through
    it (the root part). If the start fails, the port is given back once the
    access point is known to be down; a lost reply is settled by asking."""
    recover()
    lent = exits.acquire(exit_name)
    if lent.handle:
        _save_session(lent)
    config = {
        "ssid": ssid, "password": password, "band": band, "device": device,
        "socks_port": str(lent.port), "exit": lent.name,
    }  # fmt: skip
    if lent.username:
        config |= {"socks_user": lent.username, "socks_password": lent.password}
    if isolate:
        # Sent only when asked for: a root part from before 0.2 refuses keys it
        # does not know, and without this one it starts as it always did.
        config["isolate"] = "1"
    try:
        daemon.start(config)
    except daemon.DaemonTimeout:
        if _ap_off() is False:
            return lent  # it did start; the reply was lost
        _rollback(lent)
        raise
    except daemon.DaemonError:
        _rollback(lent)
        raise
    return lent


def _rollback(lent: exits.Lent) -> None:
    if not lent.handle:
        return
    if _ap_off() is True:
        _give_back(_session() or {"handle": lent.handle})
    # Up or not known: the port stays lent and the session kept; recover() or
    # the next stop gives it back once the access point is down.


def stop() -> None:
    """Stop the hotspot, then give back what it borrowed — only once the access
    point is confirmed down. A second stop finds nothing to give back."""
    with contextlib.suppress(daemon.DaemonTimeout):  # settled below by asking
        daemon.stop()
    session = _session()
    if session is None:
        return
    off = _ap_off()
    if off is not True:
        raise daemon.DaemonError(
            "the access point is not confirmed down; the exit stays lent. Stop again"
        )
    _give_back(session)


def exit_answers(st: dict) -> bool:
    """Does the exit answer on the port the hotspot goes through?"""
    try:
        return exits.listening(int(st.get("socks_port", 0)), tries=1)
    except (TypeError, ValueError):
        return False


def describe(st: dict) -> str:
    state = st.get("state", "off")
    if state == "unavailable":
        return "Unavailable: the hotspot service does not answer"
    if state == "off":
        return "Off" + (f" — last try: {st['error']}" if st.get("error") else "")
    n = int(st.get("clients", 0))
    who = f"{n} device{'s' if n != 1 else ''}"
    text = STATES.get(state, state)
    if state == "on":
        text = f"On — {st.get('ssid', '')} through {st.get('exit') or 'an exit'}, {who}"
        if st.get("exit_answers") is False:
            text = (
                f"On, but {st.get('exit') or 'the exit'} is not answering: "
                f"{who} get nothing until it does"
            )
    return text
