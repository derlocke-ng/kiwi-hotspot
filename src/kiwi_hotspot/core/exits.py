"""The kiwi-proxy exits a hotspot can go through, asked of kiwi-proxy's own
command. kiwi-hotspot changes nothing in kiwi-proxy: an exit is made, set up
and brought up there, as for kiwi-fox and kiwi-custodia.

A hotspot needs the exit's SOCKS5 on this machine's loopback, which kiwi-proxy
calls *exposing* the exit: `kiwi-proxy set NAME --expose 127.0.0.1:PORT`.
"""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
from dataclasses import dataclass

KIWI_PROXY = "kiwi-proxy"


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
    port, why = None, ""
    if not expose:
        why = "not on this machine's loopback yet"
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


def prepare(name: str) -> Exit:
    """Make an exit usable for a hotspot with kiwi-proxy's own commands: put
    its SOCKS5 on 127.0.0.1 if it is not there, and bring it up. An exit whose
    host port is set up differently on purpose is left alone."""
    e = find(name)
    if e.port is None:
        if e.why_not and "yet" not in e.why_not:
            raise ExitError(f"{name}: {e.why_not}")
        _run("set", name, "--expose", f"127.0.0.1:{free_port()}")
        e = find(name)
    if not e.running or e.port is None:
        _run("up", name, timeout=300)
        e = find(name)
    if not e.usable:
        raise ExitError(f"{name} did not come up (kiwi-proxy up {name})")
    return e
