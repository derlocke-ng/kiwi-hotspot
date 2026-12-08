#!/bin/bash
# The hotspot side of tests/tunnel.sh: the daemon's own ruleset and tunnel
# config, in a container that forwards the "phone" container's traffic.
set -u
dnf -y -q install iproute curl python3 nftables procps-ng >/dev/null 2>&1
read -r _ SUM FILE < <(grep "^$(uname -m) " /src/data/tunnel.sha256)
VER="$(sed -n 's/^VERSION=//p' /src/data/tunnel.sha256)"
curl -fsSL -o /hev "https://github.com/heiher/hev-socks5-tunnel/releases/download/$VER/$FILE"
echo "$SUM  /hev" | sha256sum -c --status || { echo "tunnel program: wrong checksum" > /out/router.txt; touch /out/ready; exit 1; }
chmod +x /hev
python3 /src/tests/tunnel/socks.py > /out/socks.log 2>&1 &
AP=$(ip -o -4 addr show | awk '$4 ~ /^10\.89\.77\./ {print $2}')
python3 - "$AP" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("d", "/src/daemon/kiwi-hotspotd")
d = importlib.util.module_from_spec(importlib.util.spec_from_loader("d", loader)); loader.exec_module(d)
cfg = d.clean_config({"ssid": "t", "password": "password1", "socks_port": "1080", "device": sys.argv[1]}, [sys.argv[1]])
open("/hev.yml", "w").write(d.tunnel_config(cfg))
open("/rules.nft", "w").write(d.ruleset(sys.argv[1]))
open("/tun", "w").write(d.TUN)
PY
TUN="$(cat /tun)"
{ grep -m1 "model name" /proc/cpuinfo; LD_SHOW_AUXV=1 /bin/true | grep -i MINSIGSTKSZ; grep -m1 -o "amx[a-z_0-9]*\|avx512f" /proc/cpuinfo | sort -u | tr "\n" " "; echo; } > /out/cpu.txt 2>&1
sed -i 's/log-level: warn/log-level: debug/' /hev.yml   # the test wants to see why, if it fails
/hev /hev.yml > /out/hev.log 2>&1 &
HEV=$!
for _ in $(seq 50); do [ -e "/sys/class/net/$TUN" ] && break; sleep 0.1; done
if [ ! -e "/sys/class/net/$TUN" ]; then
    kill -0 "$HEV" 2>/dev/null || { wait "$HEV"; echo "tunnel program exited with $?" >> /out/hev.log; }
    { ls -l /dev/net/tun /hev; dnf -y -q install strace >/dev/null 2>&1; timeout 5 strace -f /hev /hev.yml 2>&1 | tail -40; } >> /out/hev.log 2>&1
fi
ip link set "$TUN" up
ip route replace default dev "$TUN" table 177
ip rule add iif "$AP" lookup 177 pref 177
nft -f /rules.nft 2> /out/nft.err
echo "rules=$?" > /out/router.txt
touch /out/ready
while [ ! -e /out/stop-tunnel ]; do sleep 0.5; done
# what the router looked like, shown when a check fails
{ ip -br addr; ip rule; ip route show table 177; ip -s link show "$TUN"; pgrep -a hev || echo "tunnel program: not running"
  sysctl net.ipv4.ip_forward net.ipv4.conf.all.rp_filter; nft list ruleset | head -60; } > /out/diag.txt 2>&1
pkill -f '^/hev'
touch /out/tunnel-stopped
sleep 60
