#!/usr/bin/env python3
"""Watch every BS5 port pin through the panel's service command 0C.

Phase 1 (baseline, nobody touches the panel), then phase 2 (Beo4 keys).
Prints the pins that changed in each phase. Read-only.
"""
import sys
import time

import hid

PORTS = {1: "P1", 2: "P3", 3: "P4", 4: "P7", 5: "P9", 6: "PA", 7: "PB",
         8: "PC", 9: "PD", 10: "PE", 11: "PF", 12: "PG"}
BASE, PRESS = float(sys.argv[1]), float(sys.argv[2])

d = hid.device()
d.open(0x0CD4, 0x1112)


def read(n):
    d.send_feature_report(bytes([0x00, 0x0C, n]) + bytes(31))
    r = d.get_feature_report(0x00, 33)
    assert r[1] == 0x0B and r[2] == n, bytes(r[:4]).hex()
    return r[3]


def watch(seconds, label):
    first = {n: read(n) for n in PORTS}
    changed = {n: 0 for n in PORTS}       # bits seen different from first
    count = {n: [0] * 8 for n in PORTS}   # samples per bit that differed
    samples = 0
    end = time.time() + seconds
    while time.time() < end:
        for n in PORTS:
            v = read(n)
            x = v ^ first[n]
            changed[n] |= x
            for b in range(8):
                if x >> b & 1:
                    count[n][b] += 1
        samples += 1
    print(f"{label}: {samples} rounds ({samples / seconds:.0f} per second per port)")
    for n in PORTS:
        print(f"  {PORTS[n]}: start {first[n]:08b}" + (
            "  changed bits " + ", ".join(f"{b} ({count[n][b]}x)" for b in range(8) if changed[n] >> b & 1)
            if changed[n] else ""))
    return changed


print(f"BASELINE {BASE:.0f} s: don't touch anything", flush=True)
a = watch(BASE, "baseline")
print(f"PRESS BEO4 KEYS NOW for {PRESS:.0f} s", flush=True)
b = watch(PRESS, "beo4 keys")
d.close()
print("only while pressing:")
for n in PORTS:
    only = b[n] & ~a[n]
    if only:
        print(f"  {PORTS[n]} bits {[x for x in range(8) if only >> x & 1]}")
if not any(b[n] & ~a[n] for n in PORTS):
    print("  nothing")
