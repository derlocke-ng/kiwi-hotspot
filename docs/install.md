# Install

## What you need

- Linux with NetworkManager, nftables and systemd. The root service calls
  `nmcli`, `nft`, `ip`, `iw` and `systemd-run`.
- A Wi-Fi card that can be an access point. `kiwi-hotspot devices` lists the
  ones NetworkManager reports as able to. A card that is the access point
  cannot be your own Wi-Fi connection at the same moment on most hardware,
  so the computer needs another way to the Internet, for example a cable or
  a second Wi-Fi card.
- [kiwi-proxy](https://kiwi-network.eu/docs/clients/kiwi-proxy/), which makes
  the exits. Install it with `kiwi install kiwi-proxy`.
- Python 3.11 with PyGObject; GTK 4 and libadwaita 1.5 for the window.
- An x86_64 or aarch64 processor. The tunnel program has no build for others
  in this release.

## Install with kiwi

```bash
kiwi install kiwi-hotspot
```

kiwi-hotspot has two parts, and kiwi installs both. The user part needs no
root. The root part is installed by kiwi's root helper, or after you type
your password if you run kiwi without the helper.

## From a checkout

```bash
./install.sh install
```

This installs the user part to `~/.local`. The root part is installed as
root:

```bash
sudo KIWI_SCOPE=system ./install.sh install
```

## What is installed where

The user part:

| Path | What it is |
|---|---|
| `~/.local/bin/kiwi-hotspot` | the command |
| `~/.local/bin/kiwi-hotspot-gui` | the window |
| `~/.local/lib/kiwi-hotspot/` | the Python package |
| `~/.local/share/applications/eu.kiwinetwork.KiwiHotspot.desktop` | the app grid entry |
| `~/.local/share/icons/hicolor/scalable/apps/eu.kiwinetwork.KiwiHotspot.svg` | the icon |
| `~/.config/kiwi-hotspot/settings.json` | the window's settings: name, band, exit |

The root part:

| Path | What it is |
|---|---|
| `/usr/local/sbin/kiwi-hotspotd` | the root service |
| `/etc/systemd/system/kiwi-hotspotd.service` | its systemd unit, enabled and started |
| `/etc/dbus-1/system.d/eu.kiwinetwork.Hotspot.conf` | who may call it: root and the admin group |
| `/usr/local/libexec/kiwi-hotspot/hev-socks5-tunnel` | the tunnel program |

The *admin group* is the first of `wheel`, `sudo` and `admin` that exists on
the machine. Its members start and stop the hotspot without a password.

While a hotspot is up, the root service also keeps
`/etc/NetworkManager/system-connections/kiwi-hotspot.nmconnection` and the
folder `/run/kiwi-hotspot`. Both are removed when the hotspot stops.

## The tunnel program

The tunnel program is
[hev-socks5-tunnel](https://github.com/heiher/hev-socks5-tunnel) 2.20.0. No
distribution ships it, so the installer downloads the binary from its
GitHub release page over HTTPS. It installs the file only if its SHA-256 is
the one written in
[`data/tunnel.sha256`](https://github.com/derlocke-ng/kiwi-hotspot/blob/main/data/tunnel.sha256).
If the checksum differs, nothing is installed and the installer stops with
an error.

## Uninstall

```bash
kiwi uninstall kiwi-hotspot
```

The root part stops a running hotspot first, then removes its firewall
table, the service, the D-Bus policy and the tunnel program. It does so also
when the service itself is damaged or missing. If the access point does not go
down, nothing is removed and you can run the uninstall again. The user part
keeps `~/.config/kiwi-hotspot` unless you pass `--purge`. kiwi-proxy and its
exits are not touched.
