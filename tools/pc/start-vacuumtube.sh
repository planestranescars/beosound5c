#!/bin/bash
# Starts VacuumTube (YouTube) once YouTube can be reached; run-on-pc.sh calls it.
#
# With a GeForce GT 710 set up in ~/gt710-firmware, the copy there is used: the
# card decodes the video. If that isn't possible (say, after a kernel update,
# which brings back the unpatched driver) the Flatpak plays on the processor
# instead, and a message on the desktop says so and why. It never falls back
# without saying.
set -u
GT710="${GT710:-$HOME/gt710-firmware}"
SYS="${SYS:-/sys/module/nouveau}"
CARD="${CARD:-/dev/dri/by-path/pci-0000:01:00.0-render}"
FLATPAK=(flatpak run rocks.shy.VacuumTube --no-window-decorations)
EARLY_S="${EARLY_S:-20}"      # a copy that ends sooner than this didn't start

running() {
  pgrep -u "$(id -u)" -f '^(/app/bin/vacuumtube|/[^ ]*/VacuumTube-x64)/vacuumtube( |$)' >/dev/null
}

# Why the graphics card can't be used; nothing if it can.
problem() {
  if [ ! -e "$CARD" ]; then
    echo "The GT 710 was not found."
  elif ! grep -q O "$SYS/taint" 2>/dev/null; then    # O: not the kernel's own
    echo "Kernel $(uname -r) runs Ubuntu's own nouveau driver, not the patched one. It has to be built again for this kernel."
  elif [ ! -f "$GT710/out/mesa/lib/dri/nouveau_drv_video.so" ]; then
    echo "The patched video library is missing."
  fi
}

fall_back() {
  echo "! VacuumTube without the graphics card: $1"
  notify-send -u critical -a "BeoSound 5c" "YouTube is not using the graphics card" \
    "$1 The old VacuumTube is running instead." || true
  exec "${FLATPAK[@]}"
}

# It loads YouTube once and doesn't try again, so just after boot it would stay
# blank: wait for the network, 5 minutes at most.
for _ in $(seq 150); do
  getent hosts www.youtube.com >/dev/null && break
  sleep 2
done
running && exit

picture() {    # asks the bs5-kiosk GNOME extension; succeeds if it says yes
  [ "$(gdbus call --session --dest org.gnome.Shell --object-path /org/beosound5c/Picture \
    --method "org.beosound5c.Picture.$1" "${@:2}" 2>/dev/null)" = "(true,)" ]
}

# A new window opens on top. At boot the kiosk usually opens later and covers it,
# but not if this starts late: put it behind, as when YOUTUBE is left. On another
# monitor it is left alone.
tuck_away() {
  local other
  for _ in $(seq 120); do
    if picture IsOn HDMI-1; then
      sleep 1     # it is still going full screen
      picture Show
      # GNOME animates it out of full screen, and the end of that would stop
      # Hide's fade halfway: a ghost of the window stayed in front.
      sleep 1.5
      picture Hide
      return 0
    fi
    for other in VGA-1 HDMI-2; do
      ! picture IsOn "$other" || return 0
    done
    sleep 0.5
  done
}
tuck_away &

LAUNCH="$GT710/vacuumtube/vacuumtube-gt710.sh"
[ -x "$LAUNCH" ] || exec "${FLATPAK[@]}"      # no GT 710 set up on this PC
WHY="$(problem)"
[ -z "$WHY" ] || fall_back "$WHY"

# The decoder starts with the first video. If it can't, VacuumTube plays on the
# processor and only its log says so: say it on the desktop too, once.
watch_decoder() {
  local line said=
  while IFS= read -r line; do
    printf '%s\n' "$line"
    if [ -z "$said" ] && [[ "$line" == *"vaInitialize failed"* ]]; then
      said=1
      notify-send -u critical -a "BeoSound 5c" "YouTube is not using the graphics card" \
        "The GT 710's video decoder didn't start, so the processor does the work. Close VacuumTube and start it again." || true
    fi
  done
}

START=$SECONDS
"$LAUNCH" 2>&1 | watch_decoder
CODE=${PIPESTATUS[0]}
[ $((SECONDS - START)) -ge "$EARLY_S" ] || [ "$CODE" = 0 ] || running ||
  fall_back "The new VacuumTube stopped at once (code $CODE); see ~/.cache/beosound5c/logs/vacuumtube.log."
