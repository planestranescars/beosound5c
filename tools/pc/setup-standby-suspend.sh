#!/bin/bash
# The BS5 power button also suspends this PC, and the BS5 wakes it again.
# Run it as yourself, not with sudo (it asks). Safe to run again.
#   tools/pc/setup-standby-suspend.sh           turn on
#   tools/pc/setup-standby-suspend.sh --undo    turn off
# Then restart run-on-pc.sh.
set -euo pipefail
[ "$(id -u)" != 0 ] || { echo "Run without sudo"; exit 1; }
RULE=/etc/udev/rules.d/99-bs5-wake.rules
CONFIG=/etc/beosound5c/config.json

set_config() {
  python3 - "$CONFIG" "$1" <<'PY'
import json, sys
path, on = sys.argv[1], sys.argv[2] == "on"
with open(path) as f:
    config = json.load(f)
if on:
    config.setdefault("auto_standby", {})["suspend_computer"] = True
else:
    config.get("auto_standby", {}).pop("suspend_computer", None)
text = json.dumps(config, indent=2, ensure_ascii=False) + "\n"
with open(path, "w") as f:
    f.write(text)
PY
}

wake_setting() {   # prints the BS5's USB wake-up setting
  local d
  for d in /sys/bus/usb/devices/*; do
    [ "$(cat "$d/idVendor" 2>/dev/null):$(cat "$d/idProduct" 2>/dev/null)" = 0cd4:1112 ] || continue
    cat "$d/power/wakeup"
  done
}

apply_rule() {
  sudo udevadm control --reload
  sudo udevadm trigger --action=change --settle --subsystem-match=usb --attr-match=idVendor=0cd4
}

if [ "${1:-}" = --undo ]; then
  set_config off
  echo 'ACTION=="add|change", SUBSYSTEM=="usb", ATTR{idVendor}=="0cd4", ATTR{idProduct}=="1112", ATTR{power/wakeup}="disabled"' | sudo tee "$RULE" >/dev/null
  apply_rule
  sudo rm "$RULE"
  sudo udevadm control --reload
  echo "Off. Restart run-on-pc.sh."
  exit 0
fi

# The BS5 wakes the PC. Both it and the PC2 board stay powered while the PC
# runs: if Linux put just the PC2's USB port to sleep, a PC2 that presses the
# power button on a Beo4 key (docs/pc2-firmware.md) would suspend a running PC.
sudo tee "$RULE" >/dev/null <<'RULES'
ACTION=="add|change", SUBSYSTEM=="usb", ATTR{idVendor}=="0cd4", ATTR{idProduct}=="1112", ATTR{power/wakeup}="enabled", ATTR{power/control}="on"
ACTION=="add|change", SUBSYSTEM=="usb", ATTR{idVendor}=="0cd4", ATTR{idProduct}=="0101", ATTR{power/control}="on"
RULES
apply_rule
# Last, so the button never suspends a PC the BS5 can't wake.
if [ "$(wake_setting)" != enabled ]; then
  echo "! The BS5 isn't connected or can't be set to wake this PC. Nothing turned on."
  exit 1
fi
set_config on
echo "On. Restart run-on-pc.sh, then press the BS5 power button."
echo "If the BS5 doesn't wake the PC, its own power button or the keyboard will."
