# Security

This page says which path a hotspot device's traffic takes, what stops it
from taking another, what runs as root, and what is not covered.

## The path

```
device ── Wi-Fi ── access point ── tunnel device ── tunnel program ── SOCKS5 on 127.0.0.1 ── the exit
```

1. NetworkManager makes the access point with WPA2 and gives the devices
   addresses in `10.42.77.0/24`. IPv6 is switched off on the access point.
2. A routing rule sends every packet that arrives from the access point to
   the tunnel device `kh-tun`. The rule applies to those packets only. Your
   computer's own traffic is not changed.
3. The tunnel program, hev-socks5-tunnel, turns the packets into SOCKS5
   connections to `127.0.0.1` on the exit's port.
4. DNS questions from the devices, to whichever server they ask, are
   redirected to the tunnel program. It answers with a stand-in address from
   `100.64.0.0/10` and remembers the name. When the device then connects to
   that address, the tunnel program gives the exit the name, not an address.
   So the exit resolves every name itself: its blocklists apply, and
   `.onion` names work through a Tor exit.

## What is blocked

The root service loads one nftables table of its own, `inet kiwi_hotspot`.
Its chains run before those of NetworkManager and firewalld, and a packet
they drop is not accepted later.

- A packet from the access point is forwarded to the tunnel device or
  dropped. It never reaches your computer's own network connection.
- A device cannot reach services on your computer. Only DHCP and the
  answers to DNS are accepted from the access point.
- If the tunnel program stops, the table stays. Devices stay connected to
  the Wi-Fi and get nothing. This is called *fail-closed*.

The start order keeps it so. The firewall table is loaded first, then the
tunnel, then the routing rule, and the access point last. Stopping goes the
other way round, and the firewall table is removed last. If the root
service itself stops or is restarted, the table stays in place.

## With kiwi-killswitch

[kiwi-killswitch](https://github.com/derlocke-ng/kiwi-killswitch), when
armed, drops everything this computer does not send through its VPN. That
includes what a hotspot needs: handing out addresses, and forwarding the
devices' packets to the tunnel device. Devices then join the Wi-Fi and get
no address.

kiwi-killswitch 0.3.1 and later lets a hotspot through. The root service
writes `/run/kiwi-hotspot/firewall.json` before it starts anything, with
the access point's device, the tunnel device and the devices' network, and
removes it when the hotspot stops. kiwi-killswitch reads it and accepts
DHCP on the access point and forwarding between the access point and the
tunnel device. The exit's own traffic is still subject to the kill switch:
if your VPN is down, the exit reaches nothing and the devices get nothing.

With an older kiwi-killswitch, disarm it to use a hotspot.

This is tested in network namespaces, not yet with a real Wi-Fi card.

## What runs as root

`kiwi-hotspotd` runs as root and has the name `eu.kiwinetwork.Hotspot` on
the system bus. It offers four calls: `Start`, `Stop`, `GetStatus` and
`ListDevices`. The D-Bus policy allows them for root and for the members of
the machine's admin group, without a password, and for nobody else.

The service checks every value of `Start`: the network name, the password,
the band, the device (it must be one that NetworkManager reports as able to
be an access point) and the SOCKS5 port. It accepts a port only, never an
address: the tunnel always connects to `127.0.0.1`. A member of the admin
group can therefore point the hotspot at any local port, and at nothing
else.

The Wi-Fi password is written to a NetworkManager connection file that only
root can read. It is not passed on a command line and not kept in the
service's state file.

The service changes only what it records, and undoes exactly that. Before
each change it writes what it is about to do to `/run/kiwi-hotspot/owned.json`
(root only): its NetworkManager connection's UUID, the device, its routing
rule and route, its firewall table, the tunnel unit, whether it switched
Wi-Fi on, and any setting it changed with its value before. A stop, a failed
start and a restarted service undo that record and nothing else: another
program's rule at preference 177 or route in table 177 makes the start refuse
before anything changes. The access point goes down first; its firewall goes
only once NetworkManager confirms the access point is down. When it does not,
the stop fails, the firewall and the record stay, and the stop can be tried
again.

Forwarding is switched on for two devices only, not for the computer:
NetworkManager does it for the access point, the service for its own tunnel
device (`net.ipv4.conf.kh-tun.forwarding`), which is gone after a stop. The
computer's own `net.ipv4.ip_forward` stays as it is.

The kernel uses the larger of `net.ipv4.conf.all.rp_filter` and the tunnel
device's own value. The service sets the device's value to 0, and changes
`all` only when it is strict (1), to loose (2), logged, and put back on stop
unless someone changed it meanwhile.

The tunnel program runs as its own systemd unit,
`kiwi-hotspot-tunnel.service`. It is root with one capability,
`CAP_NET_ADMIN`, a read-only file system, no home directories and no device
except `/dev/net/tun`. The binary comes from its upstream release page and
is installed only when its SHA-256 matches the pinned one; see
[Install](install.md#the-tunnel-program).

kiwi-hotspot changes nothing in kiwi-proxy's saved settings. It borrows a port
for the session with `kiwi-proxy acquire NAME --for kiwi-hotspot` and gives it
back with `kiwi-proxy relinquish`, run as you; the handle is kept in
`~/.local/state/kiwi-hotspot/session.json` (yours only). An exit in use is
never restarted for a hotspot, and a port is given back only once the access
point is confirmed down.

## Known gaps

- **Tested on one machine.** The firewall, the tunnel and the DNS handling
  are tested with two containers on a virtual network at every change. On
  real hardware the hotspot has been tested on one computer with one Wi-Fi
  card and a phone. Other cards and drivers have not been tested.
- **Processors with Intel AMX.** The tunnel program, in versions 2.20.0 and
  2.21.0, does not start on processors with Intel AMX (Xeon server
  processors since 2023). The hotspot does not start there, and the error
  names `kiwi-hotspot-tunnel.service`. CI skips the tunnel test on such
  machines.
- **DNS and other UDP.** DNS works with every exit: the tunnel program
  answers the devices' lookups itself and hands the *names* to the exit, so
  the exit resolves them. Other UDP, for example QUIC and many voice and video
  calls, does not pass. The hotspot reaches the exit through its SOCKS5 port,
  whose forwarder offers TCP connections (CONNECT) only, also for a VPN exit
  that carries UDP for the containers inside it. Browsers fall back from QUIC
  to TCP.
- **An exit's own port is open to local programs.** A port on `127.0.0.1` that
  you gave the exit without a user name can be used by every program and user
  of your computer while it is there. A borrowed port asks for a password
  made for the session, which only the tunnel program has (kiwi-proxy 0.33;
  an older one lends it without).
- **Blocklists work by name.** A device that uses an encrypted DNS service of
  its own gets names past the exit's blocklists. Its traffic still leaves
  through the exit only.
- **Anonymity is not complete with Tor.** The devices' traffic leaves
  through Tor, but apps on a phone still send their identifiers and log in
  to their accounts. A hotspot hides where the traffic comes from, not who
  the app says you are.
- **WPA2 with one shared password.** Everyone who knows the password can
  join. The devices of one hotspot can reach each other unless you start it
  with `--isolate-guests`, which the Wi-Fi driver has to support.
- **The state "NOT PROTECTED"** is reported if the access point is found up
  without the firewall table, for example after someone deleted the table
  by hand. The service reports it and does not repair it.
