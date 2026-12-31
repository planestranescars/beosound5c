#!/usr/bin/env python3
"""Does any PowerLink source number make the BeoLab 5 play its LINE input?

Play music, with S/PDIF and PowerLink both connected and nothing in LINE. The
script tries all 32 source numbers and asks what you hear each time:

    BOTH speakers  = S/PDIF
    ONE speaker    = analog PowerLink (the board's balance is pushed to one side)
    SILENCE        = neither: LINE, or some other input, or muted

So silence is a candidate, not proof: check it with something playing into LINE.
And if nothing is silent, LINE is not ruled out: the speakers may skip an input
that has no signal, as they do for S/PDIF.

It stops the BS5 software, and starts it again at the end.
  .venv/bin/python tools/pc/line-input-test.py [--volume 35] [--only 3,5]
      [--balance -9] [--dry-run]
Answers are saved in ~/.cache/beosound5c/line-input-test-<time>.txt
"""
import argparse
import os
import signal
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "services"))
from lib.powerlink_data import volume_frame  # noqa: E402

BALANCE = 9     # +/-9 mutes one side in the PC2 firmware
MAX_VOLUME = 60
CD = 0x12
NAMES = {0: "no source", 1: "RADIO", 3: "A.AUX", 17: "A.MEM", 18: "CD",
         19: "N.RADIO", 20: "N.MUSIC"}   # the ones tested on 2026-11-29
HEARD = {"b": "both (S/PDIF)", "o": "one (analog)", "s": "SILENT", "?": "unsure"}
SERVICE = "beosound5c"


def src(source, flag=0):
    return [0xFA, 0x38, 0xF0, source << 3, 0x40, flag << 1, 0x01]


def label(source):
    return f"source {source:2}" + (f" ({NAMES[source]})" if source in NAMES else "")


def service(action):
    return subprocess.run(["systemctl", "--user", action, SERVICE]).returncode == 0


def service_active():
    return subprocess.run(["systemctl", "--user", "is-active", "--quiet", SERVICE]).returncode == 0


def masterlink_running():
    return subprocess.run(["pgrep", "-f", r"python[^ ]* (.*/)?masterlink\.py"],
                          capture_output=True).returncode == 0


def resume_spotify():
    """Stopping the BS5 software may pause the Spotify app. Best effort."""
    try:
        subprocess.run(["gdbus", "call", "--session", "--dest", "org.mpris.MediaPlayer2.spotify",
                        "--object-path", "/org/mpris/MediaPlayer2",
                        "--method", "org.mpris.MediaPlayer2.Player.Play"],
                       capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass


def open_pc2():
    os.chdir(os.path.join(REPO, "services"))
    from masterlink import PC2Device
    pc2 = PC2Device()
    pc2.open()
    pc2.start_sniffing()
    pc2.init()
    time.sleep(0.2)
    pc2.set_address_filter()
    time.sleep(0.5)
    return pc2


class Test:
    def __init__(self, pc2, volume, balance=BALANCE):
        self.pc2, self.vol, self.balance = pc2, volume, balance

    def fa(self, frame):
        self.pc2.send_message(frame)
        time.sleep(0.4)

    def select(self, source):
        self.fa(src(0, flag=1))     # "no source" first: make it a change
        for _ in range(2):
            self.fa(src(source))
            self.fa(volume_frame(self.vol))

    def set_volume(self, volume):
        self.vol = max(5, min(MAX_VOLUME, volume))
        self.pc2.send_message([0xEB, self.vol])     # E3 only works at power-on
        self.fa(volume_frame(self.vol))
        print(f"   volume {self.vol}")

    def speakers_on(self):
        self.pc2.set_routing(local=True)
        self.pc2.speaker_power(True)
        time.sleep(0.05)
        self.pc2.set_parameters(self.vol, balance=self.balance)
        self.select(CD)
        print("Waiting 8 s for the speakers to wake...", flush=True)
        time.sleep(8)
        self.select(CD)

    def ask(self, source):
        while True:
            r = input("   b both, o one, s silent, ? unsure (+ - volume, r again, q quit): ")
            r = r.strip().lower()
            if r in HEARD:
                return r
            if r == "q":
                raise KeyboardInterrupt
            if r in ("+", "-"):
                self.set_volume(self.vol + (5 if r == "+" else -5))
            elif r == "r":
                self.select(source)

    def run(self, sources, results):
        print("\nFirst, CD, which should play S/PDIF from BOTH speakers.")
        print("Set a comfortable volume with + and -.")
        if self.ask(CD) != "b":
            print("Expected both speakers. Is the music playing? Stopping here.")
            return
        for n, source in enumerate(sources, 1):
            self.select(source)
            print(f"\n[{n}/{len(sources)}] {label(source)}", flush=True)
            time.sleep(1.5)
            heard = self.ask(source)
            note = ""
            if heard == "s":
                # Is it the source, or has the music simply stopped?
                self.select(CD)
                time.sleep(1.5)
                print("   Back on CD: the music should have returned.")
                back = self.ask(CD)
                note = "music returned on CD" if back in "bo" else "music did NOT return on CD"
            results.append((source, heard, note))

    def off(self):
        self.fa(volume_frame(0, muted=True))
        self.fa(src(0, flag=1))
        self.pc2.speaker_mute(True)
        time.sleep(1.0)
        self.pc2.set_parameters(self.vol, balance=0)    # leave the balance centred
        self.pc2.audio_off()
        time.sleep(0.5)


def save(results):
    if not results:
        return
    text = "\n".join(f"{label(s):24} {HEARD[h]}" + (f"  - {n}" if n else "") for s, h, n in results)
    print("\nResults\n" + text)
    folder = os.path.expanduser("~/.cache/beosound5c")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, time.strftime("line-input-test-%Y%m%d-%H%M%S.txt"))
    with open(path, "w") as f:
        f.write(text + "\n")
    print("Saved in", path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--volume", type=int, default=35, help=f"5 to {MAX_VOLUME}")
    ap.add_argument("--only", help="source numbers to try, such as 3,5,7")
    ap.add_argument("--balance", type=int, choices=(-9, 9), default=BALANCE,
                    help="which side the board's balance is pushed to")
    ap.add_argument("--dry-run", action="store_true", help="show the messages, send nothing")
    a = ap.parse_args(argv)
    try:
        sources = [int(s) for s in a.only.split(",")] if a.only else list(range(32))
    except ValueError:
        ap.error("--only takes numbers, such as 3,5,7")
    if any(not 0 <= s <= 31 for s in sources):
        ap.error("source numbers are 0 to 31")
    if a.dry_run:
        for s in sources:
            print(" ".join("%02X" % b for b in src(s)), label(s))
        return

    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)

    was_active = service_active()
    test, results, pc2 = None, [], None
    try:
        if was_active:
            print("Stopping the BS5 software (the BS5 screen will close)...", flush=True)
            if not service("stop"):
                sys.exit("Could not stop it.")
        if masterlink_running():
            sys.exit("masterlink.py is still running: stop run-on-pc.sh (Ctrl+C) first.")
        resume_spotify()
        pc2 = open_pc2()
        test = Test(pc2, max(5, min(MAX_VOLUME, a.volume)), a.balance)
        test.speakers_on()
        test.run(sources, results)
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        try:
            save(results)
        finally:
            try:
                if pc2:
                    print("Muting and powering the speakers off.")
                    try:
                        if test:
                            test.off()
                    finally:
                        pc2.close()
            finally:
                if was_active:
                    print("Starting the BS5 software again (Spotify restarts too).", flush=True)
                    service("start")


if __name__ == "__main__":
    main()
