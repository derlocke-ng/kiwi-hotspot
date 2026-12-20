# Using kiwi-hotspot

A hotspot always goes through exactly one kiwi-proxy exit. You make and
configure exits in kiwi-proxy, as you do for kiwi-fox and kiwi-custodia.
kiwi-hotspot only chooses one and sends the hotspot's devices into it.

## Choose an exit

```bash
kiwi-hotspot exits
```

Each line shows an exit's name, its kind (`Tor`, `direct`, `proxy` or the
name of a kiwi-proxy module), whether it is up, its port on this machine,
and its blocklists.

What the devices get depends only on the exit:

| You want | Use an exit that is |
|---|---|
| ad-blocking on your own line | *direct* in kiwi-proxy, with blocklists such as oisd |
| everything through Tor, with `.onion` sites | a Tor exit |
| everything through a VPN or a proxy | that VPN or proxy exit |

Blocklists and DNS are the exit's settings in kiwi-proxy. kiwi-hotspot has
no blocker of its own.

A hotspot needs the exit's SOCKS5 port on `127.0.0.1` of your computer.
`kiwi-hotspot start` borrows one from kiwi-proxy for as long as the hotspot
runs (`kiwi-proxy acquire`, kiwi-proxy 0.30 or later):

- An exit with a port of its own on `127.0.0.1` and no user name is used as
  it is.
- Any other exit gets a port for the session only. Nothing in the exit's
  settings changes, so nothing reaches a snapshot. A browser or box can use
  the same exit meanwhile. The port asks for a password made for the session
  (kiwi-proxy 0.33), so other users of the computer cannot use it.
- An exit that something already uses (a browser, a box) without such a port
  is refused rather than restarted under it. So is one whose port is set up
  differently on purpose (another address, a user name).

`kiwi-hotspot stop` gives the port back once the access point is down, and
stops the exit only if borrowing started it and nothing else uses it. After a
crash, the next start, status or window gives it back. With a kiwi-proxy older
than 0.30, only an exit with a port of its own can be used; the start says how
to give it one, if you want that.

## Start and stop

```bash
kiwi-hotspot start tor
```

| Option | Meaning | Default |
|---|---|---|
| `--ssid NAME` | the network's name, 1 to 32 bytes | `kiwi-` and the computer's name |
| `--password` | asks for the WPA2 password, 8 to 63 plain characters; `--password TEXT` takes it from the command | a new one is made and printed: 20 random characters in groups of five |
| `--password-stdin` | read the password from standard input; an empty line is refused | |
| `--band bg` or `--band a` | 2.4 GHz or 5 GHz | `bg` |
| `--device NAME` | the Wi-Fi device | the first that can be an access point |
| `--isolate-guests` | devices on the hotspot cannot reach each other | off |

A password written in the command is visible to other users of the computer in
the process list while it runs. `--password` alone and `--password-stdin` avoid
that.
A made password is printed once, after the hotspot is up, and kept nowhere
else.

```bash
kiwi-hotspot stop
```

```bash
kiwi-hotspot status
```

`kiwi-hotspot devices` lists the Wi-Fi devices that can be an access point.

If Wi-Fi is switched off, the root service switches it on for the hotspot
and off again when the hotspot stops. A card behind a hardware switch or in
flight mode cannot be switched on this way; the start then fails and says
so.

The hotspot does not start with the computer. After a restart you start it
again.

### Isolate guests

With `--isolate-guests`, or **Isolate Guests** in the window, each device on
the hotspot still reaches the internet through the exit, but not the other
devices on the hotspot. That keeps guests from seeing each other's shared
folders and services. It also means that printers, casting and file sharing
between devices on the hotspot don't work.

The Wi-Fi driver does the isolating. Most Linux drivers do it; some, mostly
Broadcom's `brcmfmac`, ignore the setting, and the hotspot can't tell. If it
matters, test it: from one device on the hotspot, try to reach another.
`kiwi-hotspot status` shows whether isolation was asked for.

## States

| State | Meaning |
|---|---|
| On | The access point, the tunnel and the firewall are up. The line shows the network, the exit and the number of devices. |
| Off | No hotspot. After a failed start the line also shows the reason. |
| Blocking | The access point is up but the tunnel is not running. Devices are connected and get nothing. |
| NOT PROTECTED | The access point is up without its firewall. The root service never makes this state itself; if you see it, stop the hotspot. |

`kiwi-hotspot status` exits with 0 for On and Off, and with 2 for the other
two.

If the exit itself stops while the tunnel still runs, the state stays On and
the devices get no connections. Check the exit with `kiwi-proxy list`.

## The window

**Kiwi Hotspot** in the app grid shows the state with a **Start** or **Stop**
button, the network's name, password and band, the Wi-Fi device, and the list
of exits. **Wi-Fi Device** lists the cards that can be an access point; with
more than one card you choose here which one becomes the hotspot. The window
remembers the name, the band, the device and the exit, not the password: each time the
window opens it suggests a new one, under **New Password**. While the hotspot runs, the row
says **Password of This Network** when this window started it; otherwise the password is not
known to the window and the row stays empty. The window refreshes every five seconds.

## Troubleshooting

- **"the root part of kiwi-hotspot is not running"**: check
  `systemctl status kiwi-hotspotd`. `journalctl -u kiwi-hotspotd` shows its
  log.
- **"only this machine's admins may run the hotspot"**: your user is not in
  the admin group named in [Install](install.md#what-is-installed-where).
- **No device is listed**: the card or its driver cannot be an access
  point, or NetworkManager does not manage it.
- **"the access point did not go down"**: Stop could not confirm that the
  access point is off, so its firewall stays and clients still get nothing
  but the tunnel. Run `kiwi-hotspot stop` again; `nmcli connection show
  --active` shows whether it is still up. Uninstalling the root part stops
  at this point too, and removes nothing.
- **"routing table 177 is in use" or "preference 177 is in use"**: another
  program uses the routing slots the hotspot needs. Nothing was changed.
- **A device joins but loads nothing**: the exit is down or cannot connect.
  With a Tor exit, apps that need UDP do not work; see
  [Security](security.md#known-gaps).
