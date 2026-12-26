#!/bin/bash
# Video decoding firmware for the GeForce GT 710 (GK208B, nv106) with nouveau.
# Extracted from Nvidia's 325.15 driver with envytools' extract_firmware.py.
#   sudo bash install.sh           install
#   sudo bash install.sh --remove  take these files away again
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST=/usr/lib/firmware/nouveau
[ "$(id -u)" = 0 ] || { echo "Run it with sudo."; exit 1; }
(cd "$HERE/files" && sha256sum --quiet -c ../SHA256SUMS)
if [ "${1:-}" = --remove ]; then
  for f in "$HERE"/files/*; do
    if cmp -s "$f" "$DEST/$(basename "$f")"; then unlink "$DEST/$(basename "$f")"; fi
  done
  echo "Removed. Restart the PC."
  exit
fi
mkdir -p "$DEST"
for f in "$HERE"/files/*; do
  to="$DEST/$(basename "$f")"
  if [ -e "$to" ] && ! cmp -s "$f" "$to"; then echo "! $to exists and differs: left alone"; continue; fi
  install -m 644 "$f" "$to"
done
ls -l "$DEST"
