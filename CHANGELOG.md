# Changelog

## 0.1.0 — unreleased

The first version. It is experimental: the firewall and the tunnel are
tested in containers, the access point has not been tested with a real
Wi-Fi card.

- **A Wi-Fi hotspot whose devices go through one kiwi-proxy exit.** The exit
  decides everything else, as for kiwi-fox and kiwi-custodia: Tor, a VPN, a
  proxy or your own line, with the exit's blocklists and DNS. kiwi-hotspot
  has no blocker of its own and changes nothing in kiwi-proxy.
- **Names are resolved by the exit.** The tunnel program answers the
  devices' DNS with stand-in addresses and gives the exit the names, so
  blocklists apply and `.onion` names work through a Tor exit.
- **Fail-closed.** An nftables table of its own lets a device's packets go
  to the tunnel and nowhere else. If the tunnel stops, devices get nothing.
  Devices cannot reach services on the computer.
- **A root service, `kiwi-hotspotd`,** makes the access point
  (NetworkManager), the firewall and the tunnel. Members of the admin group
  start and stop the hotspot without a password. The service checks every
  value and accepts only a port on `127.0.0.1` for the exit.
- **The tunnel program,** hev-socks5-tunnel 2.20.0, is downloaded at install
  time and installed only if its SHA-256 matches the pinned one. It runs
  with `CAP_NET_ADMIN` only.
- **A command and a window:** `kiwi-hotspot exits`, `start`, `stop`,
  `status`, `devices`, and **Kiwi Hotspot** in the app grid, built on the
  kit 0.1.4.
