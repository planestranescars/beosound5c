#!/usr/bin/env python3
"""Build a PC2 firmware that presses the PC's power button on a Beo4 wake key.

Input: B&O's BLMedia.hex, version 2.36. Output: a patched Intel HEX file for
tools/pc/pc2-flash.py. See docs/pc2-firmware.md, "Ways to make the Beo4 switch
the PC on".

What it changes (version 7; diagnostics below):

  * The polling task's power button copy (3497) does the whole wake. That task
    runs every kernel tick or two and never waits for the USB, so it keeps
    running while the PC sleeps. Each pass, if the PC is asleep (ASLEEP) and
    a key has arrived (22h.4) that the firmware's own wake key check (38E5,
    per the PC2's mode) accepts, it presses the button: button out (latch bit
    F3.0) = button in (P2.2), flipped, for PRESS_POLLS passes; then it locks
    out for LOCKOUT_POLLS passes so keys while the PC starts can't press
    again, and forgets those keys. Flipping, not forcing a level, makes the
    press the opposite of the resting state whichever way round the button is
    wired.

  * ASLEEP (version 6) is set where the USB task notes that the bus has gone to
    sleep (0861), and cleared only when the PC next sends the PC2 a message
    (08C3). The suspend hook also clears 22h.4, so only a key pressed after the
    PC went to sleep counts.

  * Task 6 (2840) no longer wakes anything. With the PC or the bus asleep it
    runs the wake key check, and for a wake key goes straight back to waiting
    (2839), leaving the key to the polling task; other keys go on as before.
    B&O's own wake branch (284D: a USB resume, then up to 48 s waiting for the
    PC to answer) is no longer reached.

Why versions 2-6 failed: task 6 also sends the PC reports over USB, and before
each it waits with no time limit (FF) for the USB chip's "buffer free" signal
(16 places, 28E3-2C78). While the PC sleeps that never comes, so if task 6 had
anything to send once the PC stopped reading, it stayed stuck there and never
saw a wake key. Short sleeps often worked; longer ones mostly didn't.

FLAG, COUNT, ASLEEP and the other new bytes are in the chip's on-board RAM
that the firmware never uses. The P89V51RD2 has only 768 bytes of it
(0000-02FF): any higher address goes out on the board's data bus, shared with
the USB chip. Version 1 put the flag at 03F0, read noise, and pressed the
power button many times a second (2026-12-18).

The new code sits at 4980 onwards, in free flash after the firmware (ends 48DE).

    .venv/bin/python tools/pc/pc2-patch.py ~/bm5/installers/app/BLM_FW/BLMedia.hex out.hex
"""
import argparse
import hashlib
import sys

FLAG = 0x01F0       # on-board RAM: 0 idle, 1 pressing, 2 locked out
COUNT = 0x01F1      # on-board RAM: polling passes left in this state
ONBOARD_RAM_END = 0x0300
# The polling task's pass is 1-2 kernel ticks of about 50 ms (measured on the
# board, 2026-12-18).
PRESS_POLLS = 14      # the press: about 0.7-1.4 s
LOCKOUT_POLLS = 150   # then no press for about 7-15 s
RESULT = 0x01F3     # on-board RAM: the polling task's last wake key check
SAVE_R7 = 0x01F4    # on-board RAM: R7 kept over the check
ASLEEP = 0x01F2     # on-board RAM: 1 from the USB bus going to sleep until
                    # the PC next sends the PC2 a message (version 6)
POLL_HELPER = 0x4D00
RESUME_HOOK = 0x4980
DIAG = 0x4A00
SUSPEND_HOOK = 0x4B00
HOST_HOOK = 0x4B40
TASK6_HOOK = 0x4C80
SLEEP_WATCH = 0x4E00
SLEEP_START = 0x4E60
IR_HOOK = 0x4EC0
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
#        7p P2.7 (power good) is p: at the sleep's start, then on each change
#   Version 7.1, while the PC sleeps (all zeroed when the bus goes to sleep):
#   0230-0231 polling passes since the sleep began (low byte first)
#   0232      IR telegrams decoded (1233), 0233-0234 the pass count at the last
#   0235      P2.7 now, 0236-0237 the pass count at its last change
#   0238-0239 the last telegram's device (00C9) and key (00CC)
#   023A      the audio task's power state (00E3)
#   The readout covers pages 0-15: 0200-023F.

