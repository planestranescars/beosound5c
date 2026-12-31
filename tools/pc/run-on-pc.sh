#!/bin/bash
# Run BeoSound 5c on an Ubuntu PC: core services + a Firefox kiosk window.
# Ctrl+C here stops everything. A copy that is already running is replaced. Logs go to ~/.cache/beosound5c/logs/.
#
# Starts: beo-http (port 80), beo-router (8770), beo-input (8765/8767).
# Add a player/source service the same way once configured, e.g.
#   EXTRA="players/sonos.py sources/radio.py" tools/pc/run-on-pc.sh
set -uo pipefail

if [ "$(id -u)" -eq 0 ]; then
  echo "Don't run this with sudo: as root it can't open windows on your desktop," >&2
  echo "and it leaves root-owned files behind. Run it as yourself." >&2
  exit 1
fi

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
PY="$REPO/.venv/bin/python"
LOGS="$HOME/.cache/beosound5c/logs"
PROFILE="$HOME/snap/firefox/common/bs5-kiosk"   # snap Firefox can only use paths it's allowed to
mkdir -p "$LOGS" "$PROFILE"

# One copy at a time, and the newest wins: a copy that is already running (the
# login service, or one in another terminal) is stopped first. It puts the
# speakers in standby and closes its services itself, so it is asked, not killed.
# Every child closes fd 9, or a service outliving this script would keep the lock.
LOCK="$LOGS/../run-on-pc.lock"
SERVICE=beosound5c.service
stop_other_copy() {
  local pid
  pid="$(systemctl --user show -p MainPID --value "$SERVICE" 2>/dev/null)"
  if [ "${pid:-0}" != 0 ] && [ "$pid" != $$ ]; then
    echo "stopping the copy started at login ($SERVICE)…"
    systemctl --user stop "$SERVICE"
    return
  fi
  pid="$(cat "$LOCK")"
  if [ -n "$pid" ] && grep -qa 'run-on-pc\.sh' "/proc/$pid/cmdline" 2>/dev/null; then
    echo "stopping the copy that is already running (pid $pid)…"
    kill "$pid"
  fi
}
exec 9>>"$LOCK"
if ! flock -n 9; then
  stop_other_copy
  if ! flock -w 40 9; then
    echo "The copy that is already running won't stop. Try: systemctl --user stop $SERVICE" >&2
    exit 1
  fi
fi
echo $$ >"$LOCK"
# Services left over from an earlier run hold the ports and the PC2 box, so the
# new ones would fail one by one.
stale() { pgrep -u "$(id -u)" -f "^$PY ([^ ]*/)?(http_server|masterlink|router|input|local|service)\.py( |$)"; }
if [ -n "$(stale)" ]; then
  echo "stopping services left from an earlier run: $(stale | tr '\n' ' ')"
  stale | xargs -r kill 2>/dev/null
  for _ in $(seq 20); do [ -z "$(stale)" ] && break; sleep 0.25; done
  stale | xargs -r kill -KILL 2>/dev/null
  sleep 0.5
fi
for port in 80 8765 8766 8767 8768 8770 8771 8783; do
  if ss -Hltn "sport = :$port" | grep -q .; then
    echo "! port $port is already in use:" >&2
    ss -Hltnp "sport = :$port" >&2
    exit 1
  fi
done

[ -f /etc/beosound5c/secrets.env ] && { set -a; . /etc/beosound5c/secrets.env; set +a; }
export PYTHONUNBUFFERED=1

# The kiosk is snap Firefox, which refuses kill, so a restart would keep the old
# page (and old JavaScript) on the BS5. Stopping its own systemd scope works.
close_kiosk() {
  local pid scope
  for pid in $(pgrep -u "$(id -u)" -f -- "^[^ ]*/firefox .*--name bs5kiosk"); do
    scope="$(sed -n 's#.*/\(snap\.firefox\.firefox-[^/]*\.scope\)$#\1#p' "/proc/$pid/cgroup" 2>/dev/null)"
    if [ -n "$scope" ]; then
      timeout 15 systemctl --user stop "$scope" 2>/dev/null
    else
      kill "$pid" 2>/dev/null
    fi
  done
}

PIDS=()
start() {  # start <name> <workdir> <args...>
  local name="$1" dir="$2"; shift 2
  (cd "$dir" && exec "$PY" "$@") >"$LOGS/$name.log" 2>&1 9>&- &
  PIDS+=($!)
  echo "started $name (pid $!, log $LOGS/$name.log)"
}
cleanup() {
  trap - INT TERM
  echo; echo "stopping…"
  # Put the PowerLink speakers (BeoLab 5) in standby before masterlink.py
  # goes away. Stopping the services alone leaves them switched on.
  if (exec 3<>/dev/tcp/127.0.0.1/8768) 2>/dev/null; then
    "$PY" -c "
import json, urllib.request
req = urllib.request.Request('http://127.0.0.1:8768/mixer/power', data=json.dumps({'on': False}).encode(),
                             headers={'Content-Type': 'application/json'}, method='POST')
urllib.request.urlopen(req, timeout=3)" 2>/dev/null && echo "  speakers powered off"
    sleep 0.5   # let the PC2 send the telegram before masterlink.py is killed
  fi
  kill "${PIDS[@]}" 2>/dev/null
  # Some services (spotify) and Firefox can ignore SIGTERM; give everything
  # 5 s, then force-kill whatever is left so Ctrl+C never hangs.
  for _ in $(seq 20); do
    alive=0; for p in "${PIDS[@]}"; do kill -0 "$p" 2>/dev/null && alive=1; done
    [ "$alive" = 0 ] && break
    sleep 0.25
  done
  for p in "${PIDS[@]}"; do kill -0 "$p" 2>/dev/null && { echo "  force-killing pid $p"; kill -KILL "$p" 2>/dev/null; }; done
  close_kiosk
  exit 0
}
trap cleanup INT TERM

