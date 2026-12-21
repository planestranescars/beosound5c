#!/usr/bin/env python3
"""Talk to the BeoSound 5 panel's flasher ("BeoFlash 5", USB 0cd4:1212).

Read-only for now: it can put the panel into flash mode, read its version,
flash layout, page CRCs and memory, and take it out of flash mode again.
It never erases or writes flash. See docs/bs5-firmware.md.

    bs5-flash.py enter              # normal panel (0cd4:1112) -> flash mode
    bs5-flash.py info               # version and the 12 flash blocks
    bs5-flash.py crc 0x2000 0x2fff  # CRC-16 (XMODEM) of a range
    bs5-flash.py read 0x0 0x3ffff out.bin
    bs5-flash.py exit               # clear the EEPROM magic and restart

Stop the BS5 software first (systemctl --user stop beosound5c): it holds
the panel open.
"""
import sys
import time

import hid

VID = 0x0CD4
PID_APP = 0x1112     # the normal program
PID_FLASH = 0x1212   # the bootloader's flasher, "BeoFlash 5"

OUT_SIZE = 62        # flasher output report, no report ID
IN_SIZE = 16         # flasher input report
FEATURE_SIZE = 32    # program feature report, no report ID


def open_dev(pid, wait=0.0):
    end = time.time() + wait
    while True:
        if hid.enumerate(VID, pid):
            d = hid.device()
            d.open(VID, pid)
            return d
        if time.time() >= end:
            sys.exit(f"no device {VID:04x}:{pid:04x}")
        time.sleep(0.5)


def enter():
    """Feature command 0E 'K' 'O' 'D': the program writes the magic
    27 11 19 74 to the EEPROM and lets the watchdog reset the chip."""
    d = open_dev(PID_APP)
    rep = bytes([0x00, 0x0E]) + b"KOD"
    rep = rep + bytes(1 + FEATURE_SIZE - len(rep))
    d.send_feature_report(rep)
    d.close()
    print("sent 0E KOD, waiting for BeoFlash 5 ...")
    open_dev(PID_FLASH, wait=15).close()
    print("panel is in flash mode (0cd4:1212)")


class Flasher:
    def __init__(self):
        self.d = open_dev(PID_FLASH)

    def send(self, cmd, args=b""):
        msg = bytes([cmd]) + bytes(args)
        if len(msg) > OUT_SIZE - 1:
            raise ValueError("message too long")
        rep = bytes([0x00, len(msg)]) + msg      # 0x00: no report ID
        self.d.write(rep + bytes(1 + OUT_SIZE - len(rep)))

    def recv(self, timeout_ms=2000):
        """One reply: the first report is [length, up to 15 bytes];
        longer replies go on in reports whose first byte counts down
        by 15."""
        r = self.d.read(IN_SIZE, timeout_ms)
        if not r:
            raise TimeoutError("no reply")
        total = r[0]
        msg = bytes(r[1:1 + min(total, 15)])
        left = total - 15
        while left > 0:
            r = self.d.read(IN_SIZE, timeout_ms)
            if not r:
                raise TimeoutError("reply cut short")
            msg += bytes(r[1:1 + min(left, 15)])
            left -= 15
        return msg          # [code, data...]

    def call(self, cmd, args=b"", want=None):
        self.send(cmd, args)
        m = self.recv()
        if want is not None and m[:1] != bytes([want]):
            raise RuntimeError(f"command {cmd:02x}: reply {m.hex(' ')}")
        return m


def be32(v):
    return v.to_bytes(4, "big")


def info(f):
    f.call(0x01, b"\x00", want=0x02)   # init; any other argument gets no reply
    m = f.call(0x03, want=0x04)
    nblocks = m[1]
    size = int.from_bytes(m[2:6], "big")
    print(f"flash {size:#x} bytes in {nblocks} blocks")
    for n in range(nblocks):
        m = f.call(0x05, bytes([n]), want=0x06)
        ver = m[1:8].hex(" ")
        start = int.from_bytes(m[8:12], "big")
        end = int.from_bytes(m[12:16], "big")
        if n == 0:
            print(f"version bytes (3FFF0): {ver}")
        print(f"  block {n:2d}: {start:#07x}-{end:#07x}")


def crc(f, start, end):
    m = f.call(0x11, be32(start) + be32(end), want=0x12)
    return int.from_bytes(m[1:3], "big")


def read(f, start, end):
    """Command 0E: replies [0F, 03, address, up to 128 bytes] until done."""
    f.send(0x0E, be32(start) + be32(end))
    out = bytearray()
    addr = start
    while addr <= end:
        m = f.recv()
        if m[0] != 0x0F:
            raise RuntimeError(f"read: reply {m.hex(' ')}")
        a = int.from_bytes(m[2:6], "big")
        if a != addr:
            raise RuntimeError(f"read: expected {addr:#x}, got {a:#x}")
        out += m[6:]
        addr += len(m) - 6
    return bytes(out)


def crc16_xmodem(data):
    c = 0
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) if c & 0x8000 else c << 1
            c &= 0xFFFF
    return c


def exit_flash(f):
    """Command 13: the flasher writes 'BS5_' over the magic and resets."""
    m = f.call(0x13, want=0x14)
    print("exit:", "ok" if m[1:2] == b"\x00" else m.hex(" "))


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    if cmd == "enter":
        return enter()
    f = Flasher()
    if cmd == "info":
        info(f)
    elif cmd == "crc":
        s, e = int(sys.argv[2], 0), int(sys.argv[3], 0)
        print(f"CRC {s:#x}-{e:#x}: {crc(f, s, e):04x}")
    elif cmd == "read":
        s, e = int(sys.argv[2], 0), int(sys.argv[3], 0)
        data = read(f, s, e)
        open(sys.argv[4], "wb").write(data)
        print(f"read {len(data)} bytes, CRC {crc16_xmodem(data):04x}")
    elif cmd == "exit":
        exit_flash(f)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
