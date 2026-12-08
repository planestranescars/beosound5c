#!/usr/bin/env python3
"""Which input is the BeoLab 5 playing: analog PowerLink or S/PDIF?

Both carry the same music, so this marks the analog one: the board's balance is
pushed fully to one side (E3, balance +9, which mutes the other channel).
S/PDIF does not pass through the board's balance, so:

    ONE speaker plays   = analog PowerLink
    BOTH speakers play  = S/PDIF

Step 1 proves the marker with S/PDIF unplugged. Then it tries source messages to
see whether any of them makes the speakers change input.

Stop run-on-pc.sh first; play a track; keep PowerLink connected.
  .venv/bin/python tools/pc/which-input-test.py [--volume 20] [--cycle]
      [--skip-check] [--auto [--hold 8]] [--dry-run]
--cycle       power the speakers off and on before every message
--skip-check  skip step 1 (only once it has passed)
--auto        no keyboard after step 1: changes message every --hold seconds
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

BALANCE = 9     # +/-9 mutes one side in the PC2 firmware


def src(source, state=0, flag=0, track=1):
    return [0xFA, 0x38, 0xF0, source << 3, 0x40, state << 4 | flag << 1, track]


MESSAGES = [
    ("CD (used now)", src(0x12)),
    ("RADIO", src(0x01)),
    ("A.AUX", src(0x03)),
    ("N.MUSIC", src(0x14)),
    ("N.RADIO", src(0x13)),
    ("A.MEM", src(0x11)),
    ("CD, flag set", src(0x12, flag=1)),
    ("RADIO, flag set", src(0x01, flag=1)),
    ("CD, state 1", src(0x12, state=1)),
    ("CD, state 3", src(0x12, state=3)),
    ("no source", src(0x00)),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--volume", type=int, default=20)
    ap.add_argument("--cycle", action="store_true")
    ap.add_argument("--skip-check", action="store_true")
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--hold", type=float, default=8)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    vol = max(5, min(45, a.volume))
    if a.dry_run:
        for name, f in MESSAGES:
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
    results = []

    def fa(frame):
        pc2.send_message(frame)
        time.sleep(0.4)

    def show(frame):
        fa(frame)
        fa(volume_frame(vol))

    def speakers_on():
        pc2.set_routing(local=True)
        pc2.speaker_power(True)
        time.sleep(0.05)
        pc2.set_parameters(vol, balance=BALANCE)
        show(source_frame(True))
        print("  waiting 8 s for the speakers to wake...", flush=True)
        time.sleep(8)
        show(source_frame(True))

    def ask():
        r = input("   1 = one speaker, 2 = both, Enter = nothing/unsure: ").strip()
        return {"1": "ANALOG (one speaker)", "2": "S/PDIF (both speakers)"}.get(r, "nothing / unsure")

    try:
        if not a.skip_check:
            print("\nStep 1: UNPLUG S/PDIF at the speakers (leave PowerLink in), then press Enter.")
            input()
        speakers_on()
        if not a.skip_check:
            got = ask()
            if not got.startswith("ANALOG"):
                print("   The marker did not work (expected one speaker). Stopping.")
                return
            print("\nStep 2: PLUG S/PDIF back in, then press Enter.")
            input()
        for name, frame in MESSAGES:
            if a.cycle:
                pc2.speaker_power(False)
                time.sleep(4)
                speakers_on()
            fa(source_frame(False))      # make it a change of source
            show(frame)
            show(frame)
            print(f"\n{time.strftime('%H:%M:%S')}  {name}: "
                  + " ".join("%02X" % b for b in frame), flush=True)
            if a.auto:
                time.sleep(a.hold)
            else:
                time.sleep(2)
                results.append((name, ask()))
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        if results:
            print("\nResults")
            for name, r in results:
                print(f"  {name:20} {r}")
        print("\nMuting and powering off.")
        try:
            fa(volume_frame(0, muted=True))
            fa(source_frame(False))
            pc2.speaker_mute(True)
            time.sleep(1.0)
            pc2.set_parameters(vol, balance=0)   # leave the balance centred
            pc2.audio_off()
            time.sleep(0.5)
        finally:
            pc2.close()


if __name__ == "__main__":
    main()