PORT=80
if [ "$(cat /proc/sys/net/ipv4/ip_unprivileged_port_start)" -gt 80 ]; then
  echo "! port 80 not bindable — run tools/pc/setup-ubuntu-pc.sh first. Using 8000 + ?demo=false (some views stay in demo mode)."
  PORT=8000
fi

# The UI reads its config from web/json/config.json; without this link it
# silently falls back to the demo config (install.sh makes the same link on a Pi).
ln -sfn /etc/beosound5c/config.json "$REPO/web/json/config.json"

# Volume: the "rca" adapter drives an ALSA mixer. Point it at the PC's onboard
# card instead of the Pi DAC HAT it defaults to.
export ALSA_CARD="${ALSA_CARD:-PCH}" ALSA_CONTROL="${ALSA_CONTROL:-Master}"

# go-librespot: Spotify Connect receiver that plays through PipeWire.
# Off by default: Spotify now refuses audio keys to unofficial receivers for
# most accounts ("failed retrieving aes key with code 1"), so every track
# fails. Without it, the Spotify source falls back to Connect mode and plays
# on the official Spotify desktop app instead (set spotify.connect_device).
# USE_LIBRESPOT=1 turns it back on.
LIBRESPOT="$HOME/.local/bin/go-librespot"
if [ "${USE_LIBRESPOT:-0}" = 1 ] && [ -x "$LIBRESPOT" ] && [ -f /etc/beosound5c/librespot/config.yml ]; then
  (cd /etc/beosound5c && exec "$LIBRESPOT" --config_dir /etc/beosound5c/librespot) >"$LOGS/librespot.log" 2>&1 9>&- &
  PIDS+=($!)
  echo "started librespot (pid $!, log $LOGS/librespot.log)"
fi

# The Spotify app (Flatpak) plays the music (Connect mode). Start our own copy:
# one that was already open may lack the switch below. It is left running when
# this script stops. The video overlay needs Spotify's
# buttons visible to accessibility tools, hence the switch.
SPOTIFY_APP="^/app/extra/share/spotify/spotify( |\$)"
spotify_running() { pgrep -u "$(id -u)" -f "$SPOTIFY_APP" >/dev/null; }
spotify_gone() {  # spotify_gone <quarter seconds to wait>
  for _ in $(seq "$1"); do spotify_running || return 0; sleep 0.25; done
  ! spotify_running
}
close_spotify() {
  spotify_running || return 0
  echo "closing the Spotify app that was already open"
  # Ask first, so it saves its place in the queue.
  timeout 3 gdbus call --session --dest org.mpris.MediaPlayer2.spotify \
    --object-path /org/mpris/MediaPlayer2 --method org.mpris.MediaPlayer2.Quit >/dev/null 2>&1
  spotify_gone 24 && return 0
  timeout 5 flatpak kill com.spotify.Client 2>/dev/null
  spotify_gone 20 || echo "! The old Spotify app won't close; quit it and run this script again."
}
close_spotify

VIDEO_OVERLAY="$(python3 -c "
import json
print(int(json.load(open('/etc/beosound5c/config.json')).get('spotify', {}).get('video_overlay') is True))" 2>/dev/null || echo 0)"
SPOTIFY_ARGS=()
[ "$VIDEO_OVERLAY" = 1 ] && SPOTIFY_ARGS=(--force-renderer-accessibility)
# Spotify builds its page for accessibility tools only if they are on when it
# starts; after logging in they are off until something asks.
[ "$VIDEO_OVERLAY" = 1 ] && gdbus call --session --dest org.a11y.Bus --object-path /org/a11y/bus \
  --method org.freedesktop.DBus.Properties.Set org.a11y.Status IsEnabled "<true>" >/dev/null 2>&1
if spotify_running; then
  :   # couldn't be closed; close_spotify has said so
elif flatpak info com.spotify.Client >/dev/null 2>&1; then
  echo "starting Spotify (Flatpak)"
  setsid -f flatpak run com.spotify.Client "${SPOTIFY_ARGS[@]}" >"$LOGS/spotify-app.log" 2>&1 9>&-
else
  echo "! Spotify app not found (flatpak install flathub com.spotify.Client)"
fi

