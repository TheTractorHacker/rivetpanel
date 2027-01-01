#!/bin/bash
# RivetPanel - RMM install/upgrade for Linux (run as root by the RivetIT / RivetMSP RMM or any RMM).
#
#   install_rivetpanel_linux.sh <https base url> [rvtp1 enrollment token] [version|latest] [sha256]
#
# One-line install by hand (asks for the token, so it stays out of `ps` and the shell history):
#   curl -fsSLO https://github.com/TheTractorHacker/rivetpanel/releases/latest/download/install_rivetpanel_linux.sh
#   sudo bash install_rivetpanel_linux.sh https://your.server
# RMMs can pass "" as the token and set RIVETPANEL_ENROLLMENT_TOKEN instead.
#
# On Debian/Ubuntu (amd64) installs the release's .deb with apt when checksums.txt lists one; otherwise, or when a sha256 is
# pinned, uses the tarball and its install.sh. Every download is checked against checksums.txt (or the pin). The token is passed through the environment, never the process list or the log.
# Exit codes: 0 ok, 2 bad input, 3 download failed, 4 integrity check failed, 5 installer failed.
set -euo pipefail

BASE_URL="${1:-}"; TOKEN="${2:-${RIVETPANEL_ENROLLMENT_TOKEN:-}}"; VERSION="${3:-latest}"; PIN="${4:-}"
REPO="TheTractorHacker/rivetpanel"
fail() { echo "ERROR: $2" >&2; exit "$1"; }

[ "$(id -u)" -eq 0 ] || fail 2 "must run as root"
[[ "$BASE_URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?(/.*)?$ ]] || fail 2 "base url must be https"
if [ -z "$TOKEN" ]; then { read -rsp "Enrollment token: " TOKEN </dev/tty; echo >/dev/tty; } 2>/dev/null || TOKEN=""; fi
[[ "$TOKEN" =~ ^rvtp1\.[A-Za-z0-9_.-]+$ ]] || fail 2 "enrollment token does not look like an rvtp1.* token"
[[ "$VERSION" == latest || "$VERSION" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail 2 "version must be 'latest' or like v2.2.0"
[[ -z "$PIN" || "$PIN" =~ ^[A-Fa-f0-9]{64}$ ]] || fail 2 "sha256 must be 64 hex characters"

if [ "$VERSION" = latest ]; then URL="https://github.com/$REPO/releases/latest/download"; else URL="https://github.com/$REPO/releases/download/$VERSION"; fi
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
fetch() { curl --proto '=https' --tlsv1.2 -fsSL --retry 3 -o "$2" "$1"; }

# The .deb path: only when nothing is pinned (a pin names the tarball) and the release lists a package.
if [ -z "$PIN" ] && command -v apt-get >/dev/null 2>&1 && [ "$(dpkg --print-architecture 2>/dev/null)" = amd64 ] \
   && fetch "$URL/checksums.txt" "$WORK/checksums.txt"; then
    DEB="$(awk '$2 ~ /^rivetpanel_[0-9.]+_amd64\.deb$/ {print $2; exit}' "$WORK/checksums.txt")"
    if [ -n "$DEB" ]; then
        fetch "$URL/$DEB" "$WORK/$DEB" || fail 3 "download failed"
        WANT="$(awk -v n="$DEB" '$2==n{print tolower($1)}' "$WORK/checksums.txt")"
        [ "$(sha256sum "$WORK/$DEB" | cut -d' ' -f1)" = "$WANT" ] || fail 4 "SHA-256 mismatch on $DEB; not installing"
        echo "SHA-256 verified: $WANT"
        chmod 755 "$WORK"   # apt reads the file as its own unprivileged user
        # Keep a locally edited autostart file (e.g. autostart switched off, or a tarball install) instead of stopping at a prompt.
        apt_deb() { DEBIAN_FRONTEND=noninteractive apt-get install -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold "$WORK/$DEB"; }
        apt_deb || { apt-get update -qq && apt_deb; } || fail 5 "apt failed"
        RIVETPANEL_ENROLLMENT_TOKEN="$TOKEN" rivetpanel-setup "$BASE_URL" || fail 5 "setup failed"
        echo "RivetPanel deployment complete."
        exit 0
    fi
fi

fetch "$URL/rivetpanel-linux.tar.gz" "$WORK/pkg.tar.gz" || fail 3 "download failed"
ACTUAL="$(sha256sum "$WORK/pkg.tar.gz" | cut -d' ' -f1)"
if [ -n "$PIN" ]; then WANT="$(printf %s "$PIN" | tr A-F a-f)"; else
    fetch "$URL/checksums.txt" "$WORK/checksums.txt" || fail 4 "checksums.txt is not published for this release; pass a sha256 to pin it"
    WANT="$(awk '$2=="rivetpanel-linux.tar.gz"{print tolower($1)}' "$WORK/checksums.txt")"
    [ -n "$WANT" ] || fail 4 "rivetpanel-linux.tar.gz is not listed in checksums.txt"
fi
[ "$ACTUAL" = "$WANT" ] || fail 4 "SHA-256 mismatch (expected $WANT, got $ACTUAL); not installing"
echo "SHA-256 verified: $ACTUAL"

mkdir "$WORK/x"
# Refuse archives that try to escape the directory (absolute paths, ..) before extracting.
if tar -tzf "$WORK/pkg.tar.gz" | grep -Eq '(^/|(^|/)\.\.(/|$))'; then fail 4 "archive contains unsafe paths"; fi
tar -xzf "$WORK/pkg.tar.gz" -C "$WORK/x" --no-same-owner
INSTALLER="$(find "$WORK/x" -maxdepth 2 -name install.sh -type f | head -n1)"
[ -n "$INSTALLER" ] || fail 5 "install.sh not found in the package"
RIVETPANEL_ENROLLMENT_TOKEN="$TOKEN" bash "$INSTALLER" "$BASE_URL" || fail 5 "installer failed"
echo "RivetPanel deployment complete."
