#!/bin/bash
# VacuumTube (YouTube) drawing and decoding H.264 on the GeForce GT 710, with
# the patched Mesa in ../out/mesa. Needs the patched nouveau driver; without it
# use the Flatpak: flatpak run rocks.shy.VacuumTube
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
MESA="$HERE/../out/mesa/lib"
CARD=pci-0000:01:00.0
export LD_LIBRARY_PATH="$MESA" LIBVA_DRIVERS_PATH="$MESA/dri" LIBVA_DRIVER_NAME=nouveau
export DRI_PRIME=pci-0000_01_00_0
export BS5_GBM_LINEAR=1   # our own change to Mesa (build/mesa/bs5-gbm-linear.patch)
export BS5_VA_PRIME=1     # ditto (bs5-va-prime.patch)
export LD_PRELOAD="$HERE/no-syncobj-uname.so"   # else it stops drawing after 3 frames
exec "$HERE/VacuumTube-x64/vacuumtube" --ozone-platform=wayland \
  --render-node-override="$(readlink -f /dev/dri/by-path/$CARD-render)" \
  --enable-features=VaapiOnNvidiaGPUs,VaapiIgnoreDriverChecks \
  --fullscreen --no-window-decorations "$@"