start http   "$REPO/web"      "$REPO/services/http_server.py" "$PORT"
# MasterLink/PowerLink via the PC2 box (USB 0cd4:0101): BeoLab 5 volume and
# power (volume.type "powerlink" talks to its mixer API on 8768) plus Beo4 IR.
# Started before the router so the volume adapter finds it.
if lsusb -d 0cd4:0101 >/dev/null 2>&1; then
  start masterlink "$REPO/services" masterlink.py
  for _ in $(seq 40); do (exec 3<>/dev/tcp/127.0.0.1/8768) 2>/dev/null && break; sleep 0.25; done
else
  echo "! PC2 box (0cd4:0101) not found — no PowerLink volume control"
fi
start router "$REPO/services" router.py
start input  "$REPO/services" input.py
start player-local "$REPO/services" players/local.py
# The Spotify source asks the player what it can do once, at startup. If the
# player isn't listening yet it gets no answer, never retries, and won't use
# Spotify Connect mode, so wait for the player's port first.
for _ in $(seq 40); do (exec 3<>/dev/tcp/127.0.0.1/8766) 2>/dev/null && break; sleep 0.25; done
start spotify      "$REPO/services" sources/spotify/service.py
# Record player, line-in, ... (docs/audio-inputs.md), if any are configured.
if python3 -c "
import json, sys
sys.exit(not json.load(open('/etc/beosound5c/config.json')).get('audio_inputs'))" 2>/dev/null; then
  start inputs "$REPO/services" sources/audio_input/service.py
fi
# YouTube: VacuumTube (YouTube's TV app) can be cast to from a phone while it
# runs. Only if the menu has YOUTUBE. Left running when this script stops.
if python3 -c "
import json, sys
menu = json.load(open('/etc/beosound5c/config.json')).get('menu', {})
sys.exit('youtube' not in [v if isinstance(v, str) else v.get('id') for v in menu.values()])" 2>/dev/null; then
  if ! flatpak info rocks.shy.VacuumTube >/dev/null 2>&1; then
    echo "! YOUTUBE is in the menu, but VacuumTube isn't installed (flatpak install flathub rocks.shy.VacuumTube)"
  elif ! pgrep -u "$(id -u)" -f '^(/app/bin/vacuumtube|/[^ ]*/VacuumTube-x64)/vacuumtube( |$)|start-vacuumtube\.sh$' >/dev/null; then
    echo "starting VacuumTube (YouTube)"
    setsid -f "$REPO/tools/pc/start-vacuumtube.sh" >"$LOGS/vacuumtube.log" 2>&1 9>&-
  fi
  start youtube "$REPO/services" sources/youtube/service.py
fi
for s in ${EXTRA:-}; do start "$(basename "$s" .py)" "$REPO/services" "$s"; done

# BeoLab 5 was silent with the S/PDIF dongle on its analog profile and worked on
# the digital one. Whether the profile was the cause is not proved; warn anyway.
if grep -q '"speaker_type": *"beolab5"' /etc/beosound5c/config.json; then
  SINK="$(wpctl inspect @DEFAULT_AUDIO_SINK@ 2>/dev/null | sed -n 's/.*node\.name = "\(.*\)"/\1/p')"
  case "$SINK" in
    *usb*iec958*) echo "audio output: $SINK" ;;
    *) echo "! Audio output is '${SINK:-unknown}', so BeoLab 5 may be silent."
       echo "  In Settings > Sound choose: CM102... Digital Stereo (IEC958) / Digital Output (S/PDIF)." ;;
  esac
fi

sleep 3
URL="http://localhost$([ "$PORT" = 80 ] || echo ":$PORT/?demo=false")"
# Put the kiosk on the BS5 screen. GNOME on Wayland doesn't let apps choose a
# monitor, and the snap Firefox can't run under X11 here ("cannot open display"),
# so the bs5-kiosk GNOME Shell extension (tools/pc/gnome-extension/) moves any
# window with app id "bs5kiosk" to the BS5 and makes it fullscreen.
EXT=bs5-kiosk@beosound5c
if ! gnome-extensions info "$EXT" 2>/dev/null | grep -qi "state: active"; then
  echo "! GNOME extension $EXT isn't active, so the kiosk may open on the wrong screen."
  echo "  Install it once with tools/pc/install-gnome-extension.sh, then log out and in."
  echo "  Until then: move the window to the BS5 with Super+Shift+←/→."
fi
close_kiosk   # one left from an earlier run
echo "opening $URL in Firefox kiosk"
firefox --new-instance --name bs5kiosk --class bs5kiosk --profile "$PROFILE" --kiosk "$URL" >"$LOGS/firefox.log" 2>&1 9>&- &
PIDS+=($!)

if [ "$VIDEO_OVERLAY" = 1 ]; then
  # System Python: the venv has no PyGObject.
  /usr/bin/python3 "$REPO/tools/pc/spotify-overlay.py" >"$LOGS/spotify-overlay.log" 2>&1 9>&- &
  PIDS+=($!)
  echo "started spotify-overlay (pid $!, log $LOGS/spotify-overlay.log)"
fi

echo "running — Ctrl+C to stop"
wait
