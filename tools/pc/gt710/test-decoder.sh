#!/bin/bash
# Does the GT 710 decode H.264, correctly and how fast? Compares every frame
# with the processor's. No sudo.   bash test.sh [--software-only]
cd "$(dirname "$0")/test"
SRC="filesrc location=clip.mp4 ! qtdemux"
# The patched video library, for this test only
[ -f ../out/va/nouveau_drv_video.so ] && export LIBVA_DRIVERS_PATH="$PWD/../out/va" LIBVA_DRIVER_NAME=nouveau
export GST_REGISTRY="$PWD/gst-registry.bin"
echo "kernel $(uname -r), nouveau: $(modinfo -n nouveau)"
RAW="video/x-raw,format=NV12"
run() {  # name, decoder
  local start end
  start=$(date +%s.%N)
  timeout 40 gst-launch-1.0 --no-fault -q $SRC ! $2 ! $RAW ! fdsink fd=3 sync=false 3>&1 >/dev/null 2>"$1.err" |
    python3 -c '
import hashlib, sys
while f := sys.stdin.buffer.read(1920 * 1080 * 3 // 2):
    print(hashlib.md5(f).hexdigest(), len(f))' >"$1.md5"
  local rc=${PIPESTATUS[0]}
  end=$(date +%s.%N)
  echo "$1: $(grep -c . "$1.md5") frames in $(echo "$end - $start" | bc | cut -c1-5) s (exit $rc)"
}
run processor "avdec_h264 ! videoconvert"
[ "${1:-}" = --software-only ] && exit
run gt710 vah264dec
if [ -s gt710.md5 ] && cmp -s processor.md5 gt710.md5; then echo "SAME PICTURES: the card decodes correctly"
else echo "DIFFERENT: $(diff processor.md5 gt710.md5 | grep -c '^>') frames differ"; head -5 gt710.err; fi
journalctl -k --since "-2 min" --no-pager | grep -i nouveau | tail -8
