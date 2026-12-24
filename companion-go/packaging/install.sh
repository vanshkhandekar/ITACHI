#!/usr/bin/env bash
# ITACHI Companion user-local install (Linux, no root, no terminal
# knowledge beyond running this). Verifies SHA-256 against SHA256SUMS.txt
# next to the binary before installing. Autostart is opt-in (--autostart).
set -eu
cd "$(dirname "$0")"
BIN="itachi-companion-linux-$(uname -m | sed 's/x86_64/amd64/;s/aarch64/arm64/')"
DEST="${ITACHI_INSTALL_DIR:-$HOME/.local/bin}"
[ -f "$BIN" ] || { echo "ERROR: $BIN not found next to install.sh"; exit 1; }
if [ -f SHA256SUMS.txt ]; then
  echo "Verifying checksum..."
  grep " $BIN\$" SHA256SUMS.txt | sha256sum -c - || {
    echo "ERROR: checksum mismatch — file corrupt or tampered, NOT installing"; exit 1; }
else
  echo "WARNING: SHA256SUMS.txt missing — installing without integrity check"
fi
mkdir -p "$DEST"
install -m755 "$BIN" "$DEST/itachi-companion"
echo "Installed: $DEST/itachi-companion"
echo "Next: pair it —  $DEST/itachi-companion --pair"
echo "Then run:        $DEST/itachi-companion"
echo "Autostart (opt-in): $DEST/itachi-companion --autostart enable"
