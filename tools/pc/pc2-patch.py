#!/usr/bin/env python3
"""Build a PC2 firmware that presses the PC's power button on a Beo4 wake key.

Input: B&O's BLMedia.hex, version 2.36. Output: a patched Intel HEX file for
tools/pc/pc2-flash.py. See docs/pc2-firmware.md, "Ways to make the Beo4 switch
the PC on".

What it changes (version 4):

  * The polling task's power button copy (3497). It was "button out (latch bit
    F3.0) = button in (P2.2)". It becomes "button out = button in, flipped
    while a press is in progress" (FLAG == 1). Flipping, not forcing a level,
    makes the press the opposite of the resting state whichever way round the
    button is wired.

  * The USB task, where it notes that the bus has gone to sleep (0861). It
    now also clears the "a key has arrived" flag 22h.4, so only a key pressed
    after the PC went to sleep can count as a wake key. (In B&O's firmware a
    key pressed while the PC was on stays "arrived", and counts at the next
    sleep.)

  * Task 6's USB wake branch (284D). It runs when a wake key (per the PC2's
    mode) arrives while the USB bus is asleep, i.e. the PC is asleep or off.
    It now presses (FLAG = 1) for PRESS_TICKS kernel ticks, then locks out
    (FLAG = 2) for LOCKOUT_ROUNDS x LOCKOUT_TICKS ticks so that further keys
    while the PC starts can't press again, forgets those keys (22h.4), and
    carries on with the original USB wake, but without B&O's wait of up to
    48 s for the PC to answer it (2865-2880): the power button woke the PC,
    the answer never comes, and task 6 passes no Beo4 keys on while waiting.

FLAG and its counter are bytes of the chip's on-board RAM that the firmware
never uses. The P89V51RD2 has only 768 bytes of it (0000-02FF): any higher
address goes out on the board's data bus, shared with the USB chip. Version 1
put the flag at 03F0, read noise, and pressed the power button many times a
second (2026-12-18). Version 2 locked out for about 48 s, during which the
remote did nothing; version 3 locks out for about 10 s, and version 4 also
skips B&O's own wait of up to 48 s after the USB resume.

The new code sits at 4900, in free flash after the firmware (ends 48DE).

    .venv/bin/python tools/pc/pc2-patch.py ~/bm5/installers/app/BLM_FW/BLMedia.hex out.hex
"""
import argparse
import hashlib
import sys

FLAG = 0x01F0       # on-board RAM: 0 idle, 1 pressing, 2 locked out
COUNT = 0x01F1      # on-board RAM: lockout rounds left
ONBOARD_RAM_END = 0x0300
# A kernel tick is about 50 ms (measured on the board, 2026-12-18).
PRESS_TICKS = 20    # kernel ticks the button is held: about 1 s
LOCKOUT_TICKS = 0xC8  # per round; FF might mean "forever" to the kernel
LOCKOUT_ROUNDS = 1    # 1 x 200 ticks: about 10 s. Task 6 also passes the
                      # Beo4's keys on to the PC, so no key gets through
                      # until the lockout ends. Version 2 used 4 x 240
                      # (about 48 s) and the remote seemed dead after a wake.
POLL_HELPER = 0x4900
SUSPEND_HOOK = 0x4920
WAKE_BLOCK = 0x4930
END_OF_ORIGINAL = 0x48DE

# Where the original firmware is changed, and what must be there first.
SITES = {
    0x3497: bytes.fromhex('30a204' '4401' '8002' '54fe'),  # JNB P2.2,349E / ORL A,#01 / SJMP 34A0 / ANL A,#FE
    0x0861: bytes.fromhex('d235' 'e4'),                    # SETB 26h.5 / CLR A
    0x284D: bytes.fromhex('c2a5' '7f01' '120094'),         # CLR P2.5 / MOV R7,#01 / LCALL 0094
}
# Must come through untouched: the install routine that runs from the new
# image, and the bytes the install carries over.
PROTECTED = [(0x2030, 0x20EA), (0x7FF0, 0x7FF4)]


def hi(a): return a >> 8
def lo(a): return a & 0xFF


def rel(frm_next, to):
    d = to - frm_next
    assert -128 <= d <= 127, (hex(frm_next), hex(to))
    return d & 0xFF


