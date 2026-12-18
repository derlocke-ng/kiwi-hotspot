#!/usr/bin/env bash
# tests/tunnel.sh — the path a hotspot client takes, with the daemon's own
# firewall rules and tunnel config, in two throwaway containers:
#
#   phone ── network ── router: nftables + tunnel program ── a SOCKS5 server
#
# It checks that the phone resolves names and loads pages only through the
# SOCKS5 server (which is asked for the NAMES, so an exit's blocklists and
# .onion work), and that it gets nothing once the tunnel stops. No Wi-Fi and
# nothing on this machine's network is touched.
#
#   bash tests/tunnel.sh            needs podman (or docker: ENGINE=docker) and the network
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
ENGINE="${ENGINE:-podman}"
# The router sets sysctls as the daemon does; /proc/sys is read-only by default,
# and Docker's AppArmor profile (Ubuntu) refuses writes there as well.
case "$(basename "$ENGINE")" in
    docker) WRITABLE_SYSCTLS=(--security-opt systempaths=unconfined --security-opt apparmor=unconfined) ;;
    *) WRITABLE_SYSCTLS=(--security-opt unmask=/proc/sys) ;;
esac
IMAGE="${IMAGE:-registry.fedoraproject.org/fedora:latest}"
OUT="$(mktemp -d)"; chmod 777 "$OUT"
NET=kiwi-hotspot-test
cleanup() { "$ENGINE" rm -f kh-router kh-phone >/dev/null 2>&1; "$ENGINE" network rm -f "$NET" >/dev/null 2>&1; rm -rf "$OUT"; }
trap cleanup EXIT
cleanup 2>/dev/null; OUT="$(mktemp -d)"; chmod 777 "$OUT"

fails=0
check() { if [[ $2 == "$3" ]]; then printf 'ok   %s (%s)\n' "$1" "$2"; else printf 'FAIL %s: wanted %s, got %s\n' "$1" "$3" "$2"; fails=$((fails+1)); fi; }

"$ENGINE" network create --subnet 10.89.77.0/24 "$NET" >/dev/null || exit 1
"$ENGINE" run -d --rm --name kh-router --network "$NET" --ip 10.89.77.2 \
    --cap-add NET_ADMIN --device /dev/net/tun:/dev/net/tun:rwm --security-opt label=disable \
    --sysctl net.ipv4.ip_forward=0 --sysctl net.ipv4.conf.all.rp_filter=0 --sysctl net.ipv4.conf.default.rp_filter=2 \
    "${WRITABLE_SYSCTLS[@]}" \
    -v "$PWD":/src:ro -v "$OUT":/out "$IMAGE" bash /src/tests/tunnel/router.sh >/dev/null || exit 1
phone="$("$ENGINE" run --rm --name kh-phone --network "$NET" --ip 10.89.77.50 --cap-add NET_ADMIN \
    --security-opt label=disable -e ROUTER=10.89.77.2 -v "$PWD":/src:ro -v "$OUT":/out "$IMAGE" bash /src/tests/tunnel/phone.sh 2>&1)"
get() { sed -n "s/^$1=//p" <<<"$phone" | head -1; }

# hev-socks5-tunnel 2.20.0 and 2.21.0 do not start on processors whose
# signal frames are larger than its signal stack (Intel with AMX: the kernel
# says AT_MINSIGSTKSZ 11952). It exits with 254 before it opens anything.
# Nothing here can be tested on such a machine; say so instead of failing.
minsig="$(sed -n 2p "$OUT/cpu.txt" 2>/dev/null)"
if [[ "$(cat "$OUT/tunnel-exit" 2>/dev/null)" == 254 && ${minsig:-0} -gt 8192 ]]; then
    echo "SKIPPED: the tunnel program does not start on this processor ($(sed -n 1p "$OUT/cpu.txt"), AT_MINSIGSTKSZ $minsig)"
    [[ -n ${GITHUB_ACTIONS:-} ]] && echo "::warning::tunnel test skipped: hev-socks5-tunnel does not start on this runner's processor"
    exit 0
fi
check "the daemon's ruleset loads" "$(cat "$OUT/router.txt" 2>/dev/null)" "rules=0"
[[ -s $OUT/nft.err ]] && cat "$OUT/nft.err"
dns="$(get dns)"
check "a name asked of any DNS server is answered by the tunnel" "${dns%%.*}" "100"
check "http through the tunnel" "$(get http)" "200"
check "https through the tunnel" "$(get https)" "200"
check "a bare address through the tunnel" "$(get ip)" "301"
check "the machine itself is closed to clients" "$(get router_ssh)" "closed"
check "the exit is asked for names, not addresses" "$(grep -c 'atyp=3 example.com:443' "$OUT/socks.log")" "1"
check "nothing went around the SOCKS5 server" "$(grep -c 'SOCKS cmd=1' "$OUT/socks.log")" "3"
check "with the tunnel stopped, the phone gets nothing" "$(get after_stop)" "000"

echo
if (( fails )); then
    echo "$fails failed"; echo "$phone"
    for f in diag.txt hev.log socks.log; do echo "── $f"; cat "$OUT/$f" 2>/dev/null; done
    exit 1
fi
echo "all passed"
