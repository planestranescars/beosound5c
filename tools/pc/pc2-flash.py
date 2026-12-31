#!/usr/bin/env python3
"""Write a firmware image into the PC2 board's spare flash half.

The PC2 (USB 0cd4:0101) runs its firmware from the lower half of its flash
(0000-7FFF) and takes updates into the upper half (8000-FFFF). This tool:

  1. erases the upper half             (opcode 90)
  2. writes the image there, a byte at a time, checking every reply
                                       (opcode F0 hh ll dd, reply 10 rr)

Without --install it stops there, so the running firmware is never touched.
With --install the board then copies the image over it (opcode B0) and restarts.
With --check it only checks the file, and uses no board at all. See docs/pc2-firmware.md, "Updating the firmware over USB".

Stop the BS5 software first: only one program can hold the PC2 open.

    systemctl --user stop beosound5c
    .venv/bin/python tools/pc/pc2-flash.py ~/bm5/installers/app/BLM_FW/BLMedia.hex
"""
import argparse
import hashlib
import sys
import time

import usb.core
import usb.util

VENDOR_ID, PRODUCT_ID = 0x0CD4, 0x0101
EP_OUT, EP_IN = 0x01, 0x81
UPPER = 0x8000          # the spare half starts here
KEEP_OUT = (0x7FF0, 0x7FF3)   # carried over by the install; never in an image
RETRIES = 2             # as the BeoMaster software (FlashRetryCountMax)
# sha256 of 2030-20E9 in BLMedia 2.36: the install (copy) routine and helpers
INSTALL_ROUTINE_SHA256 = '8f6f10969df0f9cac68f8ccdb2d640b57f4548c5cd1b981ef1d5d0c6f11db3ab'


def read_hex(path):
    """Intel HEX -> {address: byte}. Skips B&O's 'V0236' version line."""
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


