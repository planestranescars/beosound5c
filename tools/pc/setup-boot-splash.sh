#!/bin/bash
# Replaces Ubuntu's boot splash with the one in plymouth/. Safe to run again.
#   sudo tools/pc/setup-boot-splash.sh           install, then reboot
#   sudo tools/pc/setup-boot-splash.sh --undo    back to Ubuntu's
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
SRC="$(cd "$(dirname "$0")/../../plymouth" && pwd)"
DIR=/usr/share/plymouth/themes/beosound5c
LINK=/usr/share/plymouth/themes/default.plymouth

if [ "${1:-}" = --undo ]; then
  update-alternatives --remove default.plymouth "$DIR/beosound5c.plymouth"
  rm -rf "$DIR"
else
  install -d "$DIR"
  install -m 644 "$SRC"/beosound5c.plymouth "$SRC"/beosound5c.script "$SRC"/splashscreen.png "$DIR/"
  update-alternatives --install "$LINK" default.plymouth "$DIR/beosound5c.plymouth" 200
  update-alternatives --set default.plymouth "$DIR/beosound5c.plymouth"
fi

# The splash starts from the initramfs, so every installed kernel's needs it
update-initramfs -u -k all

[ "${1:-}" = --undo ] && { echo "Ubuntu's splash is back."; exit 0; }
for k in /boot/initrd.img-*; do
  case "$k" in *.old|*.bak|*.dpkg-*) continue ;; esac
  files="$(lsinitrd "$k")"
  for f in themes/beosound5c/splashscreen.png plymouth/script.so; do
    grep -q "$f" <<<"$files" || { echo "! $f is missing from $k"; exit 1; }
  done
  echo "in $k"
done
echo "Done. Reboot to see it."