def build_patch():
    poll_site = bytes([
        0x12, hi(POLL_HELPER), lo(POLL_HELPER),  # LCALL POLL_HELPER  (A = F3 shadow in/out)
        0x80, 0x04,                              # SJMP 34A0           (the original store)
        0x00, 0x00, 0x00, 0x00,                  # NOP x4 (unreachable)
    ])
    suspend_site = bytes([
        0x12, hi(SUSPEND_HOOK), lo(SUSPEND_HOOK),  # LCALL SUSPEND_HOOK; 0864 MOV R5,A follows
    ])
    wake_site = bytes([
        0x02, hi(WAKE_BLOCK), lo(WAKE_BLOCK),    # LJMP WAKE_BLOCK
        0x00, 0x00, 0x00, 0x00,                  # NOP x4 (unreachable)
    ])
    p = POLL_HELPER
    poll_helper = bytes([
        0xC0, 0x82,                  # PUSH DPL        the caller stores A at DPTR (00F3)
        0xC0, 0x83,                  # PUSH DPH
        0xC0, 0xE0,                  # PUSH ACC
        0x90, hi(FLAG), lo(FLAG),    # MOV DPTR,#FLAG
        0xE0,                        # MOVX A,@DPTR
        0x64, 0x01,                  # XRL A,#01       A = 0 only while pressing
        0xA2, 0xA2,                  # MOV C,P2.2      the button input
        0x70, 0x01,                  # JNZ +1          not pressing: keep it
        0xB3,                        # CPL C           pressing: flip it
        0xD0, 0xE0,                  # POP ACC
        0x92, 0xE0,                  # MOV ACC.0,C     F3.0 = result
        0xD0, 0x83,                  # POP DPH
        0xD0, 0x82,                  # POP DPL
        0x22,                        # RET
    ])
    suspend_hook = bytes([
        0xD2, 0x35,                  # SETB 26h.5      (the original: bus asleep)
        0xC2, 0x14,                  # CLR 22h.4       forget keys from before the sleep
        0xE4,                        # CLR A           (the original)
        0x22,                        # RET
    ])
    # Task-level code (reached by a jump, not a call): the kernel's wait
    # (LCALL 0094) only saves the return address of the wait itself, so it
    # must not be called from inside a subroutine. Registers don't survive a
    # wait (the tasks share them), so the lockout counter lives in RAM.
    w = WAKE_BLOCK
    loop = w + 0x17
    wake_block = bytes([
        0x90, hi(FLAG), lo(FLAG),    # +00 MOV DPTR,#FLAG
        0x74, 0x01,                  # +03 MOV A,#01
        0xF0,                        # +05 MOVX @DPTR,A    press
        0x7F, PRESS_TICKS,           # +06 MOV R7,#PRESS_TICKS
        0x12, 0x00, 0x94,            # +08 LCALL 0094      wait
        0x90, hi(FLAG), lo(FLAG),    # +0B MOV DPTR,#FLAG
        0x74, 0x02,                  # +0E MOV A,#02
        0xF0,                        # +10 MOVX @DPTR,A    release; locked out
        0x90, hi(COUNT), lo(COUNT),  # +11 MOV DPTR,#COUNT
        0x74, LOCKOUT_ROUNDS,        # +14 MOV A,#rounds
        0xF0,                        # +16 MOVX @DPTR,A
        0x7F, LOCKOUT_TICKS,         # +17 loop: MOV R7,#LOCKOUT_TICKS
        0x12, 0x00, 0x94,            # +19 LCALL 0094      wait
        0x90, hi(COUNT), lo(COUNT),  # +1C MOV DPTR,#COUNT
        0xE0,                        # +1F MOVX A,@DPTR
        0x14,                        # +20 DEC A
        0xF0,                        # +21 MOVX @DPTR,A
        0x70, rel(w + 0x24, loop),   # +22 JNZ loop
        0x90, hi(FLAG), lo(FLAG),    # +24 MOV DPTR,#FLAG
        0xE4,                        # +27 CLR A
        0xF0,                        # +28 MOVX @DPTR,A    lockout over
        0xC2, 0x14,                  # +29 CLR 22h.4       forget keys from the lockout
        0xC2, 0xA5,                  # +2B CLR P2.5        } the three instructions
        0x7F, 0x01,                  # +2D MOV R7,#01      } the jump replaced
        0x12, 0x00, 0x94,            # +2F LCALL 0094      }
        # The original 2854-2864: send the USB resume, then the USB chip on.
        0x12, 0x48, 0xC6,            # +32 LCALL 48C6      USB chip: send resume
        0x7F, 0x01,                  # +35 MOV R7,#01
        0x12, 0x00, 0x94,            # +37 LCALL 0094      wait
        0xD2, 0xA5,                  # +3A SETB P2.5
        0x7F, 0x01,                  # +3C MOV R7,#01
        0x12, 0x00, 0x94,            # +3E LCALL 0094      wait
        0xC2, 0x35,                  # +41 CLR 26h.5       bus awake
        # Not the original 2865-2880, which waits up to 4 x 240 ticks (about
        # 48 s) for the PC to answer the resume. The power button woke this
        # PC, so the answer never comes, and task 6 passes no keys on while
        # it waits. Go straight on to what follows that wait.
        0x02, 0x28, 0x81,            # +43 LJMP 2881
    ])
    assert len(poll_helper) <= SUSPEND_HOOK - POLL_HELPER
    assert len(suspend_hook) <= WAKE_BLOCK - SUSPEND_HOOK
    return {0x3497: poll_site, 0x0861: suspend_site, 0x284D: wake_site,
            POLL_HELPER: poll_helper, SUSPEND_HOOK: suspend_hook, WAKE_BLOCK: wake_block}


