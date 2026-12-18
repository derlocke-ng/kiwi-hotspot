# kiwi-hotspot

kiwi-hotspot turns your computer's Wi-Fi card into a hotspot whose devices
reach the Internet only through one
[kiwi-proxy](https://kiwi-network.eu/docs/clients/kiwi-proxy/) exit. An *exit*
is a connection that kiwi-proxy keeps in its own container: Tor, a VPN, a
SOCKS5 proxy, or your own line with ad-blocking lists. A phone, a television
or a guest's laptop that joins the hotspot uses that exit, with its
blocklists and its DNS, and has no other way out. If the exit stops, the
devices get nothing; they never fall back to your computer's own connection.

It is part of the Kiwi desktop: apps for Linux workstations that
[kiwi-updater](https://kiwi-network.eu/docs/desktop/kiwi-updater/) installs
from git catalogs. It has a command, a GTK window and a root service.

- Latest release: **v0.2.1**, in the
  [Kiwi catalog](https://kiwi-network.eu/docs/desktop/catalogs/). Its firewall
  and tunnel are tested in containers at every change; on real hardware it
  has been tested on one computer with a phone.
- Runs on: Linux with NetworkManager, nftables and systemd, on x86_64 and
  aarch64. CI tests on Ubuntu 24.04 and a Fedora container.
- License: GPL-3.0-or-later

> [!NOTE]
> Made with the help of AI (Anthropic's Claude, GitHub Copilot) and tested before every release.
> Mistakes can still happen: please [tell us](https://github.com/derlocke-ng/kiwi-hotspot/issues).

## Install

```bash
kiwi install kiwi-hotspot
```

Install kiwi-proxy first if you do not have it (`kiwi install kiwi-proxy`).
The command and the window
go to `~/.local`. The root service, its firewall rules and the tunnel program
are installed as root; [Install](docs/install.md) lists every file.

## Quick start

```bash
kiwi-hotspot exits
```

This lists your kiwi-proxy exits. Start the hotspot through one of them:

```bash
kiwi-hotspot start tor
```

The command prints the network's name and a new password. Join it from a
phone, and stop it with `kiwi-hotspot stop`. The window, **Kiwi Hotspot** in
your app grid, does the same.

## Documentation

| Page | What it covers |
|---|---|
| [Install](docs/install.md) | what you need, what is installed where, uninstall |
| [Using kiwi-hotspot](docs/usage.md) | the command, the window, exits, states |
| [Security](docs/security.md) | the path a device's traffic takes, what is blocked, known gaps |
| [Development](docs/development.md) | tests, CI, releases |

The same pages are on [kiwi-network.eu](https://kiwi-network.eu/docs/).
Release notes: [CHANGELOG.md](CHANGELOG.md).

## License

GPL-3.0-or-later; see [LICENSE](LICENSE).
