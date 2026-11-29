#!/usr/bin/env python3
"""PowerLink DATA test for BeoLab 5: sends the 0xFA frames that B&O's own
BeoMaster 5 software sends and that masterlink.py / libpc2 never do.

Decoded from BeoIpcML.exe (frame builder 0x4215ee8, sent as service E0 +
object 1A = FA) and the PC2 firmware V0236 (handler 0x0E6D -> bit transmitter
on P1.7). Frames are 6 bytes, MSB first:
  sound   30 D0 65 80|mute<<4  0x28+2*vol  vol     (vol 0..90; mute: 00 FF)
  source  38 F0 src<<3 40 state<<4|standby<<1  track
SETTINGS > SOUND > SPEAKER TYPE = BEOLAB 5 sets StaticPLAdr = 0x12 (CD), which
overrides src, so the source frame must say CD (BeoIpcComObjects.dll 0x41a0afc).

Starts at volume 5 and stops at --max (default 25). Ctrl+C powers off.
Stop run-on-pc.sh first; have a track playing on S/PDIF.
  .venv/bin/python tools/pc/powerlink-data-test.py [--max 25] [--source 0x12]
      [--flag 0|2] [--track N] [--no-data] [--dry-run]
"""
import argparse
import os
import select
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ABS_MAX = 45
TRACK = 0x01
FLAG = 0x00
SOURCE = 0x12   # CD: what BEOLAB 5 mode uses


def sound_frame(vol, mute=False):
    if mute:
        return [0xFA, 0x30, 0xD0, 0x65, 0x90, 0x00, 0xFF]
    vol = max(0, min(90, vol))
    return [0xFA, 0x30, 0xD0, 0x65, 0x80, 0x28 + 2 * vol, vol]


def source_frame(active):
    # state 0 (playing); bit 1 = "standby". B&O also sets bit 1 for some source
    # types (BeoIpcML 0x4216026), which is unresolved: hence --flag.
    return [0xFA, 0x38, 0xF0, SOURCE << 3, 0x40, FLAG if active else 0x02, TRACK]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=25)
    ap.add_argument("--source", type=lambda x: int(x, 0), default=SOURCE)
    ap.add_argument("--flag", type=lambda x: int(x, 0), default=FLAG, help="0 or 2")
    ap.add_argument("--track", type=lambda x: int(x, 0), default=TRACK)
    ap.add_argument("--no-data", action="store_true",
                    help="control run: same power/volume commands but no FA messages")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if not 0 <= a.source <= 31:
        ap.error("--source must be 0..31")
    if a.flag not in (0, 2) or not 0 <= a.track <= 255:
        ap.error("--flag must be 0 or 2, --track 0..255")
    globals().update(SOURCE=a.source, FLAG=a.flag, TRACK=a.track)
    top = max(5, min(ABS_MAX, a.max))
    levels = list(range(5, top + 1, 2))
    if a.dry_run:
        for f in [source_frame(True)] + [sound_frame(v) for v in levels] + [sound_frame(0, True), source_frame(False)]:
            print(" ".join("%02X" % b for b in f))
        return

    sys.path.insert(0, os.path.join(REPO, "services"))
    os.chdir(os.path.join(REPO, "services"))
    from masterlink import PC2Device
    pc2 = PC2Device()
    pc2.sniff_mode = True
    pc2.open()
    pc2.start_sniffing()
    pc2.init()
    time.sleep(0.2)
    pc2.set_address_filter()
    time.sleep(0.5)

    def fa(frame):
        if not a.no_data:
            pc2.send_message(frame)
        time.sleep(0.4)   # B&O sends at most one frame per 340 ms

    try:
        print("Powering on; " + ("CONTROL RUN, no PowerLink data." if a.no_data
                                  else "sending PowerLink source + volume data..."))
        pc2.set_routing(local=True)
        time.sleep(0.1)
        pc2.speaker_power(True)
        pc2.set_parameters(levels[0])
        time.sleep(0.5)
        fa(source_frame(True))
        fa(sound_frame(levels[0]))
        print("Waiting 8 s for the speakers to wake up...")
        time.sleep(8)
        for _ in range(2):          # repeat now that they are awake
            fa(source_frame(True))
            fa(sound_frame(levels[0]))
        prev = levels[0]
        for v in levels:
            for _ in range(v - prev):
                pc2.send_message([0xEB, 0x80])
                time.sleep(0.02)
            prev = v
            print(f"  volume {v}")
            fa(sound_frame(v))
            time.sleep(1.2)
        print("Holding at this volume and repeating the frames, for listening")
        print("and measuring. Press Enter to mute and power off.")
        while not select.select([sys.stdin], [], [], 0)[0]:
            fa(source_frame(True))
            fa(sound_frame(prev))
        sys.stdin.readline()
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        print("\nMuting and powering off.")
        try:
            fa(sound_frame(0, True))
            fa(source_frame(False))
            pc2.audio_off()
            time.sleep(0.5)
        finally:
            pc2.close()


if __name__ == "__main__":
    main()
