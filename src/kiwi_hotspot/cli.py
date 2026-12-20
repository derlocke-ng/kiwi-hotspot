"""The command: everything the window does, it does through the same core."""

from __future__ import annotations

import argparse
import getpass
import sys

from . import APP, __version__
from .core import daemon, exits, hotspot

ASK = "\0"  # --password without a value: no password can be this


def _fail(text: str) -> int:
    print(f"{APP}: {text}", file=sys.stderr)
    return 1


def cmd_exits(_a) -> int:
    for e in exits.load():
        state = "up" if e.running else "down"
        where = f"127.0.0.1:{e.port}" if e.port else e.why_not
        block = ", ".join(e.blocklists) or "no blocklist"
        print(f"{e.name:20} {e.kind:10} {state:5} {where}  [{block}]")
    return 0


def cmd_start(a) -> int:
    if a.password is not None and a.password_stdin:
        return _fail("give the password one way: --password or --password-stdin")
    password = a.password
    if password == ASK:
        password = getpass.getpass("password for the new network: ")
        if not password:
            return _fail("no password given")
    elif password is not None:
        note = "other users of this computer can see a password in a command; --password alone asks"
        print(f"{APP}: {note}", file=sys.stderr)
    if a.password_stdin:
        # Asked for explicitly: an empty line is a mistake in the script, not a
        # wish for a made-up password nobody would see.
        password = sys.stdin.readline().rstrip("\n")
        if not password:
            return _fail("--password-stdin: nothing on stdin")
    made = not password
    if made:
        password = hotspot.new_password()
    ssid = a.ssid or hotspot.default_ssid()
    e = hotspot.start(
        a.exit,
        ssid=ssid,
        password=password,
        band=a.band,
        device=a.device or "",
        isolate=a.isolate_guests,
    )
    print(f"hotspot up: {ssid}, through {e.name}{f' ({e.mode})' if e.mode else ''}")
    if made:
        print(f"password: {password}")
    return 0


def cmd_stop(_a) -> int:
    hotspot.stop()
    print("hotspot down")
    return 0


def cmd_status(_a) -> int:
    if note := hotspot.recover():
        print(note)
    st = daemon.status()
    if st.get("state") == "on":
        st["exit_answers"] = hotspot.exit_answers(st)
    print(hotspot.describe(st))
    return 0 if st.get("state") in ("on", "off") else 2


def cmd_devices(_a) -> int:
    found = daemon.devices()
    print("\n".join(found) if found else "no Wi-Fi device here can be an access point")
    return 0 if found else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog=APP, description="A Wi-Fi hotspot whose clients go through one kiwi-proxy exit"
    )
    parser.add_argument("--version", action="version", version=f"{APP} {__version__}")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser(
        "status", help="is a hotspot up, through which exit, how many devices"
    ).set_defaults(func=cmd_status)
    sub.add_parser("exits", help="the kiwi-proxy exits a hotspot can go through").set_defaults(
        func=cmd_exits
    )
    sub.add_parser("devices", help="the Wi-Fi devices that can be an access point").set_defaults(
        func=cmd_devices
    )
    st = sub.add_parser("start", help="start the hotspot through an exit")
    st.add_argument("exit", help="the kiwi-proxy exit (kiwi-hotspot exits)")
    st.add_argument("--ssid", help="the network's name; default kiwi-<this computer>")
    st.add_argument(
        "--password",
        nargs="?",
        const=ASK,
        metavar="TEXT",
        help="choose the password, 8 to 63 characters: asked for when TEXT is left out; "
        "default: one is made and printed",
    )
    st.add_argument("--password-stdin", action="store_true", help="read the password from stdin")
    st.add_argument(
        "--band", choices=("bg", "a"), default="bg", help="bg: 2.4 GHz (default), a: 5 GHz"
    )
    st.add_argument(
        "--device", help="the Wi-Fi device; default: the first that can be an access point"
    )
    st.add_argument(
        "--isolate-guests",
        action="store_true",
        help="devices on the hotspot cannot reach each other (if the Wi-Fi driver supports it)",
    )
    st.set_defaults(func=cmd_start)
    sub.add_parser("stop", help="stop the hotspot").set_defaults(func=cmd_stop)
    args = parser.parse_args(argv)
    if not args.command:
        args.func = cmd_status
    try:
        return args.func(args)
    except (daemon.DaemonError, exits.ExitError) as exc:
        return _fail(str(exc))
