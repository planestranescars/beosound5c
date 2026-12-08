#!/bin/bash
# Boot the original BeoMaster 5 Windows install in QEMU, with the PC2 board
# (and optionally the BS5 controls) passed through over USB, and record every
# USB packet to/from the PC2 into a pcap file for Wireshark.
#
#   tools/pc/bm5-vm.sh <disk image or /dev/sdX> [--bs5] [--no-kvm] [--reset]
#
# The disk image is never written: all changes go to a throwaway overlay
# (~/bm5/overlay.qcow2), so you can always start fresh with --reset.
# Stop run-on-pc.sh first: only one program can own the PC2.
set -eu
IMG="${1:?usage: $0 <disk image> [--bs5] [--no-kvm] [--reset]}"; shift
DIR="$HOME/bm5"; mkdir -p "$DIR"
OVL="$DIR/overlay.qcow2"
PCAP="$DIR/pc2-$(date +%Y%m%d-%H%M%S).pcap"
BS5=0; KVM=1; RESET=0
for a in "$@"; do case "$a" in
  --bs5) BS5=1 ;; --no-kvm) KVM=0 ;; --reset) RESET=1 ;;
  *) echo "unknown option $a" >&2; exit 1 ;; esac; done

if pgrep -f "masterlink.py" >/dev/null; then
  echo "masterlink.py is running (run-on-pc.sh?). Stop it first." >&2; exit 1
fi
lsusb -d 0cd4:0101 >/dev/null || { echo "PC2 (0cd4:0101) not found on USB." >&2; exit 1; }

IMG="$(readlink -f "$IMG")"
if [ -b "$IMG" ]; then
  [ "$(blockdev --getro "$IMG")" = 1 ] || { echo "$IMG is not read-only. Run: sudo tools/pc/bm5-image-disk.sh --direct" >&2; exit 1; }
  [ -r "$IMG" ] || { echo "Can't read $IMG. Run: sudo tools/pc/bm5-image-disk.sh --direct" >&2; exit 1; }
  # A new disk means a new base: never reuse an overlay made for something else
  [ -f "$OVL" ] && [ "$(qemu-img info --output=json "$OVL" | python3 -c 'import json,sys;print(json.load(sys.stdin).get("backing-filename",""))')" != "$IMG" ] && RESET=1
fi
FMT=raw; case "$IMG" in *.qcow2) FMT=qcow2 ;; *.vmdk) FMT=vmdk ;; *.vhd) FMT=vpc ;; esac
if [ "$RESET" = 1 ] || [ ! -f "$OVL" ]; then
  rm -f "$OVL"
  qemu-img create -q -f qcow2 -b "$IMG" -F "$FMT" "$OVL"
  echo "Created fresh overlay $OVL (original image stays untouched)"
fi

ACCEL=(-accel kvm -cpu host)
if [ "$KVM" = 0 ] || [ ! -w /dev/kvm ]; then
  echo "! No KVM (enable VT-x in the BIOS) - running emulated, this will be slow."
  ACCEL=(-accel tcg)
fi

USB=(-usb -device "usb-host,vendorid=0x0cd4,productid=0x0101,pcap=$PCAP")
[ "$BS5" = 1 ] && USB+=(-device "usb-host,vendorid=0x0cd4,productid=0x1112")

echo "Capturing PC2 USB traffic to $PCAP"
# pc (i440FX) + IDE disk: generic hardware that Windows XP boots on without
# extra drivers. No network, so the old install can't phone home.
qemu-system-x86_64 -M pc "${ACCEL[@]}" -m 1024 -smp 1 \
  -drive "file=$OVL,format=qcow2,if=ide" \
  -nic none -vga std -display gtk \
  "${USB[@]}"
echo "VM closed. Capture: $PCAP"
