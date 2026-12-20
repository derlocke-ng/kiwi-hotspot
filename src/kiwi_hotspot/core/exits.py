"""The kiwi-proxy exits a hotspot can go through, asked of kiwi-proxy's own
command. kiwi-hotspot changes nothing in kiwi-proxy's saved settings.

A hotspot needs the exit's SOCKS5 on this machine's loopback. kiwi-proxy 0.30
lends one for the session (`kiwi-proxy acquire EXIT --for kiwi-hotspot`): an
exit with a loopback port of its own is used as it is, any other gets a port
nothing saves, and `relinquish` gives it back. With an older kiwi-proxy only an
exit with a loopback port of its own can be used; making one is the user's
choice (`kiwi-proxy set NAME --expose 127.0.0.1:PORT`), never made here.
"""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import time
from dataclasses import dataclass, field

KIWI_PROXY = "kiwi-proxy"
OWNER = "kiwi-hotspot"


class ExitError(RuntimeError):
    pass


@dataclass(frozen=True)
class Exit:
    name: str
    kind: str  # "Tor", "9proxy", … or "direct" / "proxy"
    running: bool
    port: int | None  # the loopback SOCKS5 port, when exposed there without a user
    blocklists: tuple[str, ...]
    why_not: str = ""  # why a hotspot cannot use it as it is
    needs_port: bool = False  # it has no host port yet: kiwi-proxy lends one

    @property
    def usable(self) -> bool:
        return self.port is not None and self.running


def available() -> bool:
    return shutil.which(KIWI_PROXY) is not None


def _run(*args: str, timeout: int = 120) -> str:
    try:
        r = subprocess.run([KIWI_PROXY, *args], capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise ExitError("kiwi-proxy is not installed: kiwi install kiwi-proxy") from None
    except subprocess.TimeoutExpired:
        raise ExitError(f"kiwi-proxy {args[0]} took too long") from None
    if r.returncode:
        last = (r.stderr.strip() or r.stdout.strip()).splitlines()
        raise ExitError(last[-1] if last else f"kiwi-proxy {args[0]} failed")
    return r.stdout


def parse(entry: dict) -> Exit:
    ep = entry.get("endpoint") or {}
    kind = ep.get("module") or ("direct" if ep.get("host") == "direct" else "proxy")
    expose = entry.get("expose")
    port, why, needs = None, "", False
    if not expose:
        why, needs = "no port on this machine yet; one is lent while the hotspot runs", True
    elif expose.get("bind", "127.0.0.1") not in ("127.0.0.1", "localhost"):
        why = "its host port is not on 127.0.0.1"
    elif expose.get("username"):
        why = "its host port asks for a user; a hotspot needs it without one, on 127.0.0.1"
    else:
        port = int(expose["port"])
    return Exit(
        name=str(entry.get("name", "")),
        kind=str(kind),
        running=bool(entry.get("running")),
        port=port,
        blocklists=tuple((entry.get("dns") or {}).get("blocklists") or ()),
        why_not=why,
        needs_port=needs,
    )


def load() -> list[Exit]:
    try:
        data = json.loads(_run("list", "--json"))
    except ValueError:
        raise ExitError("kiwi-proxy list --json did not answer with JSON") from None
    return sorted((parse(e) for e in data if isinstance(e, dict)), key=lambda e: e.name.lower())


def find(name: str) -> Exit:
    for e in load():
        if e.name == name:
            return e
    raise ExitError(f"kiwi-proxy has no exit called '{name}' (kiwi-proxy list)")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def listening(port: int, tries: int = 20) -> bool:
    """Something answers on 127.0.0.1:PORT. `running` only says the exit's
    gateway is up, not that it was started with this host port."""
    for _ in range(tries):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.25)
    return False


@dataclass(frozen=True)
class Lent:
    """An exit's SOCKS5 on 127.0.0.1:port for this hotspot. `handle` is None when
    nothing was lent (an older kiwi-proxy, the exit's own port used as it is)."""

    handle: str | None
    exit_id: str
    name: str
    port: int
    mode: str
    username: str = ""  # what the port asks for; "" when it asks for nothing
    password: str = field(default="", repr=False)


_ACQUIRE: str | None = None


def _acquire_help() -> str:
    global _ACQUIRE
    if _ACQUIRE is None:
        try:
            r = subprocess.run(
                [KIWI_PROXY, "acquire", "--help"], capture_output=True, text=True, timeout=30
            )
            _ACQUIRE = r.stdout if r.returncode == 0 else ""
        except (FileNotFoundError, subprocess.TimeoutExpired):
            _ACQUIRE = ""
    return _ACQUIRE


def can_acquire() -> bool:
    """Does this kiwi-proxy lend ports (0.30 and later)?"""
    return bool(_acquire_help())


def with_password() -> bool:
    """Does it lend them with a password (0.33 and later)? 127.0.0.1 is every user's on
    this computer; with one, only the hotspot gets through the port."""
    return "--with-password" in _acquire_help()


def acquire(name: str) -> Lent:
    """The exit's SOCKS5 on this machine's loopback for the session, checked:
    on 127.0.0.1, ready, answering. Busy or incompatible exits are refused by
    kiwi-proxy, never restarted under their users."""
    if not can_acquire():
        return _own_port(name)
    guard = ("--with-password",) if with_password() else ()
    try:
        got = json.loads(_run("acquire", name, "--for", OWNER, *guard, "--json", timeout=300))
    except ValueError:
        raise ExitError("kiwi-proxy acquire did not answer with JSON") from None
    host, _, port = str(got.get("listener", "")).rpartition(":")
    if host != "127.0.0.1" or not port.isdigit() or not got.get("ready"):
        relinquish(got.get("handle"))
        raise ExitError(f"{name}: kiwi-proxy lent no usable port ({got.get('listener')})")
    lent = Lent(
        got["handle"], got["exit_id"], got.get("exit", name), int(port), got.get("mode", ""),
        got.get("username") or "", got.get("password") or "",
    )  # fmt: skip
    if not listening(lent.port):
        relinquish(lent.handle)
        raise ExitError(f"{name} is up, but nothing answers on 127.0.0.1:{lent.port}")
    return lent


def relinquish(handle: str | None) -> None:
    if handle:
        _run("relinquish", handle, "--for", OWNER, "--json")


def _own_port(name: str) -> Lent:
    """An older kiwi-proxy: the exit's own loopback port, as it is, nothing
    changed. Without one, say what the user can set up once."""
    e = find(name)
    if e.port is None:
        how = (
            f"kiwi-proxy set {name} --expose 127.0.0.1:{free_port()}, then kiwi-proxy up {name}"
            if e.needs_port
            else e.why_not
        )
        raise ExitError(
            f"{name}: this kiwi-proxy is older than 0.30 and lends no port; give the exit a "
            f"port of its own once, if you want that: {how}"
        )
    if not e.running or not listening(e.port):
        raise ExitError(f"{name} is not up on 127.0.0.1:{e.port} (kiwi-proxy up {name})")
    return Lent(None, "", name, e.port, "")
