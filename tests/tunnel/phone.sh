#!/bin/bash
# The phone of tests/tunnel.sh: its only route and its DNS are the router.
set -u
dnf -y -q install iproute curl bind-utils >/dev/null 2>&1
while [ ! -e /out/ready ]; do sleep 0.5; done
ip route replace default via "$ROUTER"
echo "dns=$(dig +short +time=5 +tries=1 example.com @9.9.9.9 | head -1)"
echo "nameserver 9.9.9.9" > /etc/resolv.conf
echo "http=$(curl -s -m 25 -o /dev/null -w '%{http_code}' http://example.com/)"
echo "https=$(curl -s -m 25 -o /dev/null -w '%{http_code}' https://example.com/)"
echo "ip=$(curl -s -m 15 -o /dev/null -w '%{http_code}' http://1.1.1.1/)"
echo "router_ssh=$(timeout 4 bash -c "exec 3<>/dev/tcp/$ROUTER/22" 2>/dev/null && echo open || echo closed)"
touch /out/stop-tunnel
while [ ! -e /out/tunnel-stopped ]; do sleep 0.5; done
sleep 1
echo "after_stop=$(curl -s -m 8 -o /dev/null -w '%{http_code}' http://1.1.1.1/)"
