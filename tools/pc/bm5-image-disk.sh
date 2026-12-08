#!/bin/bash
# One-time root steps for the BeoMaster 5 VM capture:
#   1. install QEMU (+ tshark for decoding captures)
#   2. let your user use /dev/kvm (only works once VT-x is enabled in the BIOS)
#   3. find the newly attached BeoMaster 5 disk, set it read-only, and copy it
#      to ~/bm5/bm5-hdd.img (the disk itself is never mounted or written)
#      or, with --direct, skip the copy and just let your user read the disk so
#      the VM can boot straight from it (writes go to an overlay file)
# Run:  sudo ~/beosound5c/tools/pc/bm5-image-disk.sh [--direct]
set -eu
DIRECT=0; [ "${1:-}" = --direct ] && DIRECT=1
[ "$(id -u)" = 0 ] || { echo "Run with sudo." >&2; exit 1; }
USER_NAME="${SUDO_USER:?run via sudo from your normal account}"
HOME_DIR="$(getent passwd "$USER_NAME" | cut -d: -f6)"
OUT_DIR="$HOME_DIR/bm5"; OUT="$OUT_DIR/bm5-hdd.img"

echo "== Installing QEMU and tshark"
DEBIAN_FRONTEND=noninteractive apt-get install -y qemu-system-x86 qemu-utils tshark >/dev/null
echo "   done"

echo "== KVM access"
usermod -aG kvm "$USER_NAME"
if [ -e /dev/kvm ]; then
  setfacl -m "u:$USER_NAME:rw" /dev/kvm && echo "   /dev/kvm usable by $USER_NAME"
else
  echo "   /dev/kvm missing: VT-x is still off in the BIOS (the VM will run slowly until it's on)"
fi

echo "== Finding the BeoMaster 5 disk"
ROOT_DISK="$(lsblk -no PKNAME "$(findmnt -no SOURCE /)")"
mapfile -t CANDS < <(lsblk -dn -o NAME,TYPE | awk '$2=="disk"{print $1}' | grep -v -x "$ROOT_DISK" || true)
if [ "${#CANDS[@]}" -ne 1 ]; then
  echo "Expected exactly one extra disk, found ${#CANDS[@]}:" >&2
  lsblk -d -o NAME,SIZE,MODEL,TRAN >&2
  exit 1
fi
DEV="/dev/${CANDS[0]}"
lsblk -o NAME,SIZE,FSTYPE,LABEL,MODEL,TRAN "$DEV"
if lsblk -no MOUNTPOINTS "$DEV" | grep -q .; then
  echo "Some of $DEV is mounted (the desktop may have auto-mounted it). Unmount it in Files first." >&2
  exit 1
fi
if [ "$DIRECT" = 1 ]; then
  read -r -p "Use $DEV directly (set read-only, readable by $USER_NAME)? [y/N] " ans
  [ "$ans" = y ] || [ "$ans" = Y ] || { echo "Aborted."; exit 1; }
  blockdev --setro "$DEV"
  for p in "$DEV" $(lsblk -lno NAME "$DEV" | tail -n +2 | sed 's|^|/dev/|'); do blockdev --setro "$p"; done
  setfacl -m "u:$USER_NAME:r" "$DEV"
  echo "== Done: boot it with  tools/pc/bm5-vm.sh $DEV --bs5"
  echo "   (read-only until the disk is unplugged or the PC reboots)"
  exit 0
fi
read -r -p "Copy $DEV (read-only) to $OUT ? [y/N] " ans
[ "$ans" = y ] || [ "$ans" = Y ] || { echo "Aborted."; exit 1; }

blockdev --setro "$DEV"
mkdir -p "$OUT_DIR"; chown "$USER_NAME:" "$OUT_DIR"
dd if="$DEV" of="$OUT" bs=4M status=progress conv=noerror,sync
chown "$USER_NAME:" "$OUT"
sync
echo "== Done: $OUT ($(du -h "$OUT" | cut -f1)). You can unplug the old disk."
