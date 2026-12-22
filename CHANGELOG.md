# Changelog

## 0.3.2 — 2026-12-22

- New screenshots for Kiwi Apps, from the current window.

## 0.3.1 — 2026-12-22

- **The window shows the network as it runs:** while it starts, its fields can no
  longer be changed, and once it is on, Name shows the running network's name.
- A hotspot service that does not answer shows as Unavailable, not Off.

## 0.3.0 — 2026-12-20

- **Only the hotspot gets through the port it borrows.** Other users of the computer
  could use it as well. kiwi-proxy 0.33 lends it with a password made for the
  session. An exit with an open port of its own is used as you set it up.
- **An uninstall with parts of the service missing still takes the access point down
  first.** It removed the firewall at once and left the access point up. If the
  access point does not go down, nothing is removed.
- **A routing rule that only looks like the hotspot's is left alone.** The start
  names it, with the command that removes it.
- `--password` without a value asks for the password. One written in the command
  still works, with a note that other users can see it in the process list.


## 0.2.1 — 2026-12-18

- **Devices get internet on computers that don't forward by themselves**
  (`net.ipv4.ip_forward` is 0). NetworkManager 1.54 and later switches
  forwarding on for the access point only, so every reply from the tunnel was
  dropped: devices joined, and nothing loaded. The service now switches it on
  for its own tunnel device. Computers that forward anyway, as with libvirt or
  Docker, were not affected.

## 0.2.0 — 2026-12-18

- **Isolate guests:** `start --isolate-guests`, or the switch in the window.
  Devices on the hotspot then can't reach each other (no shared printers,
  casting or file sharing between them). The Wi-Fi driver does it; a few
  drivers ignore it. A root part from 0.1.6 still works with this client as
  long as isolation is off.
- The kit is 0.1.6 (kiwi-template); `tools/kit-check.sh` now points to
  kiwi-template, and `tools/check-version.sh` also compares the README's
  "Latest release" line. Workflow actions are pinned to commit SHAs.

- A refresh that ends after the window closed does nothing.

- **A hotspot borrows the exit's port and gives it back.** With kiwi-proxy
  0.30, start borrows the exit's SOCKS5 on 127.0.0.1 for the session
  (`kiwi-proxy acquire`) instead of saving a host port in the exit and holding
  it up; stop, a failed start and the next run after a crash give it back once
  the access point is confirmed down. An exit in use is refused, never
  restarted under its users. Start, stop and rollback are one code path for
  the command and the window. A lost reply from the root part is settled by
  asking it.
- **Status says when the exit is not answering** while the access point is on.
  The window follows the root part's Changed signal and polls every 20 s
  instead of every 5.
- **Stop undoes exactly what start did.** The root service records each change
  before it makes it (its connection's UUID, its rule and route, its firewall,
  the tunnel, the radio, any setting and its value before) and a stop, a failed
  start or a restarted service undo that record. It no longer deletes every
  rule at preference 177 or flushes table 177, and refuses to start, changing
  nothing, when another program uses them.
- **Protection stays until the access point is down.** If NetworkManager does
  not confirm it, Stop fails and can be tried again; the firewall stays. The
  uninstall stops there too instead of removing the service.
- **The reverse-path filter is left alone** unless it is strict, which breaks
  the tunnel; then it is set to loose and put back on stop.
- **Made passwords are 20 random characters** from 32 that are easy to type on
  a phone, in groups of five (100 bits), instead of three words from a list of
  twelve and a number. `--password-stdin` with nothing on stdin is refused.
  A reopened window no longer shows a new suggestion as if it were the running
  network's password.

## 0.1.6 — 2026-12-09

- **Its own icon.** Kiwi Hotspot has an icon of its own in
  [kiwi-icons](https://github.com/derlocke-ng/kiwi-icons): Wi-Fi arcs on a
  rose kiwi. Until now it used the network glyph in green. The Flat and
  Night styles in Preferences use the same glyph and colour. If you chose
  another colour or your own file, that stays.
- The shared kit is 0.1.5, which has the hotspot glyph.

## 0.1.5 — 2026-12-09

- **An exit that is already up gets its port.** A hotspot reaches the exit on
  a port of this computer, which kiwi-proxy only opens when it starts the
  exit. For an exit that something else had started without that port (a
  browser in kiwi-fox), the hotspot saved the port and went on: the access
  point came up, devices joined, and nothing loaded. Now `kiwi-proxy up` is
  asked every time. It leaves an exit alone that has the port, starts one
  again that nobody uses, and refuses one that is in use; the hotspot then
  says so and names the command that restarts it for everyone
  (`kiwi-proxy up --replace NAME`).
- **The window keeps up with Kiwi Proxy.** It read the exits once, when it
  opened, so an exit started afterwards stayed "down" in the window. It now
  reads them again every 5 seconds, with the hotspot's state.
- **A note for kiwi-killswitch.** An armed kiwi-killswitch dropped the
  hotspot's DHCP, so devices joined and got no address. The root service now
  writes `/run/kiwi-hotspot/firewall.json` while a hotspot runs, and
  kiwi-killswitch 0.3.1 lets that hotspot through. Security says what is
  opened.
- **The port is checked before the access point starts.** If nothing answers
  on it, the hotspot does not start and says which port.

## 0.1.4 — 2026-12-09

- **Tested on real hardware, and in the Kiwi catalog.** A hotspot on one
  computer with one Wi-Fi card: a phone joined and loaded pages through the
  exit, and Wi-Fi switched off again when the hotspot stopped. The README
  and Security say what is tested. No change to the program.

## 0.1.3 — 2026-12-09

The first two faults found on a real machine.

- **The hotspot starts when Wi-Fi is switched off.** With Wi-Fi off, the
  start failed with NetworkManager's "No suitable device found … device eno1
  not available", which names a network card that has nothing to do with it.
  The root service now switches Wi-Fi on for the hotspot and off again when
  the hotspot stops. If the card does not come on (a hardware switch, flight
  mode), the error says that.
- **The window keeps the exit and the device you chose.** After a start that
  failed, the window put the first exit of the list back. Your choice is now
  remembered from the moment you make it.

## 0.1.2 — 2026-12-09

- **The window lets you choose the Wi-Fi device.** With more than one Wi-Fi
  card, **Wi-Fi Device** under Network lists the ones that can be an access
  point, and the window remembers your choice. Until now only the command
  had this, as `--device`. If no device can be an access point, the row says
  so and **Start** is off.

## 0.1.1 — 2026-12-09

- **Installing the root part no longer offers to install packages that are
  already there.** The manifest listed kiwi-proxy as a dependency. kiwi checks
  that list for the root part too, root does not see kiwi-proxy in your
  `~/.local/bin`, and so kiwi reported it missing and offered the whole
  package list (on Fedora Atomic with a reboot). kiwi-proxy is no longer in
  the list. kiwi does not install it with kiwi-hotspot any more; the command
  and the window say `kiwi install kiwi-proxy` when it is missing.

## 0.1.0 — 2026-12-09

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
