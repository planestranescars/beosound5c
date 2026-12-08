#!/usr/bin/env python3
"""Is the BeoLab 5 playing S/PDIF or analog PowerLink?

Switches the board's PowerLink audio to its empty Masterlink input (E5 04), so
no music is on the analog lines. Anything still playing is S/PDIF. Then tries
other source messages to see whether one makes the speakers take S/PDIF.

Stop run-on-pc.sh first; play a track; keep PowerLink connected.
  .venv/bin/python tools/pc/spdif-input-test.py [--volume 30] [--cycle]
      [--auto [--hold 20] [--minutes 30]] [--dry-run]
--cycle powers the speakers off and on before every candidate.
--auto  needs no keyboard: it announces each candidate as bursts of analog music
        (one burst = number 1), then leaves analog off for --hold seconds, and
        loops until Ctrl+C or --minutes. Leave S/PDIF plugged in.
--quiet like --auto but no bursts (analog stays off), volume 10 at most, 4 s per
        candidate, one lap.
"""
import argparse
import os
import signal
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "services"))
os.chdir(os.path.join(REPO, "services"))
from lib.powerlink_data import source_frame, volume_frame  # noqa: E402


def src(source, state=0, flag=0, track=1):
    return [0xFA, 0x38, 0xF0, source << 3, 0x40, state << 4 | flag << 1, track]


CANDIDATES = [
    ("CD, as used now", src(0x12)),
    ("CD, track 0", src(0x12, track=0)),
    ("CD, flag set", src(0x12, flag=1)),
    ("CD, flag set, track 0", src(0x12, flag=1, track=0)),
    ("CD, state 1", src(0x12, state=1)),
    ("CD, state 2", src(0x12, state=2)),
    ("CD, state 3", src(0x12, state=3)),
    ("N.MUSIC", src(0x14)),
    ("N.RADIO", src(0x13)),
    ("A.MEM", src(0x11)),
    ("A.AUX", src(0x03)),
    ("RADIO", src(0x01)),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--volume", type=int, default=30)
    ap.add_argument("--cycle", action="store_true")
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--hold", type=float, default=None, help="seconds per candidate (--auto)")
    ap.add_argument("--minutes", type=float, default=30, help="stop after this long (--auto)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.quiet:
        a.auto = True
        a.volume = min(a.volume, 10)
    if a.hold is None:
        a.hold = 4 if a.quiet else 20
    vol = max(5, min(45, a.volume))
    if a.dry_run:
        for name, f in CANDIDATES:
            print(" ".join("%02X" % b for b in f), name)
        return

    if subprocess.run(["pgrep", "-f", r"python[^ ]* (.*/)?masterlink\.py"],
                      capture_output=True).returncode == 0:
        sys.exit("masterlink.py is running: stop run-on-pc.sh (Ctrl+C) first.")

    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)

    from masterlink import PC2Device
    pc2 = PC2Device()
    pc2.open()
    pc2.start_sniffing()
    pc2.init()
    time.sleep(0.2)
    pc2.set_address_filter()
    time.sleep(0.5)

    def fa(frame):
        pc2.send_message(frame)
        time.sleep(0.4)

    def analog(on):
        pc2.set_routing(local=on, from_ml=not on)
        time.sleep(0.2)

    def speakers_on():
        pc2.speaker_power(True)
        time.sleep(0.05)
        pc2.set_parameters(vol)
        fa(source_frame(True))
        fa(volume_frame(vol))
        print("  waiting 8 s for the speakers to wake...")
        time.sleep(8)

    def ask(question):
        return input(question + " [y/N] ").strip().lower().startswith("y")

    def announce(n):
        """n bursts of analog music, then silence."""
        analog(False)
        time.sleep(1.5)
        for _ in range(n):
            analog(True)
            time.sleep(0.5)
            analog(False)
            time.sleep(0.5)

    def auto():
        end = time.monotonic() + a.minutes * 60
        analog(False)
        speakers_on()
        lap = 0
        while time.monotonic() < end:
            lap += 1
            for n, (name, frame) in enumerate(CANDIDATES, 1):
                if time.monotonic() >= end:
                    return
                if a.cycle:
                    pc2.speaker_power(False)
                    time.sleep(4)
                    speakers_on()
                # Announce as CD, the source analog is known to play with.
                fa(source_frame(True))
                fa(volume_frame(vol))
                if not a.quiet:
                    announce(n)
                fa(source_frame(False))
                fa(frame)
                fa(volume_frame(vol))
                start = time.monotonic()
                print(f"{time.strftime('%H:%M:%S')}  lap {lap}  no. {n:2}  {name:22} "
                      + " ".join("%02X" % b for b in frame), flush=True)
                while time.monotonic() - start < a.hold:
                    time.sleep(max(0.1, min(4, start + a.hold - time.monotonic())))
                    if time.monotonic() - start >= a.hold:
                        break
                    fa(frame)            # keep it alive, as masterlink.py does
                    fa(volume_frame(vol))
            if a.quiet:
                return

    try:
        if a.auto:
            auto()
            return
        print("\n1. UNPLUG S/PDIF at the speakers (leave PowerLink in), then press Enter.")
        input()
        analog(True)
        speakers_on()
        fa(source_frame(True))
        fa(volume_frame(vol))
        if not ask("   Music playing?"):
            print("   Baseline failed: no analog sound. Stopping.")
            return
        analog(False)
        time.sleep(2)
        if ask("2. Analog is now switched off. STILL music?"):
            print("   The switch does not silence analog, so this test can't work. Stopping.")
            return
        print("3. PLUG S/PDIF back in, then press Enter. Any music from now on is S/PDIF.")
        input()
        for name, frame in CANDIDATES:
            print(f"\n   {name}: " + " ".join("%02X" % b for b in frame))
            if a.cycle:
                pc2.speaker_power(False)
                time.sleep(4)
                speakers_on()
            fa(source_frame(False))      # make it a change of source
            for _ in range(2):
                fa(frame)
                fa(volume_frame(vol))
            time.sleep(4)
            if ask("   Music?"):
                print(f"\n   *** S/PDIF plays with: {name} ***")
                return
        print("\n   No candidate made the speakers play S/PDIF.")
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        print("\nMuting and powering off.")
        try:
            fa(volume_frame(0, muted=True))
            fa(source_frame(False))
            # audio_off sends E5 00, which the firmware ignores for the input
            # switch: without this the board (and line-out) stays on Masterlink.
            pc2.speaker_mute(True)   # so switching back makes no sound
            time.sleep(1.0)
            analog(True)
            pc2.audio_off()
            time.sleep(0.5)
        finally:
            pc2.close()


if __name__ == "__main__":
    main()
