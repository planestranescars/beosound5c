#!/bin/bash
# PowerLink volume test: drives the PC2 by hand with masterlink.py's built-in
# audio-test mode and logs every raw USB message from the board (--ml-sniff),
# so the PC2's own volume reports (types 0x03/0x1D) are visible.
# Stop run-on-pc.sh first (only one program can own the PC2), and have
# audio playing into the board's S/PDIF input while this runs.
# Log: ~/.cache/beosound5c/logs/powerlink-test.log
set -u
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
LOG="$HOME/.cache/beosound5c/logs/powerlink-test.log"
mkdir -p "$(dirname "$LOG")"
if pgrep -f "services/masterlink.py|python masterlink.py" >/dev/null; then
  echo "masterlink.py is already running (is run-on-pc.sh still up?). Stop it first." >&2
  exit 1
fi
cmds() {
  sleep 4;  echo status
  sleep 1;  echo "on 40";  sleep 3; echo status
  sleep 2;  echo "vol 55"; sleep 3; echo status
  sleep 2;  echo "vol 70"; sleep 3; echo status
  sleep 2;  echo unmute;   sleep 3; echo status
  sleep 2;  echo "vol 40"; sleep 2; echo off
  sleep 2;  echo quit
}
echo "Running PowerLink test (~40 s). Listen for any sound as volume goes 40 → 55 → 70."
cd "$REPO/services" && cmds | PYTHONUNBUFFERED=1 "$REPO/.venv/bin/python" masterlink.py --audio-test --ml-sniff 2>&1 | tee "$LOG"
echo "Done. Log: $LOG"
