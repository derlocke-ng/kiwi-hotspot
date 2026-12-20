#!/usr/bin/env bash
# install.sh — kiwi-hotspot, installed by `kiwi` (see kiwi.manifest)
#
# Two parts, like kiwi-killswitch:
#   user    the command and the window, in ~/.local
#   system  kiwi-hotspotd (root): the access point, the firewall and the tunnel;
#           its D-Bus policy and systemd unit; the tunnel program
#
#   KIWI_SCOPE  user|system   KIWI_PREFIX  ~/.local (user)
#   KIWI_ACTION install|update|uninstall
#   KIWI_GUI    0 on a headless machine
#   KIWI_PURGE  1 only when the user asked for --purge
set -euo pipefail

KIWI_SCOPE="${KIWI_SCOPE:-user}"
KIWI_PREFIX="${KIWI_PREFIX:-$HOME/.local}"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP=kiwi-hotspot
PKG=kiwi_hotspot
DESKTOP_ID=eu.kiwinetwork.KiwiHotspot   # the GTK application id: entry and icon carry it
LIBDIR="$KIWI_PREFIX/lib/$APP"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}/$APP"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/$APP"
ICON="$KIWI_PREFIX/share/icons/hicolor/scalable/apps/$DESKTOP_ID.svg"

# ── the root part ─────────────────────────────────────────────────────────
BUS_NAME=eu.kiwinetwork.Hotspot
ROOT=${KIWI_HOTSPOT_ROOT:-}  # for the tests: another folder instead of /
DAEMON=${KIWI_HOTSPOT_DAEMON:-$ROOT/usr/local/sbin/kiwi-hotspotd}
TUNNEL_DIR=$ROOT/usr/local/libexec/kiwi-hotspot
BUS_CONF=$ROOT/etc/dbus-1/system.d/$BUS_NAME.conf
UNIT=$ROOT/etc/systemd/system/kiwi-hotspotd.service
CON_FILE=$ROOT/etc/NetworkManager/system-connections/kiwi-hotspot.nmconnection
RUN_DIR=$ROOT/run/kiwi-hotspot

admin_group() {
    local g
    for g in wheel sudo admin; do
        grep -q "^$g:" /etc/group 2>/dev/null && { echo "$g"; return 0; }
    done
    return 1
}

# The tunnel program is not in the distributions. It is downloaded from its
# release page and installed only if its SHA-256 is the one this repository
# pins (data/tunnel.sha256); anything else is refused, and the old one stays.
install_tunnel() {
    local arch ver sum file url tmp
    arch="$(uname -m)"
    ver="$(sed -n 's/^VERSION=//p' "$SRC/data/tunnel.sha256")"
    read -r _ sum file < <(grep "^$arch " "$SRC/data/tunnel.sha256") || true
    [[ -n ${sum:-} ]] || { echo "install.sh: no tunnel program for $arch (x86_64 and aarch64 only)" >&2; return 1; }
    if [[ -x $TUNNEL_DIR/hev-socks5-tunnel ]] &&
       echo "$sum  $TUNNEL_DIR/hev-socks5-tunnel" | sha256sum -c --status 2>/dev/null; then
        return 0
    fi
    url="https://github.com/heiher/hev-socks5-tunnel/releases/download/$ver/$file"
    tmp="$(mktemp)"
    echo ":: fetching the tunnel program (hev-socks5-tunnel $ver)"
    if ! curl -fsSL --proto '=https' --max-time 120 -o "$tmp" "$url"; then
        rm -f "$tmp"; echo "install.sh: could not download $url" >&2; return 1
    fi
    if ! echo "$sum  $tmp" | sha256sum -c --status; then
        rm -f "$tmp"; echo "install.sh: $file is not the file this release pins (SHA-256 differs) — not installed" >&2; return 1
    fi
    install -Dm755 "$tmp" "$TUNNEL_DIR/hev-socks5-tunnel"; rm -f "$tmp"
}

system_install() {
    [[ $EUID -eq 0 ]] || { echo "install.sh: the system part is installed as root" >&2; exit 1; }
    local grp; grp="$(admin_group)" || { echo "install.sh: no wheel, sudo or admin group here" >&2; exit 1; }
    install_tunnel || exit 1
    install -Dm755 "$SRC/daemon/kiwi-hotspotd" "$DAEMON"
    sed "s/group=\"wheel\"/group=\"$grp\"/" "$SRC/data/dbus/$BUS_NAME.conf" > "$BUS_CONF.tmp"
    chmod 644 "$BUS_CONF.tmp"; mv -f "$BUS_CONF.tmp" "$BUS_CONF"
    install -Dm644 "$SRC/data/systemd/kiwi-hotspotd.service" "$UNIT"
    systemctl daemon-reload 2>/dev/null || true
    systemctl reload dbus 2>/dev/null || systemctl reload dbus-broker 2>/dev/null || true
    # a running hotspot keeps running: its firewall and tunnel are not the daemon's process
    systemctl enable kiwi-hotspotd 2>/dev/null || true
    systemctl restart kiwi-hotspotd 2>/dev/null || echo ":: start it with: systemctl start kiwi-hotspotd"
    echo "installed the root part of $APP (members of '$grp' may run the hotspot)"
}

