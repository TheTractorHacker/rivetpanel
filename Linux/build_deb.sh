#!/bin/bash
# Build rivetpanel_<version>_amd64.deb from a built binary:  ./build_deb.sh [binary] [output dir]
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
BIN="${1:-dist/RivetPanel}"; OUT="${2:-dist}"
[ -f "$BIN" ] || { echo "no binary at $BIN (run pyinstaller first)" >&2; exit 1; }
VERSION="$(sed -n 's/^VERSION *= *"\([0-9.]*\)".*/\1/p' ../common/core.py)"
[ -n "$VERSION" ] || { echo "VERSION not found in common/core.py" >&2; exit 1; }
ROOT="$(mktemp -d)"; trap 'rm -rf "$ROOT"' EXIT
chmod 755 "$ROOT"
install -D -m 755 "$BIN" "$ROOT/opt/rivetpanel/RivetPanel"
install -D -m 644 assets/icon.png "$ROOT/opt/rivetpanel/assets/icon.png"
install -D -m 644 rivetpanel.desktop "$ROOT/etc/xdg/autostart/rivetpanel.desktop"
install -D -m 644 rivetpanel.desktop "$ROOT/usr/share/applications/rivetpanel.desktop"
install -D -m 755 deb/rivetpanel-setup "$ROOT/usr/sbin/rivetpanel-setup"
for s in postinst prerm postrm; do install -D -m 755 "deb/$s" "$ROOT/DEBIAN/$s"; done
echo /etc/xdg/autostart/rivetpanel.desktop > "$ROOT/DEBIAN/conffiles"
cat > "$ROOT/DEBIAN/control" <<EOF
Package: rivetpanel
Version: $VERSION
Section: utils
Priority: optional
Architecture: amd64
Maintainer: Foley IT <noreply@github.com>
Installed-Size: $(du -sk "$ROOT" | cut -f1)
Depends: libc6 (>= 2.35), passwd, procps, libx11-6, libxext6, libxrender1, libxss1, libxft2, libfontconfig1
Recommends: scrot | maim | grim, libnotify-bin
Homepage: https://github.com/TheTractorHacker/rivetpanel
Description: tray app for RivetIT and RivetMSP support tickets and live chat
 Lets people open a support ticket, with an optional screenshot, and chat
 with their technician from the system tray.
EOF
mkdir -p "$OUT"
dpkg-deb --root-owner-group --build "$ROOT" "$OUT/rivetpanel_${VERSION}_amd64.deb"