class PC2:
    def __init__(self):
        found = list(usb.core.find(find_all=True, idVendor=VENDOR_ID, idProduct=PRODUCT_ID))
        if not found:
            sys.exit("PC2 not found")
        if len(found) > 1:      # they look the same: don't guess which one to write to
            sys.exit(f"{len(found)} PC2 boards are connected. Leave only the one to flash.")
        self.dev = found[0]
        if self.dev.is_kernel_driver_active(0):
            self.dev.detach_kernel_driver(0)
        self.dev.set_configuration()
        usb.util.claim_interface(self.dev, 0)
        self.buf = bytearray()
        self.other = 0

    def close(self):
        usb.util.release_interface(self.dev, 0)
        usb.util.dispose_resources(self.dev)

    def send(self, msg):
        self.dev.write(EP_OUT, [0x60, len(msg)] + list(msg) + [0x61], 1000)

    def frames(self, timeout):
        """Yield whole frames (the bytes between 60 LEN and 61) until timeout."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                self.buf += bytes(self.dev.read(EP_IN, 64, 100))
            except usb.core.USBTimeoutError:
                pass
            while True:
                start = self.buf.find(0x60)
                if start < 0:
                    self.buf.clear()
                    break
                del self.buf[:start]
                if len(self.buf) < 2 or len(self.buf) < self.buf[1] + 3:
                    break
                n = self.buf[1]
                frame, ok = bytes(self.buf[2:2 + n]), self.buf[n + 2] == 0x61
                if ok:
                    del self.buf[:n + 3]
                    yield frame
                else:
                    del self.buf[:1]   # not a frame start after all

    def flash_reply(self, timeout=2.0):
        """Wait for the flash object's reply 10 rr. Returns rr, or None."""
        for frame in self.frames(timeout):
            if len(frame) == 2 and frame[0] == 0x10:
                return frame[1]
            self.other += 1
        return None

    def drain(self):
        for _ in self.frames(0.5):
            self.other += 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('image', help='Intel HEX firmware for the lower half (0000-7FEF)')
    ap.add_argument('--install', action='store_true',
                    help='after a complete, fully acknowledged write, send B0: the board '
                         'copies the new firmware over the running one and restarts. '
                         'Do not cut the power during the next 30 seconds.')
    ap.add_argument('--check', action='store_true',
                    help='only check the file, as for --install; no board needed')
    args = ap.parse_args()
    if args.check and args.install:
        ap.error("--check and --install don't go together")

    image = read_hex(args.image)
    if not image:
        sys.exit("image is empty")
    lo, hi = min(image), max(image)
    if lo < 0 or hi >= UPPER:
        sys.exit(f"image runs {lo:04X}-{hi:04X}: it must fit in 0000-7FFF")
    if any(KEEP_OUT[0] <= a <= KEEP_OUT[1] for a in image):
        sys.exit("image writes 7FF0-7FF3, which the install carries over: refusing")
    if args.install or args.check:
        # The install runs the copy routine inside the NEW image (A030 =
        # 8000 + 2030, with its helpers up to 20E9). Refuse an image whose
        # copy of it isn't byte for byte B&O's 2.36.
        routine = bytes(image.get(a, 0xFF) for a in range(0x2030, 0x20EA))
        if hashlib.sha256(routine).hexdigest() != INSTALL_ROUTINE_SHA256:
            sys.exit("the image's install routine (2030-20E9) isn't B&O's: refusing")
    todo = sorted(a for a, b in image.items() if b != 0xFF)  # erased flash is FF
    print(f"image {lo:04X}-{hi:04X}, {len(image)} bytes, {len(todo)} to write "
          f"at {UPPER + lo:04X}-{UPPER + hi:04X}")
    if args.check:
        print("The file is fine to install. Nothing was sent to a board.")
        return

    pc2 = PC2()
    try:
        pc2.drain()
        # The set-up message the BS5 software sends too: object 0, service 80.
        # It sets the firmware flag (26h.6) that lets task 6 send replies;
        # without it the board acts on commands but never answers.
        pc2.send([0x80, 0x01, 0x00])
        pc2.drain()
        print("erasing the spare half (90) ...", flush=True)
        pc2.send([0x90])
        rr = pc2.flash_reply(timeout=15)
        if rr != 0:
            sys.exit(f"erase: reply {rr!r}, expected 0. Stopped; nothing was written.")
        print("erased")

        t0 = time.monotonic()
        for i, a in enumerate(todo):
            target = UPPER + a
            assert UPPER <= target <= 0xFFFF   # never the running half
            for attempt in range(RETRIES + 1):
                pc2.send([0xF0, target >> 8, target & 0xFF, image[a]])
                rr = pc2.flash_reply()
                if rr == 0:
                    break
            else:
                sys.exit(f"byte at {target:04X}: reply {rr!r} after {RETRIES + 1} "
                         f"tries. Stopped. The running firmware is unchanged.")
            if i % 1000 == 0 or i == len(todo) - 1:
                print(f"  {i + 1}/{len(todo)}  {target:04X}  "
                      f"{time.monotonic() - t0:.0f}s", flush=True)
        print(f"written, all {len(todo)} bytes acknowledged "
              f"({pc2.other} other messages ignored).")
        if not args.install:
            print("Not installed.")
            return
        print("installing (B0): the board copies the new firmware and restarts. "
              "Don't cut the power.", flush=True)
        pc2.send([0xB0])
        rr = pc2.flash_reply(timeout=3)
        print(f"install acknowledged: {rr!r}")
    finally:
        try:
            pc2.close()
        except usb.core.USBError:
            pass          # the board has gone away to restart
    if args.install:
        wait_for_restart()


def wait_for_restart(timeout=60):
    """The board drops off USB while it copies, then comes back."""
    t0 = time.monotonic()
    gone = False
    while time.monotonic() - t0 < timeout:
        present = usb.core.find(idVendor=VENDOR_ID, idProduct=PRODUCT_ID) is not None
        if not present and not gone:
            gone = True
            print(f"  board off USB after {time.monotonic() - t0:.1f}s (copying)", flush=True)
        if present and gone:
            print(f"  board back on USB after {time.monotonic() - t0:.1f}s. Installed.")
            return
        time.sleep(0.2)
    if gone:
        sys.exit("the board hasn't come back after 60 s")
    sys.exit("the board never left USB: the install may not have started")


if __name__ == '__main__':
    main()