# Where the original firmware is changed, and what must be there first.
SITES = {
    0x3497: bytes.fromhex('30a204' '4401' '8002' '54fe'),  # JNB P2.2,349E / ORL A,#01 / SJMP 34A0 / ANL A,#FE
    0x0861: bytes.fromhex('d235' 'e4'),                    # SETB 26h.5 / CLR A
    0x0871: bytes.fromhex('c235' '7d10'),                  # CLR 26h.5 / MOV R5,#10
    0x2840: bytes.fromhex('203502' '01d7'),                # JB 26h.5,2845 / AJMP 28D7
    0x0FD2: bytes.fromhex('d2aa' '7dfe'),                  # SETB IE.2 / MOV R5,#FE
    0x08C3: bytes.fromhex('78c0' '7602'),                  # MOV R0,#C0 / MOV @R0,#02
    0x1233: bytes.fromhex('d214' '75170e'),                # SETB 22h.4 / MOV 17h,#0E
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
    assert DIAG_BASE <= addr < DIAG_BASE + 0x40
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
    poll_helper = asm(POLL_HELPER, [
        # Called from 3497 with A = the F3 latch's shadow; returns it with bit 0
        # (button out) set, and DPTR = 00F3 for the caller's store. No waits.
        0xC0, 0xE0,                      # PUSH ACC
        0x12, hi(SLEEP_WATCH), lo(SLEEP_WATCH),  # version 7.1: log only
        0x90, hi(FLAG), lo(FLAG), 0xE0,  # A = FLAG
        0x70, ('rel', 'busy'),           # JNZ busy        pressing or locked out
        0x90, hi(ASLEEP), lo(ASLEEP), 0xE0,
        0x60, ('rel', 'out'),            # JZ out          the PC is awake
        0x30, 0x14, ('rel', 'out'),      # JNB 22h.4,out   no key
        0xEF,                            # MOV A,R7        keep R7 (the check sets it)
        0x90, hi(SAVE_R7), lo(SAVE_R7), 0xF0,
        0x12, 0x38, 0xE5,                # LCALL 38E5      the wake key check: R7
        0xEF,                            # MOV A,R7
        0x90, hi(RESULT), lo(RESULT), 0xF0,
        0x90, hi(SAVE_R7), lo(SAVE_R7), 0xE0,
        0xFF,                            # MOV R7,A        R7 back
        0x90, hi(RESULT), lo(RESULT), 0xE0,
        0xB4, 0x01, ('rel', 'out'),      # CJNE A,#01,out  not a wake key
        0xC2, 0x14,                      # CLR 22h.4       the key is used
        0x90, hi(COUNT), lo(COUNT), 0x74, PRESS_POLLS, 0xF0,
        0x90, hi(FLAG), lo(FLAG), 0x74, 0x01, 0xF0,     # FLAG = 1: press
        *inc(DIAG_BASE + 5),
        *log(0x50),
        0x80, ('rel', 'out'),            # SJMP out
        ('label', 'busy'),
        0x90, hi(COUNT), lo(COUNT),
        0xE0, 0x14, 0xF0,                # COUNT -= 1
        0x70, ('rel', 'out'),            # JNZ out
        0x90, hi(FLAG), lo(FLAG), 0xE0,
        0xB4, 0x01, ('rel', 'unlock'),   # CJNE A,#01,unlock
        0x74, 0x02, 0xF0,                # FLAG = 2: released, locked out
        0x90, hi(COUNT), lo(COUNT), 0x74, LOCKOUT_POLLS, 0xF0,
        0x80, ('rel', 'out'),            # SJMP out
        ('label', 'unlock'),
        0xE4, 0xF0,                      # FLAG = 0
        0xC2, 0x14,                      # CLR 22h.4       forget keys from the lockout
        ('label', 'out'),
        0x90, hi(FLAG), lo(FLAG), 0xE0,
        0x64, 0x01,                      # XRL A,#01       0 only while pressing
        0xA2, 0xA2,                      # MOV C,P2.2      the button input
        0x70, 0x01,                      # JNZ +1          not pressing: keep it
        0xB3,                            # CPL C           pressing: flip it
        0xD0, 0xE0,                      # POP ACC
        0x92, 0xE0,                      # MOV ACC.0,C     F3.0 = result
        0x90, 0x00, 0xF3,                # MOV DPTR,#00F3  for the caller's store
        0x22,                            # RET
    ])
    suspend_hook = bytes([
        0xD2, 0x35,                  # SETB 26h.5      (the original: bus asleep)
        0xC2, 0x14,                  # CLR 22h.4       forget keys from before the sleep
        *set_asleep(1),              #                 the PC is asleep
        *inc(DIAG_BASE + 0),         #                 count it
        *log(0x10),
        0x12, hi(SLEEP_START), lo(SLEEP_START),  # version 7.1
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
        0xEF,                            # MOV A,R7
        0xB4, 0x01, ('rel', 'other'),    # CJNE A,#01,other
        0x02, 0x28, 0x39,                # LJMP 2839       a wake key: leave it to the
                                         #                 polling task, wait for the next
        ('label', 'other'),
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
    # Version 7.1, logging only. The polling task, each pass while the PC
    # sleeps: count the pass, note the audio task's state, log P2.7 changes.
    sleep_watch = asm(SLEEP_WATCH, [
        0xC0, 0xF0,                      # PUSH B
        0x90, hi(ASLEEP), lo(ASLEEP), 0xE0,
        0x60, ('rel', 'done'),           # JZ done         the PC is awake
        0x90, 0x02, 0x30, 0xE0,          # MOV DPTR,#0230 / MOVX A,@DPTR
        0x24, 0x01, 0xF0,                # ADD A,#01 / MOVX @DPTR,A
        0x50, ('rel', 'nc'),             # JNC nc
        0xA3, 0xE0, 0x04, 0xF0,          # INC DPTR / MOVX A / INC A / MOVX
        ('label', 'nc'),
        *copy(0x00E3, DIAG_BASE + 0x3A),
        0xE4, 0xA2, 0xA7, 0x92, 0xE0,    # CLR A / MOV C,P2.7 / MOV ACC.0,C
        0xF5, 0xF0,                      # MOV B,A
        0x90, 0x02, 0x35, 0xE0,          # A = P2.7 as last seen
        0x65, 0xF0,                      # XRL A,B
        0x60, ('rel', 'done'),           # JZ done         no change
        0xE5, 0xF0, 0xF0,                # MOV A,B / MOVX @DPTR,A
        *copy(DIAG_BASE + 0x30, DIAG_BASE + 0x36),
        *copy(DIAG_BASE + 0x31, DIAG_BASE + 0x37),
        0xE5, 0xF0, 0x44, 0x70,          # MOV A,B / ORL A,#70
        *log(),
        ('label', 'done'),
        0xD0, 0xF0,                      # POP B
        0x22,                            # RET
    ])
    # The bus goes to sleep: zero 0230-023A, note P2.7 and log it.
    sleep_start = asm(SLEEP_START, [
        0xC0, 0xF0,                      # PUSH B
        0x90, 0x02, 0x30,                # MOV DPTR,#0230
        0x75, 0xF0, 0x0B,                # MOV B,#11
        0xE4,                            # CLR A
        ('label', 'z'),
        0xF0, 0xA3,                      # MOVX @DPTR,A / INC DPTR
        0xD5, 0xF0, ('rel', 'z'),        # DJNZ B,z
        0xA2, 0xA7, 0x92, 0xE0,          # MOV C,P2.7 / MOV ACC.0,C  (A was 0)
        0x90, 0x02, 0x35, 0xF0,          # MOVX @DPTR,A    P2.7 now
        0x44, 0x70,                      # ORL A,#70
        *log(),
        0xD0, 0xF0,                      # POP B
        0x22,                            # RET
    ])
    # The IR decoder (1233, in the timer 2 interrupt): a telegram is in.
    ir_site = bytes([0x12, hi(IR_HOOK), lo(IR_HOOK), 0x00, 0x00])  # LCALL; NOP NOP
    ir_hook = asm(IR_HOOK, [
        0xD2, 0x14,                      # SETB 22h.4      (the original)
        0x90, hi(ASLEEP), lo(ASLEEP), 0xE0,
        0x60, ('rel', 'done'),           # JZ done
        *inc(DIAG_BASE + 0x32),
        *copy(DIAG_BASE + 0x30, DIAG_BASE + 0x33),
        *copy(DIAG_BASE + 0x31, DIAG_BASE + 0x34),
        *copy(0x00C9, DIAG_BASE + 0x38),
        *copy(0x00CC, DIAG_BASE + 0x39),
        ('label', 'done'),
        0x75, 0x17, 0x0E,                # MOV 17h,#0E     (the original)
        0x22,                            # RET
    ])
    blocks = {SLEEP_WATCH: sleep_watch, SLEEP_START: sleep_start, IR_HOOK: ir_hook,
              POLL_HELPER: poll_helper, SUSPEND_HOOK: suspend_hook,
              RESUME_HOOK: resume_hook, TASK6_HOOK: task6_hook, DIAG: diag,
              HOST_HOOK: host_hook}
    spans = sorted((a, a + len(b)) for a, b in blocks.items())
    for (a, e), (b, _) in zip(spans, spans[1:]):
        assert e <= b, f"block at {a:04X} runs into {b:04X}"
    assert spans[-1][1] <= 0x7FF0
    return {0x3497: poll_site, 0x0861: suspend_site,
            0x0871: resume_site, 0x2840: task6_site, 0x0FD2: diag_site,
            0x08C3: host_site, 0x1233: ir_site, **blocks}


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

    for name, addr in (('FLAG', FLAG), ('COUNT', COUNT), ('RESULT', RESULT), ('SAVE_R7', SAVE_R7),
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
