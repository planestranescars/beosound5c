#!/bin/bash
# Before every suspend (BS5 button, Ubuntu's menu, idle): free memory, or the
# GT 710's driver can fail and hang the PC. VacuumTube is paused, and closed only
# if memory is still short; if that doesn't help the suspend is cancelled.
# Run it as yourself, not with sudo (it asks). Safe to run again; do so after
# changing suspend-prepare.py.
#   tools/pc/setup-suspend-memory.sh           turn on
#   tools/pc/setup-suspend-memory.sh --undo    turn off
# What it did:  journalctl -u bs5-suspend-prepare
set -euo pipefail
[ "$(id -u)" != 0 ] || { echo "Run without sudo"; exit 1; }
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
HELPER=/usr/local/sbin/bs5-suspend-prepare
NAME=bs5-suspend-prepare.service
UNIT=/etc/systemd/system/$NAME

if [ "${1:-}" = --undo ]; then
  [ ! -e "$UNIT" ] || sudo systemctl disable "$NAME"
  sudo rm -f "$UNIT" "$HELPER"
  sudo systemctl daemon-reload
  echo "Off."
  exit 0
fi

# A copy owned by root: root must not run a file that any program of yours can change.
sudo install -o root -g root -m 755 "$HERE/suspend-prepare.py" "$HELPER"
# RequiredBy: if this fails, the suspend is called off. StopWhenUnneeded: it is
# stopped once the PC is awake, or the suspend cancelled, and that runs "after".
sudo tee "$UNIT" >/dev/null <<UNITFILE
[Unit]
Description=Free memory for the graphics card before suspend
DefaultDependencies=no
Before=sleep.target systemd-suspend.service
StopWhenUnneeded=yes

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=$HELPER before $(id -un)
ExecStopPost=$HELPER after $(id -un)
TimeoutStartSec=60

[Install]
RequiredBy=systemd-suspend.service
UNITFILE
sudo systemctl daemon-reload
sudo systemctl enable "$NAME"
echo "On. Now: $("$HELPER" status)"
