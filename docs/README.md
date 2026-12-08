# kiwi-hotspot documentation

kiwi-hotspot makes a Wi-Fi hotspot whose devices reach the Internet only
through one kiwi-proxy exit. Three words to know. An *exit* is a connection
that kiwi-proxy keeps in its own container, for example Tor, a VPN or your
own line with ad-blocking lists. The *root service* is `kiwi-hotspotd`, the
part that runs as root and makes the access point, the firewall and the
tunnel. The *tunnel program* turns the devices' packets into connections to
the exit.

| Page | For | What it covers |
|---|---|---|
| [Install](install.md) | everyone | what you need, what is installed where, uninstall |
| [Using kiwi-hotspot](usage.md) | everyone | the command, the window, exits, states |
| [Security](security.md) | everyone, reviewers | the path of a device's traffic, what is blocked, known gaps |
| [Development](development.md) | contributors | tests, CI, releases |

These pages are also on [kiwi-network.eu](https://kiwi-network.eu/docs/),
where they are pulled from this folder at every release.