# Ask the daemon, which undoes exactly what it changed. When it is not there to ask
# (its file or its service is gone), the access point can still be up behind its
# firewall: this release's own copy of the daemon does the same from the record.
hotspot_down() {
    local out
    if [[ -x "$DAEMON" ]]; then
        systemctl start kiwi-hotspotd 2>/dev/null || true
        out="$(gdbus call --system --dest "$BUS_NAME" --object-path /eu/kiwinetwork/Hotspot \
            --method "$BUS_NAME.Stop" 2>&1)" && return 0
        # an answer of the daemon's own: it is there, and the hotspot did not stop
        [[ "$out" == *"$BUS_NAME."@(StillUp|Refused|Failed)* ]] && { echo "$out"; return 1; }
    fi
    systemctl stop kiwi-hotspotd 2>/dev/null || true
    python3 "$SRC/daemon/kiwi-hotspotd" --stop
}

system_uninstall() {
    [[ $EUID -eq 0 ]] || { echo "install.sh: the system part is removed as root" >&2; exit 1; }
    # The hotspot down first: the access point, and only then its firewall. If it does
    # not go down, nothing is removed and the uninstall can be run again.
    if ! out="$(hotspot_down 2>&1)"; then
        echo "install.sh: the hotspot did not stop, so nothing was removed: ${out##*: }" >&2
        echo "install.sh: try 'kiwi-hotspot stop', then uninstall again" >&2
        exit 1
    fi
    systemctl disable --now kiwi-hotspotd 2>/dev/null || true
    rm -f "$DAEMON" "$BUS_CONF" "$UNIT" "$CON_FILE"
    rm -rf "${TUNNEL_DIR:?}" "${RUN_DIR:?}"
    systemctl daemon-reload 2>/dev/null || true
    echo "removed the root part of $APP"
}

if [[ "$KIWI_SCOPE" == system ]]; then
    case "${KIWI_ACTION:-${1:-install}}" in
        install|update) system_install ;;
        uninstall)      system_uninstall ;;
        *) echo "usage: $0 install|update|uninstall" >&2; exit 1 ;;
    esac
    exit 0
fi

refresh_desktop_caches() {
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -qtf "$KIWI_PREFIX/share/icons/hicolor" 2>/dev/null || true
    fi
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q "$KIWI_PREFIX/share/applications" 2>/dev/null || true
    fi
}

# Has the user chosen an icon in Preferences → Appearance? Then an update
# must not put the stock one back (the kit wrote theirs to $ICON).
custom_icon() {
    [[ -f "$CONFIG/settings.json" ]] || return 1
    python3 - "$CONFIG/settings.json" <<'PY'
import json, sys
try:
    s = json.load(open(sys.argv[1]))
except (OSError, ValueError):
    sys.exit(1)
custom = s.get("kit.icon_file") or s.get("kit.icon_color") or s.get("kit.icon_style", "classic") != "classic"
sys.exit(0 if custom else 1)
PY
}

launcher() { # name  python-module
    cat > "$KIWI_PREFIX/bin/$1" <<EOW
#!/usr/bin/env bash
export PYTHONPATH="$LIBDIR\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m $2 "\$@"
EOW
    chmod +x "$KIWI_PREFIX/bin/$1"
}

do_install() {
    mkdir -p "$LIBDIR" "$KIWI_PREFIX/bin"
    rm -rf "${LIBDIR:?}/$PKG" "$LIBDIR/scripts" "$LIBDIR/data"
    cp -r "$SRC/src/$PKG" "$LIBDIR/$PKG"
    # the stock icon, kept for "back to the stock icon" in Preferences
    install -Dm644 "$SRC/data/$DESKTOP_ID.svg" "$LIBDIR/data/$DESKTOP_ID.svg"
    find "$LIBDIR" -name __pycache__ -type d -prune -exec rm -rf {} +

    launcher "$APP" "$PKG"

    if [[ "${KIWI_GUI:-1}" == 1 ]]; then
        launcher "$APP-gui" "$PKG.ui"
        # Entry and icon are named after the GTK application id, so GNOME links
        # the window to them; Exec is the launcher's absolute path, as the app
        # grid may not have ~/.local/bin on its PATH.
        mkdir -p "$KIWI_PREFIX/share/applications"
        sed "s|^Exec=.*|Exec=$KIWI_PREFIX/bin/$APP-gui|" "$SRC/data/$DESKTOP_ID.desktop" \
            > "$KIWI_PREFIX/share/applications/$DESKTOP_ID.desktop"
        if ! custom_icon; then
            install -Dm644 "$SRC/data/$DESKTOP_ID.svg" "$ICON"
        fi
        refresh_desktop_caches
    fi

    echo "installed $APP to $KIWI_PREFIX"
    echo "  $APP start <exit>   the command (kiwi-hotspot exits lists them)"
    echo "  $APP-gui         the window (\"Kiwi Hotspot\" in your app grid)"
}

do_uninstall() {
    rm -f "$KIWI_PREFIX/bin/$APP" "$KIWI_PREFIX/bin/$APP-gui"
    rm -f "$KIWI_PREFIX/share/applications/$DESKTOP_ID.desktop" "$ICON"
    rm -rf "${LIBDIR:?}"
    refresh_desktop_caches
    if [[ "${KIWI_PURGE:-0}" == 1 || "${2:-}" == --purge ]]; then
        echo "purging $DATA and $CONFIG"
        rm -rf "${DATA:?}" "${CONFIG:?}"
    else
        echo "kept $DATA and $CONFIG (pass --purge to remove them)"
    fi
    echo "uninstalled $APP"
}

case "${KIWI_ACTION:-${1:-install}}" in
    install|update) do_install ;;
    uninstall)      do_uninstall "$@" ;;
    *) echo "usage: $0 install|update|uninstall [--purge]" >&2; exit 1 ;;
esac