def read_hex(path):
    data, base = {}, 0
    for n, line in enumerate(open(path), 1):
        line = line.strip()
        if not line.startswith(':'):
            continue
        rec = bytes.fromhex(line[1:])
        if sum(rec) & 0xFF:
            sys.exit(f"{path}:{n}: bad checksum")
        count, addr, kind = rec[0], rec[1] << 8 | rec[2], rec[3]
        if kind == 0:
            for i, b in enumerate(rec[4:4 + count]):
                data[base + addr + i] = b
        elif kind in (2, 4):
            base = (rec[4] << 8 | rec[5]) << (4 if kind == 2 else 16)
        elif kind == 1:
            break
    return data


def write_hex(path, data):
    with open(path, 'w') as f:
        addrs = sorted(data)
        i = 0
        while i < len(addrs):
            start = addrs[i]
            run = [data[start]]
            while (i + len(run) < len(addrs) and len(run) < 16
                   and addrs[i + len(run)] == start + len(run)):
                run.append(data[start + len(run)])
            rec = bytes([len(run), hi(start), lo(start), 0]) + bytes(run)
            f.write(':' + (rec + bytes([-sum(rec) & 0xFF])).hex().upper() + '\n')
            i += len(run)
        f.write(':00000001FF\n')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('original', help="B&O's BLMedia.hex (2.36)")
    ap.add_argument('output', help='patched Intel HEX to write')
    args = ap.parse_args()

    for name, addr in (('FLAG', FLAG), ('COUNT', COUNT)):
        if not 0x0187 <= addr < ONBOARD_RAM_END:
            sys.exit(f"{name} {addr:04X} must be in the chip's free on-board RAM (0187-02FF)")
    image = read_hex(args.original)
    if max(image) != END_OF_ORIGINAL:
        sys.exit(f"unexpected image end {max(image):04X}: not BLMedia 2.36?")
    for site, want in SITES.items():
        got = bytes(image.get(site + i, 0xFF) for i in range(len(want)))
        if got != want:
            sys.exit(f"{site:04X}: found {got.hex()}, expected {want.hex()}: wrong firmware?")

    patched = dict(image)
    for addr, code in build_patch().items():
        for i, b in enumerate(code):
            a = addr + i
            if addr >= 0x4900 and a in image:
                sys.exit(f"{a:04X} is part of the original firmware")
            patched[a] = b

    for s, e in PROTECTED:
        if any(patched.get(a) != image.get(a) for a in range(s, e)):
            sys.exit(f"protected range {s:04X}-{e - 1:04X} changed")
    changed = sorted(a for a in patched if patched[a] != image.get(a))
    write_hex(args.output, patched)
    digest = hashlib.sha256(bytes(patched.get(a, 0xFF) for a in range(0x8000))).hexdigest()
    print(f"wrote {args.output}: {len(changed)} bytes changed or added, "
          f"{min(changed):04X}-{max(changed):04X}; image sha256 {digest[:16]}")


if __name__ == '__main__':
    main()
