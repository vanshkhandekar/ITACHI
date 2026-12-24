#!/usr/bin/env bash
# Verify a release directory: SHA256SUMS.txt + manifest.json checksums.
# Usage: verify-release.sh [release-dir]   (default: script dir)
set -eu
DIR="${1:-$(cd "$(dirname "$0")" && pwd)}"
cd "$DIR"
fail=0
if [ -f SHA256SUMS.txt ]; then
  sha256sum -c SHA256SUMS.txt || fail=1
else
  echo "ERROR: SHA256SUMS.txt missing"; fail=1
fi
# Cross-check manifest.json with the companion's own verifier if present.
for bin in itachi-companion-linux-amd64 itachi-companion-linux-arm64; do
  if [ -f "$bin" ] && [ -f manifest.json ]; then
    chmod +x "$bin" 2>/dev/null || true
    "./$bin" --verify-release "$DIR" || fail=1
    break
  fi
done
[ "$fail" -eq 0 ] && echo "RELEASE VERIFIED OK" || { echo "RELEASE VERIFICATION FAILED"; exit 1; }
