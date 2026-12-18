#!/usr/bin/env python3
"""Build a PC2 firmware that presses the PC's power button on a Beo4 wake key.

Input: B&O's BLMedia.hex, version 2.36. Output: a patched Intel HEX file for
tools/pc/pc2-flash.py. See docs/pc2-firmware.md, "Ways to make the Beo4 switch
the PC on".

What it changes (version 6; diagnostics below):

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
ASLEEP = 0x01F2     # on-board RAM: 1 from the USB bus going to sleep until
                    # the PC next sends the PC2 a message (version 6)
POLL_HELPER = 0x4900
RESUME_HOOK = 0x4980
DIAG = 0x4A00
SUSPEND_HOOK = 0x4B00
HOST_HOOK = 0x4B40
WAKE_BLOCK = 0x4C00
TASK6_HOOK = 0x4C80
END_OF_ORIGINAL = 0x48DE

# Diagnostics (version 5): counters in free on-board RAM, read over USB with
# the new opcode 1F (frame 60 02 1F pp 61, pp = page 0-3, FF = clear them
# and read page 0). The reply is 60 05 1F + the page's 4 bytes + 61: 8 bytes,
# the most the firmware's own replies put in that buffer. Page p is
# 0200+4p to 0203+4p. All counters wrap at 256.
DIAG_OPCODE = 0x1F
DIAG_BASE = 0x0200
#   0200 USB bus went to sleep (USB task, 0861)
#   0201 USB bus woke (USB task, 0871)
#   0202 task 6 ran (2840)
#   0203 ... with the bus asleep (26h.5), so it checked for a wake key
#   0204 the last check's result (38E5: 0 no, 1 wake, 2 other)
#   0205 power button presses done (the wake block, at its end)
#   0206 the last check's device type (XRAM 00C9)
#   0207 the last check's key (XRAM 00CC)
#   0208 the last check's PC2 mode (XRAM 017B)
#   0209 flags when read: bit0 26h.5 bus asleep, bit1 22h.4 key arrived,
#        bit2 P2.5, bit3 P2.2 button in, bit4 26h.4
#   020A-020E how many checks returned 0, 1, 2, 3, 4
#   020F the event log's last slot (0-31)
#   0210-022F the event log (version 6), oldest first after the last slot:
#        10 bus went to sleep          20 bus woke
#        3x task 6 ran: x bit0 = bus asleep (26h.5), bit1 = PC asleep (ASLEEP)
#        4r the wake key check said r  50 power button pressed
#        60 the PC's first message after a sleep (clears ASLEEP)
#   The readout covers pages 0-15: 0200-023F.

# Where the original firmware is changed, and what must be there first.
SITES = {
    0x3497: bytes.fromhex('30a204' '4401' '8002' '54fe'),  # JNB P2.2,349E / ORL A,#01 / SJMP 34A0 / ANL A,#FE
    0x0861: bytes.fromhex('d235' 'e4'),                    # SETB 26h.5 / CLR A
    0x284D: bytes.fromhex('c2a5' '7f01' '120094'),         # CLR P2.5 / MOV R7,#01 / LCALL 0094
    0x0871: bytes.fromhex('c235' '7d10'),                  # CLR 26h.5 / MOV R5,#10
    0x2840: bytes.fromhex('203502' '01d7'),                # JB 26h.5,2845 / AJMP 28D7
    0x0FD2: bytes.fromhex('d2aa' '7dfe'),                  # SETB IE.2 / MOV R5,#FE
    0x08C3: bytes.fromhex('78c0' '7602'),                  # MOV R0,#C0 / MOV @R0,#02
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


def inc(addr):
    """Add one to an on-board RAM byte. Uses A and DPTR."""
    assert DIAG_BASE <= addr < DIAG_BASE + 0x10
    return [0x90, hi(addr), lo(addr), 0xE0, 0x04, 0xF0]  # MOV DPTR / MOVX A / INC A / MOVX


def log(code=None):
    """Append an event to the log at 0210-022F. With no code, logs A.
    Uses A, DPTR (and B when logging A)."""
    keep = [0xF5, 0xF0] if code is None else []          # MOV B,A
    put = [0xE5, 0xF0] if code is None else [0x74, code]  # MOV A,B / MOV A,#code
    return keep + [
        0x90, hi(DIAG_BASE + 0x0F), lo(DIAG_BASE + 0x0F),  # MOV DPTR,#020F
        0xE0, 0x04, 0x54, 0x1F, 0xF0,                      # next slot, 0-31
        0x24, 0x10, 0xF5, 0x82,                            # DPL = 10 + slot
    ] + put + [0xF0]                                       # MOVX @DPTR,A


def set_asleep(v):
    return [0x90, hi(ASLEEP), lo(ASLEEP), 0x74, v, 0xF0]


def copy(src, dst):
    """Copy an external RAM byte into a diagnostic byte. Uses A and DPTR."""
    return [0x90, hi(src), lo(src), 0xE0, 0x90, hi(dst), lo(dst), 0xF0]


def asm(base, items):
    """Bytes with labels: ('label', name) marks a place, ('rel', name) is a
    one-byte relative jump to it, counted from the byte after."""
    labels, pc = {}, base
    for it in items:
        if isinstance(it, tuple) and it[0] == 'label':
            labels[it[1]] = pc
        else:
            pc += 1
    out = []
    for it in items:
        if isinstance(it, tuple) and it[0] == 'label':
            continue
        if isinstance(it, tuple):
            out.append(rel(base + len(out) + 1, labels[it[1]]))
        else:
            out.append(it)
    return bytes(out)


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
        *set_asleep(1),              #                 the PC is asleep
        *inc(DIAG_BASE + 0),         #                 count it
        *log(0x10),
        0xE4,                        # CLR A           (the original)
        0x22,                        # RET
    ])
    # USB task, a message from the PC (08C3): the PC is awake. Version 6.
    # The USB chip's own "bus woke" (0871) also comes partway through a
    # longer sleep of this PC, so it can't be trusted to mean that.
    host_site = bytes([0x12, hi(HOST_HOOK), lo(HOST_HOOK), 0x00])
    host_hook = asm(HOST_HOOK, [
        0x78, 0xC0, 0x76, 0x02,          # MOV R0,#C0 / MOV @R0,#02  (the original)
        0x90, hi(ASLEEP), lo(ASLEEP),
        0xE0,                            # MOVX A,@DPTR
        0x60, ('rel', 'done'),           # JZ done
        *set_asleep(0),
        *log(0x60),
        ('label', 'done'),
        0x22,                            # RET
    ])
    # Task-level code (reached by a jump, not a call): the kernel's wait
    # (LCALL 0094) only saves the return address of the wait itself, so it
    # must not be called from inside a subroutine. Registers don't survive a
    # wait (the tasks share them), so the lockout counter lives in RAM.
    w = WAKE_BLOCK
    loop = w + 0x17
    wake_block = asm(WAKE_BLOCK, [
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
        # Version 6: if the USB chip already thinks the bus is awake (it can,
        # partway through a sleep), don't send it a resume.
        0x30, 0x35, ('rel', 'awake'),    # JNB 26h.5,awake
        0xC2, 0xA5,                  #     CLR P2.5        } the three instructions
        0x7F, 0x01,                  # +2D MOV R7,#01      } the jump replaced
        0x12, 0x00, 0x94,            # +2F LCALL 0094      }
        # The original 2854-2864: send the USB resume, then the USB chip on.
        0x12, 0x48, 0xC6,            # +32 LCALL 48C6      USB chip: send resume
        0x7F, 0x01,                  # +35 MOV R7,#01
        0x12, 0x00, 0x94,            # +37 LCALL 0094      wait
        0xD2, 0xA5,                  # +3A SETB P2.5
        0x7F, 0x01,                  # +3C MOV R7,#01
        0x12, 0x00, 0x94,            # +3E LCALL 0094      wait
        ('label', 'awake'),
        0xC2, 0x35,                  #     CLR 26h.5       bus awake
        *set_asleep(0),
        *inc(DIAG_BASE + 5),         #                     count the press
        *log(0x50),
        # Not the original 2865-2880, which waits up to 4 x 240 ticks (about
        # 48 s) for the PC to answer the resume. The power button woke this
        # PC, so the answer never comes, and task 6 passes no keys on while
        # it waits. Go straight on to what follows that wait.
        0x02, 0x28, 0x81,            #     LJMP 2881
    ])
    # USB task, bus woke (0871): the original two instructions, and a count.
    resume_site = bytes([0x12, hi(RESUME_HOOK), lo(RESUME_HOOK), 0x00])  # LCALL; NOP
    resume_hook = bytes([
        0xC2, 0x35,                  # CLR 26h.5       (the original)
        *inc(DIAG_BASE + 1),
        *log(0x20),
        0x7D, 0x10,                  # MOV R5,#10      (the original)
        0x22,                        # RET
    ])
    # Task 6 (2840), task level: count runs, and record each wake key check.
    task6_site = bytes([0x02, hi(TASK6_HOOK), lo(TASK6_HOOK), 0x00, 0x00])
    task6_hook = asm(TASK6_HOOK, [
        *inc(DIAG_BASE + 2),
        0x90, hi(ASLEEP), lo(ASLEEP),
        0xE0,                            # MOVX A,@DPTR    PC asleep (0/1)
        0x23,                            # RL A            to bit 1
        0xA2, 0x35, 0x92, 0xE0,          # MOV C,26h.5 / MOV ACC.0,C
        0x44, 0x30,                      # ORL A,#30
        *log(),
        0xE5, 0xF0,                      # MOV A,B         the flags again
        0x54, 0x03,                      # ANL A,#03       bus asleep or PC asleep
        0x70, ('rel', 'asleep'),         # JNZ asleep      (version 5: JB 26h.5)
        0x02, 0x28, 0xD7,                # LJMP 28D7       (the original AJMP)
        ('label', 'asleep'),
        *inc(DIAG_BASE + 3),
        0x12, 0x38, 0xE5,                # LCALL 38E5      the wake key check: R7
        0x90, hi(DIAG_BASE + 4), lo(DIAG_BASE + 4),
        0xEF, 0xF0,                      # MOV A,R7 / MOVX @DPTR,A
        *copy(0x00C9, DIAG_BASE + 6),
        *copy(0x00CC, DIAG_BASE + 7),
        *copy(0x017B, DIAG_BASE + 8),
        0xEF,                            # MOV A,R7
        0x24, lo(DIAG_BASE + 0x0A),      # ADD A,#0A       count by result
        0xF5, 0x82,                      # MOV DPL,A
        0x75, 0x83, hi(DIAG_BASE),       # MOV DPH,#02
        0xE0, 0x04, 0xF0,                # MOVX A,@DPTR / INC A / MOVX @DPTR,A
        0xEF, 0x44, 0x40,                # MOV A,R7 / ORL A,#40
        *log(),
        0x02, 0x28, 0x48,                # LJMP 2848       MOV A,R7 / XRL A,#01 ...
    ])
    # USB task, an opcode with object 1B-1F (0FD2): ours is 1F; others go on to
    # the original "unknown" reply (60 01 17 61).
    diag_site = bytes([0x02, hi(DIAG), lo(DIAG), 0x00])
    diag = asm(DIAG, [
        0xD2, 0xAA,                      # SETB IE.2       (the original)
        0x7D, 0xFE,                      # MOV R5,#FE      (the original)
        0xE5, 0x45,                      # MOV A,45h       the opcode's object
        0xB4, DIAG_OPCODE, ('rel', 'not_ours'),
        0x7F, 0x0C,                      # MOV R7,#0C      wait until a reply can go,
        0x12, 0x00, 0x5B,                # LCALL 005B      as the original does
        0x20, 0x3C, ('rel', 'go'),       # JB 27h.4,go
        0x02, 0x08, 0x21,                # LJMP 0821       timed out: give up
        ('label', 'go'),
        0x78, 0x83, 0xE6,                # MOV R0,#83 / MOV A,@R0   the page
        0xB4, 0xFF, ('rel', 'page'),     # CJNE A,#FF,page
        0x90, hi(DIAG_BASE), lo(DIAG_BASE),
        0x7E, 0x40,                      # MOV R6,#64      counters and event log
        0xE4,                            # CLR A
        ('label', 'clear'),
        0xF0, 0xA3,                      # MOVX @DPTR,A / INC DPTR
        0xDE, ('rel', 'clear'),          # DJNZ R6,clear   (A = 0: page 0)
        ('label', 'page'),
        0xFE,                            # MOV R6,A        the page
        0xE4,                            # CLR A           flags, as now
        0xA2, 0x35, 0x92, 0xE0,          # MOV C,26h.5 / MOV ACC.0,C
        0xA2, 0x14, 0x92, 0xE1,          # MOV C,22h.4 / MOV ACC.1,C
        0xA2, 0xA5, 0x92, 0xE2,          # MOV C,P2.5  / MOV ACC.2,C
        0xA2, 0xA2, 0x92, 0xE3,          # MOV C,P2.2  / MOV ACC.3,C
        0xA2, 0x34, 0x92, 0xE4,          # MOV C,26h.4 / MOV ACC.4,C
        0x90, hi(DIAG_BASE + 9), lo(DIAG_BASE + 9),
        0xF0,                            # MOVX @DPTR,A
        0xEE,                            # MOV A,R6
        0x54, 0x0F,                      # ANL A,#0F       pages 0-15
        0x75, 0xF0, 0x04,                # MOV B,#04
        0xA4,                            # MUL AB
        0xF5, 0x82,                      # MOV DPL,A
        0x75, 0x83, hi(DIAG_BASE),       # MOV DPH,#02
        0x78, 0xC2,                      # MOV R0,#C2      the reply buffer
        0x76, 0x60, 0x08,                # 60
        0x76, 0x05, 0x08,                # length: opcode + 4 bytes
        0x76, DIAG_OPCODE,               # 1F
        0x7E, 0x04,                      # MOV R6,#04
        ('label', 'copy'),
        0x08,                            # INC R0
        0xE0, 0xF6, 0xA3,                # MOVX A,@DPTR / MOV @R0,A / INC DPTR
        0xDE, ('rel', 'copy'),           # DJNZ R6,copy
        0x08, 0x76, 0x61,                # 61
        0x7B, 0x00, 0x7A, 0x00, 0x79, 0xC2,   # R3:R2:R1 = the buffer (idata C2)
        0x7D, 0x08,                      # MOV R5,#08      8 bytes
        0x7F, 0x03,                      # MOV R7,#03      as every 60..61 reply
        0x12, 0x39, 0xC3,                # LCALL 39C3      send
        0x02, 0x08, 0x21,                # LJMP 0821       back to the USB task's loop
        ('label', 'not_ours'),
        0x02, 0x0F, 0xD6,                # LJMP 0FD6       the original "unknown" reply
    ])
    blocks = {POLL_HELPER: poll_helper, SUSPEND_HOOK: suspend_hook, WAKE_BLOCK: wake_block,
              RESUME_HOOK: resume_hook, TASK6_HOOK: task6_hook, DIAG: diag,
              HOST_HOOK: host_hook}
    spans = sorted((a, a + len(b)) for a, b in blocks.items())
    for (a, e), (b, _) in zip(spans, spans[1:]):
        assert e <= b, f"block at {a:04X} runs into {b:04X}"
    assert spans[-1][1] <= 0x7FF0
    return {0x3497: poll_site, 0x0861: suspend_site, 0x284D: wake_site,
            0x0871: resume_site, 0x2840: task6_site, 0x0FD2: diag_site,
            0x08C3: host_site, **blocks}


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

    for name, addr in (('FLAG', FLAG), ('COUNT', COUNT),
                       ('ASLEEP', ASLEEP), ('DIAG_BASE', DIAG_BASE),
                       ('DIAG end', DIAG_BASE + 0x3F)):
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
