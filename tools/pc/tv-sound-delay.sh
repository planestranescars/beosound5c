#!/bin/bash
# Lip sync for video on the TV: delays the sound of VacuumTube (YouTube), and of
# nothing else, because the TV shows its picture a little late.
#
#   tools/pc/tv-sound-delay.sh 120    delay by 120 ms (0-1000); again to change it
#   tools/pc/tv-sound-delay.sh off    sound straight to the speakers again
#
# A virtual output with a delay (PipeWire filter-chain) that passes the sound on
# to the default output at the same level. The delay isn't reported to programs:
# a player that knew of it would hold its picture back by as much.
set -euo pipefail
NAME=bs5-tv-delay
RUN="${XDG_RUNTIME_DIR:?}/$NAME"
CONF="$RUN/filter.conf" PID="$RUN/pid"

node() {  # id of the node called $1, of the media class $2
  pw-dump | python3 -c '
import json, sys
for o in json.load(sys.stdin):
    p = (o.get("info") or {}).get("props", {})
    if p.get("node.name") == sys.argv[1] and p.get("media.class") == sys.argv[2]:
        print(o["id"]); break' "$1" "$2"
}
running() { [ -f "$PID" ] && grep -qs "$NAME" "/proc/$(cat "$PID")/cmdline"; }
stream() { node VacuumTube Stream/Output/Audio; }

if [ "${1:-}" = off ]; then
  S="$(stream)"
  [ -z "$S" ] || pw-metadata -d "$S" target.object >/dev/null
  if running; then kill "$(cat "$PID")"; fi
  echo "Delay off."
  exit
fi

MS="${1:-}"
[[ "$MS" =~ ^[0-9]{1,4}$ ]] && [ "$MS" -le 1000 ] || { sed -n '5,6s/^# *//p' "$0"; exit 1; }
SEC="$(python3 -c "print($MS / 1000)")"

if ! running; then
  mkdir -p "$RUN"
  cat >"$CONF" <<EOF
context.properties = { log.level = 2 }
context.spa-libs = { audio.convert.* = audioconvert/libspa-audioconvert support.* = support/libspa-support }
context.modules = [
  { name = libpipewire-module-rt flags = [ ifexists nofail ] }
  { name = libpipewire-module-protocol-native }
  { name = libpipewire-module-client-node }
  { name = libpipewire-module-adapter }
  { name = libpipewire-module-filter-chain
    args = {
      node.description = "TV sound (delayed)"
      filter.graph = {
        nodes = [
          { type = builtin name = left  label = delay config = { "max-delay" = 1.0 } control = { "Delay (s)" = $SEC } }
          { type = builtin name = right label = delay config = { "max-delay" = 1.0 } control = { "Delay (s)" = $SEC } }
        ]
        inputs = [ "left:In" "right:In" ]
        outputs = [ "left:Out" "right:Out" ]
      }
      audio.channels = 2
      audio.position = [ FL FR ]
      capture.props = { node.name = "$NAME" media.class = Audio/Sink priority.session = 1 priority.driver = 1 }
      playback.props = { node.name = "$NAME-out" node.passive = true }
    }
  }
]
EOF
  setsid -f bash -c 'echo $$ >"$1"; exec pipewire -c "$2"' _ "$PID" "$CONF" >"$RUN/log" 2>&1
  for _ in $(seq 20); do [ -n "$(node $NAME Audio/Sink)" ] && break; sleep 0.2; done
fi
SINK="$(node $NAME Audio/Sink)"
[ -n "$SINK" ] || { echo "The delay didn't start:"; tail -5 "$RUN/log"; exit 1; }
pw-cli s "$SINK" Props "{ params = [ \"left:Delay (s)\" $SEC \"right:Delay (s)\" $SEC ] }" >/dev/null
S="$(stream)"
if [ -n "$S" ]; then
  pw-metadata "$S" target.object "$NAME" >/dev/null
  echo "YouTube's sound is delayed by $MS ms."
else
  echo "The delay is ready at $MS ms, but YouTube isn't playing: start a video and run this again."
fi
