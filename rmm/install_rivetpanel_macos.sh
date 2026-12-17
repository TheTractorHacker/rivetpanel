#!/bin/bash
# RivetPanel - RMM install/upgrade for macOS (run as root by the RivetIT / RivetMSP RMM or any RMM).
#
#   install_rivetpanel_macos.sh <https base url> <rvtp1 enrollment token> [version|latest] [sha256]
#
# Downloads the release zip, verifies its SHA-256 against checksums.txt (or the pinned sha256), then runs the bundled
# install.sh. The token is passed through the environment, never the process list or the log.
# Exit codes: 0 ok, 2 bad input, 3 download failed, 4 integrity check failed, 5 installer failed.
set -euo pipefail

BASE_URL="${1:-}"; TOKEN="${2:-}"; VERSION="${3:-latest}"; PIN="${4:-}"
REPO="TheTractorHacker/rivetpanel"
fail() { echo "ERROR: $2" >&2; exit "$1"; }

[ "$(id -u)" -eq 0 ] || fail 2 "must run as root"
[ "$(uname)" = Darwin ] || fail 2 "this script is for macOS"
[[ "$BASE_URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?(/.*)?$ ]] || fail 2 "base url must be https"
[[ "$TOKEN" =~ ^rvtp1\.[A-Za-z0-9_.-]+$ ]] || fail 2 "enrollment token does not look like an rvtp1.* token"
[[ "$VERSION" == latest || "$VERSION" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail 2 "version must be 'latest' or like v2.2.0"
[[ -z "$PIN" || "$PIN" =~ ^[A-Fa-f0-9]{64}$ ]] || fail 2 "sha256 must be 64 hex characters"

if [ "$VERSION" = latest ]; then URL="https://github.com/$REPO/releases/latest/download"; else URL="https://github.com/$REPO/releases/download/$VERSION"; fi
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
fetch() { curl --proto '=https' --tlsv1.2 -fsSL --retry 3 -o "$2" "$1"; }

fetch "$URL/rivetpanel-macos.zip" "$WORK/pkg.zip" || fail 3 "download failed"
ACTUAL="$(shasum -a 256 "$WORK/pkg.zip" | cut -d" " -f1)"
if [ -n "$PIN" ]; then WANT="$(printf %s "$PIN" | tr A-F a-f)"; else
    fetch "$URL/checksums.txt" "$WORK/checksums.txt" || fail 4 "checksums.txt is not published for this release; pass a sha256 to pin it"
    WANT="$(awk '$2=="rivetpanel-macos.zip"{print tolower($1)}' "$WORK/checksums.txt")"
    [ -n "$WANT" ] || fail 4 "rivetpanel-macos.zip is not listed in checksums.txt"
fi
[ "$ACTUAL" = "$WANT" ] || fail 4 "SHA-256 mismatch (expected $WANT, got $ACTUAL); not installing"
echo "SHA-256 verified: $ACTUAL"

mkdir "$WORK/x"
# Refuse archives that try to escape the directory (absolute paths, ..) before extracting.
if unzip -Z1 "$WORK/pkg.zip" | grep -Eq '(^/|(^|/)\.\.(/|$))'; then fail 4 "archive contains unsafe paths"; fi
ditto -x -k "$WORK/pkg.zip" "$WORK/x"
INSTALLER="$(find "$WORK/x" -maxdepth 2 -name install.sh -type f | head -n1)"
[ -n "$INSTALLER" ] || fail 5 "install.sh not found in the package"
RIVETPANEL_ENROLLMENT_TOKEN="$TOKEN" bash "$INSTALLER" "$BASE_URL" || fail 5 "installer failed"
echo "RivetPanel deployment complete."
