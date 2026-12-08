#!/usr/bin/env python3
"""PowerLink variant test: tries the documented PC2 settings we have not tried yet,
one at a time, and waits for Enter between them so you can listen.

Each variant: speakers off -> F6 option telegram -> routing (E7/E5) -> power on
(EA FF, EA 81, as libpc2/B&O do) -> E3 volume 30 -> volume stepped 30 -> 60 -> 30
slowly (listen for the faint clicks the old BeoMaster made) -> wait.

Only values documented in libpc2 are sent. Never E7 FF (reboots the PC2).
Stop run-on-pc.sh first; have a track playing into the board's S/PDIF input.
Run:  .venv/bin/python tools/pc/powerlink-variants.py
"""
import os
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "services"))
os.chdir(os.path.join(REPO, "services"))
from masterlink import PC2Device  # noqa: E402

# F6 option telegrams, from libpc2 PC2Device::send_option (BeoIpcML SystemConfiguration):
#   4 = "A.OPT=1 (A-master)", 5 = "A.OPT=0 (A-master)" (what this repo always sends)
OPT = {
    4: [0xF6, 0x10, 0xC1, 0x80, 0x83, 0x04, 0x00, 0x00],
    5: [0xF6, 0x10, 0xC1, 0x80, 0x83, 0x05, 0x00, 0x00],
}
# E5 byte 0 (local output): 01 = PC input, 04 = Masterlink, 03 = both
VARIANTS = [
    ("A", 5, 0x01, "current setup (A.OPT=0, local=PC) - baseline, expect silence"),
    ("B", 4, 0x01, "A.OPT=1 (normal standalone A-master), local=PC"),
    ("C", 4, 0x03, "A.OPT=1, local=PC+Masterlink"),
    ("D", 4, 0x04, "A.OPT=1, local=Masterlink"),
    ("E", 5, 0x03, "A.OPT=0, local=PC+Masterlink"),
]


def off(pc2):
    pc2.send_message([0xE7, 0x01])
    time.sleep(0.02)
    pc2.send_message([0xE5, 0x00, 0x00, 0x00, 0x01])
    time.sleep(0.05)
    pc2.speaker_power(False)
    time.sleep(1.0)


def ramp(pc2, start, stop):
    step = 1 if stop > start else -1
    cmd = [0xEB, 0x80] if step > 0 else [0xEB, 0x81]
    for _ in range(abs(stop - start)):
        pc2.send_message(cmd)
        time.sleep(0.25)   # slow, so individual clicks are audible


def run_variant(pc2, name, opt, local, desc):
    print(f"\n=== Variant {name}: {desc}")
    print(f"    sending F6 cfg={opt:02X}, E7 00, E5 {local:02X} 00 00 00, power on, vol 30")
    off(pc2)
    pc2.send_message(OPT[opt])
    time.sleep(0.3)
    pc2.send_message([0xE7, 0x00])
    time.sleep(0.02)
    pc2.send_message([0xE5, local, 0x00, 0x00, 0x00])
    time.sleep(0.1)
    pc2.speaker_power(True)
    time.sleep(0.05)
    pc2.set_parameters(30)
    time.sleep(2)
    print("    ramping volume 30 -> 60 (listen for clicks / music)...")
    ramp(pc2, 30, 60)
    time.sleep(4)
    print("    ramping volume 60 -> 30 ...")
    ramp(pc2, 60, 30)


def main():
    pc2 = PC2Device()
    pc2.sniff_mode = True
    pc2.open()
    pc2.start_sniffing()
    pc2.init()
    time.sleep(0.5)
    try:
        for v in VARIANTS:
            run_variant(pc2, *v)
            ans = input(f"    Variant {v[0]}: heard music (m), clicks only (c), nothing (Enter)? ").strip().lower()
            print(f"    RESULT {v[0]}: {'MUSIC' if ans.startswith('m') else 'CLICKS' if ans.startswith('c') else 'nothing'}")
            if ans.startswith("m"):
                print("    Found it - stopping here (speakers left ON). Ctrl+C or Enter to power off.")
                input()
                break
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        print("\nPowering speakers off and restoring option 5.")
        off(pc2)
        pc2.send_message(OPT[5])
        time.sleep(0.3)
        pc2.close()


if __name__ == "__main__":
    main()
