#!/bin/bash
# Makes the PC drive the BS5 screen: the steps of docs/ubuntu-pc.md,
# "2. The BS5 screen" (EDID file, boot options, initramfs). Intel graphics,
# passive DP++ to HDMI adapter, connector HDMI-A-1. Safe to run again.
#   sudo tools/pc/setup-bs5-display.sh    then reboot
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }

# 1. EDID: 1024x768 at 60 Hz, VESA timing, as the Pi uses
mkdir -p /lib/firmware/edid
echo '00ffffffffffff0009f301050100000001240104801e1778020000000000
000000000000080001010101010101010101010101010101641900404100
263018883600000000000018000000fc0042656f536f756e6420350a2020
000000fd00324b1e3c110000000000000000000000ff00425335432d3030
30310a202020004d' | xxd -r -p > /lib/firmware/edid/beosound5.bin
[ "$(stat -c%s /lib/firmware/edid/beosound5.bin)" = 128 ] || { echo "EDID wrong size"; exit 1; }
echo "EDID written"

# 2. Boot options (no resolution in video=: see the doc)
OPTS='video=HDMI-A-1:D drm.edid_firmware=HDMI-A-1:edid/beosound5.bin'
if ! grep -q 'drm.edid_firmware=HDMI-A-1' /etc/default/grub; then
  cp /etc/default/grub /etc/default/grub.bak-bs5
  sed -i -E "s|^(GRUB_CMDLINE_LINUX_DEFAULT=\"[^\"]*)\"|\1 $OPTS\"|" /etc/default/grub
  echo "boot options added (old file: /etc/default/grub.bak-bs5)"
fi
grep '^GRUB_CMDLINE_LINUX_DEFAULT' /etc/default/grub

# 3. EDID and i915 in the initramfs (dracut, Ubuntu 26.04)
cat > /etc/dracut.conf.d/beosound5c-edid.conf <<'EOF'
install_items+=" /lib/firmware/edid/beosound5.bin "
force_drivers+=" i915 "
EOF

update-grub
dracut --force
if lsinitrd "/boot/initrd.img-$(uname -r)" 2>/dev/null | grep -q 'edid/beosound5.bin'; then
  echo "EDID is in the initramfs"
else
  echo "! EDID not found in the initramfs"
fi
echo "Done. Reboot, then: cat /sys/class/drm/card*-HDMI-A-1/status   (should say connected)"
