# The PC2 board's firmware: how it is organised

The BeoMaster 5's "PC2" board (USB `0cd4:0101`) runs firmware `BLMedia.hex`, version 2.36, on
an 8051 (P89V51RD2). This document maps how that firmware is organised: its start-up, its
interrupts, its tasks, and the parts that decide when it wakes the PC. The audio and PowerLink
side, and the list of USB opcodes, are in
[bm5-powerlink-reverse-engineering.md](bm5-powerlink-reverse-engineering.md).

Labels, as in that document: **[proved]** was tested on the hardware; **[read]** is clear from
the code; **[inferred]** is a reasoned guess.

The files: the firmware image is `~/bm5/fw.bin` (18,655 bytes), its disassembly is
`~/bm5/work/fw.lst`. The listing is a straight sweep, so it is wrong in a few places where data
sits between code. The interrupt vector at `002B` is one: the listing shows `MOV DPTR,#0002`
at `0029`, but the bytes from `002B` are `02 10 29`, a jump to `1029`.

## Start-up (`00F8`) [read]

1. Sets the ports: P0, P3 all high, P2 = `F7` (P2.3 low), P1 = `FD` (P1.1 low).
2. Clears internal RAM and external RAM.
3. Sets up the hardware:
   - **Serial port:** mode 3 (9-bit UART), with SMOD set and timer 1 reload `FC`. With the
     14.7456 MHz crystal **[inferred]** that is **19,200 baud: the MasterLink bus** **[inferred]**.
   - **Timer 0:** reload `FC50`, about 0.77 ms.
   - **Timer 2:** reload `FC3F`, about 0.78 ms. This is the main tick.
   - **Interrupts enabled:** timer 0, external interrupt 1, timer 2. The serial interrupt is
     switched on later.
4. Calls two set-up routines (`0FFC` starts timer 2; `2FDB`).
5. Fills the task table and starts the scheduler at `00BD`.

## A small multitasking kernel [read]

The firmware is built on a tiny cooperative kernel of the RTX51 Tiny kind:

- **Nine tasks.** Each has a 4-byte slot in external RAM `0000`-`0023`: where to resume, a
  timer, and the signal it waits for. Their start addresses are a table at `484F` in the
  firmware.
- **Tasks don't call each other.** They set numbered **signals** (a bit map from external RAM
  `0024`) and wait for a signal, a timeout, or both.
- **The scheduler** (`00BD`): on each tick it counts down every task's timer, then resumes the
  next task that is ready. When no task is ready, it puts the processor in idle mode (`PCON`
  bit 0) until the next interrupt.

Kernel calls, as the tasks use them:

| Address | Call | Arguments |
|---|---|---|
| `005B` / `005F` | Wait for a signal, with a timeout | R7 or `17h`: signal; R5 or `18h`: ticks, `FF` = no timeout |
| `0094` / `0096` | Wait for a number of ticks | R7 or `18h`: ticks |
| `00A3` / `00A5` | Set a signal | R7 or `17h`: signal |
| `0029` / `002E` | Set a signal from an interrupt | |

## Interrupts [read]

| Vector | Handler | What it does |
|---|---|---|
| Timer 0 (`000B`) | `1013` | When flag `22h.5` is set, flips P2.3 every 0.77 ms, a square wave of about 650 Hz; otherwise holds P2.3 low. Purpose **[unknown]**: a tone or a clock |
| External 1 (`0013`) | `172D` | **USB.** The USB chip's interrupt: reads its interrupt register (`46EB`) and passes the work to the USB task |
| Serial (`0023`) | `3010` | **MasterLink** receive and send **[inferred]** |
| Timer 2 (`002B`) | `1029` | **The main tick.** Samples the **infrared input on P2.0**; sends the PowerLink bit stream on **P1.7**; drives **P2.2** from flag `21h.3` (a second bit stream, below); counts the kernel's ticks |

The USB chip behaves like a Philips PDIUSBD12 **[inferred]**: commands and data share P0, P2.6
selects command or data, P3.6 and P3.7 are write and read.

## The nine tasks [read, purposes partly inferred]

| No. | Start | Waits on | What it does |
|---|---|---|---|
| 0 | `0800` | signals `01`, `0C`, `13` | **USB.** Handles the USB chip: requests, sending and receiving frames. Drives P2.5 and P1.6 |
| 1 | `2147` | signal `06` and timers | **Infrared and key handling.** Waits for the receiver (`1696`, `12FD`), decodes Beo4 telegrams into external RAM `0028`-`0036` |
| 2 | `2CB7` | signal `09` | **MasterLink telegrams.** Reads the option bytes, including the mode at `017B` |
| 3 | `439F` | signal `08` | Small state machine on the key code in `CC` |
| 4 | `05E5` | signal `10` | A queue between `0177` and `0178` (reported to the PC) **[inferred]** |
| 5 | `3A75` | signal `0D` | **Audio start-up:** S/PDIF receiver, volume ramp, latch F4 |
| 6 | `2800` | signals `0C`, `0E`, `06` | **Reports to the PC, and USB wake** (below) |
| 7 | `31E6` | signal `14` | Copies MasterLink data (`005A`-`0080`) for sending |
| 8 | `33B4` | every tick | **Polling:** pins P2.1, P2.2, P2.7, volume ramp, temperature report (`1C`) |

## Pins found so far

| Pin | Direction | Use | Label |
|---|---|---|---|
| P0 | both | Data bus to the USB chip and the two output latches | [read] |
| P1.0, P1.1 | both | I2C, bit-banged (audio chips) | [read] |
| P1.2 | out | Software PWM, fan **[inferred]** | [read] |
| P1.5 | out | Strobe for latch F3 | [read] |
| P1.6 | both | Read by task 6 and the `F2` opcode; pulsed by the USB task | purpose [unknown] |
| P1.7 | out | PowerLink data | [proved] |
| P2.0 | in | **Infrared receiver** | [read] |
| P2.1 | in | When low, sets signal `17` | purpose [unknown] |
| P2.2 | in | **Power button in.** The polling task copies it to latch bit F3.0 on every pass (below) | [read], wiring [proved] |
| P2.3 | out | The timer 0 square wave | purpose [unknown] |
| P2.5 | out | Pulsed low around the USB wake signal: probably the USB chip's SUSPEND pin, which wakes the chip | [inferred] |
| P2.6 | out | USB chip command or data select | [read] |
| P2.7 | in | Polled with a 5-tick debounce; sets bits F4.6, F4.7 and signal `0D`; taken to be power-good | [inferred] |
| P3.4 | out | Strobe for latch F4. The timer 2 tick also writes it, from the unused transmitter's idle level (high), so in practice that does nothing | [read] |
| F3.0 | out (latch) | **Power button out**, to the motherboard's power switch pins | [read], wiring [proved] |
| P3.5 | out | PowerLink mute | [inferred] |
| P3.6, P3.7 | out | USB chip write, read | [read] |

## The power button

### How it is wired here [proved]

On the Ubuntu PC, a standard PC power supply powers both the motherboard and the PC2 board.
The case's power button is wired to the PC2's **power button input**, and the PC2's **power
button output** is wired to the motherboard's power switch pins. That copies the BeoMaster 5,
where the PC2's board sat between the button and the computer.

The PC2 stays powered and connected over USB while the PC is suspended, so it runs on the
supply's standby 5 V.

### What the firmware does with it [read]

- **It passes the button straight through.** The polling task (`3493`) reads P2.2 and writes
  the same level to latch bit F3.0 on every pass, a few milliseconds apart.
- **Nothing else drives the button output.** Only three places write F3.0:
  - the pass-through above;
  - factory test `F1 29` (`4615`), which sets F3.0 and checks P2.2 goes low, then clears it
    and checks P2.2 goes high. That needs a test plug joining the two ends. If the check fails
    it sets flag `22h.4` and signal `0E`;
  - one audio set-up function in `1800` (`183A`), which writes the whole latch once. The next
    pass of the polling task puts the button level back.
- **So this firmware never presses the power button by itself,** not on a Beo4 key, nor on
  any USB command. To the firmware the button is a wire.

**An unused transmitter.** The timer 2 tick also writes P2.2, from flag `21h.3`. That flag is
the output of a small serial transmitter (`159D`-`15FD`): a start bit, the 8 bits of external
RAM `F8`, a stop bit, then the same for `F9`. Nothing in the firmware starts it (flag `21h.2`
is never set), so `21h.3` stays at its start-up value, high. A high level on an 8051 pin leaves
it free to be used as an input, so P2.2 works as the button input. The transmitter is probably
left over from the BeoLink PC 2 firmware this one grew from **[inferred]**.

**Polarity [inferred]:** a pressed button pulls P2.2 low, and F3.0 low is "pressed" towards the
motherboard.

## How the PC2 wakes the PC

### The firmware [read]

1. When the PC suspends the USB bus, the USB interrupt sets flag `26h.5` (`0841`-`0877`).
2. Task 6 (`2840`) runs while `26h.5` is set. It calls `38E5`, which decides whether the last
   key should wake the PC.
3. If so (`38E5` returns 1): P2.5 low, then the "send resume" command (`F6`) to the USB chip
   (`48C6`), then P2.5 high. Then it waits a little and sends the 4-byte frame `FF FF FF FF`.
4. If `38E5` returns 2 (option byte 7, "reroute", set and a `1B`/`1C` key), it passes the key
   on over MasterLink instead (`43E2`).

`38E5` needs flag `22h.4` (a key has arrived), then looks at the mode byte the PC sent in the
`F6` option message (external RAM `017B`). `C9` is the last key's device type (01 Audio,
00 Video); `CC` is its code.

| Mode | Wakes the PC on |
|---|---|
| 4, 9 | Audio mode, then an audio source key or a video source key |
| 5, 7 | V.AUX, V.MEM or PC (`82`, `85`, `8B`), only with option byte 8 (CompatabilityEnabled) = 1 |
| 6 | An audio source key in audio mode, or a video source key in video mode |
| 8 | Any key |
| 10 | An audio source key in audio mode, or any key in video mode |

Audio source keys (`4641`): RADIO, A.AUX, PLAY, A.MEM, CD, N.MUSIC, N.RADIO. Video source keys
(`4789`): TV, V.AUX, DVD, DTV, PC.

### On this PC [proved, 2026-12-18]

- The BS5 software sends mode 5, so CD, RADIO and the other keys we use never wake the PC.
- **Changing the mode needs a reset of the PC2** (`echo 0`, then `1`, to
  `/sys/bus/usb/devices/<port>/authorized`) before the BS5 software sends the new one. Without
  it the PC2 stops passing Beo4 keys on, in either direction.
- **In mode 6, with only the PC2's USB port asleep** (BS5 software stopped, port `power/control`
  = `auto`), the PC2 sent the wake signal on Beo4 key presses. Linux woke the port.
- **The same signal does not wake the whole PC**, from deep sleep (S3) or from s2idle. The
  BS5 and the wireless receiver, on the same USB controller, do wake it. The PC2 stays
  connected through the sleep.
- The ACPI power button (`PNP0C0C`) is counted on every wake on this HP, so it says nothing
  about what woke it.

Not yet tried: another USB port for the PC2; the HP's BIOS wake settings. The BS5's infrared
eye should still work while the PC sleeps: it runs on the standby 5 V that the PC2 passes up
the 4-pin DIN (below), and the PC2 itself stays on.

## What the service manual says

From `~/bm5/txt/Service Manual for BS5, BM5 (english).txt`, sections 6.5 and 7.2:

- **The 4-pin DIN to the BeoSound 5** carries pin 1 ground, pin 2 +5 V standby, pin 3 +12 V,
  pin 4 **IR_IN**. The BS5's infrared eye runs on the *standby* 5 V and sends what it receives
  to the BeoMaster on pin 4. So in the BeoMaster the eye keeps working while the computer is
  off.
- **The power block diagram** puts a "Power control" block on PCB51, the ML-PL board (the PC2's
  role in the BeoMaster). It drives the power supply's **Power On** line, through a
  **Switch ON/OFF**, and reads the mainboard's **Power Good**.

So the BeoMaster's computer was switched on through the power supply, from a board on standby
power. P2.7, polled and debounced by task 8, fits Power Good. The firmware's part is only the
pass-through of the button (above), so the Beo4 wake in the BeoMaster most likely came from
the USB wake signal, or from PCB58, the separate standby board **[inferred]**.

## Updating the firmware over USB

### The chip [read, from the code and the P89V51RD2's documented design]

The P89V51RD2 has 64 KB of flash for the program, plus a separate **boot block** holding
Philips' own programming routines. The firmware maps the boot block in by clearing the low bits
of special register `B1h` (FCF), calls the routine at `1FF0` with a function number in R1, then
sets `B1h` bit 0 again:

| R1 | Function, as this firmware uses it |
|---|---|
| `08` | Erase the 128-byte sector at DPTR |
| `02` | Write the byte in A at DPTR. A = 0 on return means it worked |

The boot block is not part of the 64 KB, and nothing here erases it. So the chip's own serial
programming mode (Philips' ISP, over P3.0 and P3.1) should survive any failed update. Reaching
it means getting at those pins on the board.

### Two copies [read]

The firmware only fills the **lower half** (`0000`-`48DE` of `0000`-`7FFF`). An update is
written to the **upper half** (`8000`-`FFFF`), while the old firmware keeps running, and is
copied down only at the end:

| Opcode | Handler | Does |
|---|---|---|
| `90` | `0A7F` → `2099` | **Erase the upper half** (255 sectors from `8000`, then `FF80`). Replies |
| `F0 hh ll dd` | `0AC2` → `20EA` | **Write byte `dd` at address `hhll`.** Replies OK (0) or failed (1) |
| `F4 hh ll d1 d2 …` | `0D38` → `20EA` | Write a run of bytes from `hhll`, stopping at the first failure **[read; not used by the BeoMaster software as far as seen]** |
| `B0` | `0A97` | **Install:** copies the 4 bytes at `7FF0`-`7FF3` of the running firmware to `FFF0`-`FFF3`, waits, then jumps to `A030`: the install routine *inside the new copy* |

The install routine (`2030` in each copy, run from `A030`):
1. Interrupts off.
2. Erases the lower half, sector by sector (`0000`-`7F7F`, then `7F80`).
3. Copies `8000`-`FFFF` down to `0000`-`7FFF`, a byte at a time.
4. Sets up the watchdog (`85h` = `FD`, `C0h` = `09`) and waits for it to restart the chip.

It is written with only relative jumps and short calls, so it runs the same from either half.
If writing a byte fails, it stops dead (`2097`: `SJMP 2097`).

**What this means for safety:**
- **`F0` writes to any address it is given, including the running firmware.** Every address
  must be `8000` or above. Writing below that would damage the running code.
- Up to the moment `B0` is sent, nothing has changed in the running firmware. A failed or
  half-written upload can simply be erased and repeated.
- The risky moment is the install itself: a few seconds while the lower half is erased and
  rewritten. A power cut then, or a byte that fails to write, leaves no working firmware.
  Recovery would be through the boot block's serial mode.
- **The install routine that runs is the one in the new image.** A patched image must keep
  `2030`-`2097` exactly as it is.
- **The 4 bytes at `7FF0`-`7FF3` are carried over** from the old firmware. They lie outside
  `BLMedia.hex`, so they were probably written at the factory (a serial number, say)
  **[inferred]**.
- Nothing reads the flash back to check it. The per-byte replies are the only check.

### How the BeoMaster software does it [read]

In `BeoIpcML.exe`:
- **Start address** `0x8000`, from registry value `FlashStartAddress` under
  `HKCU\Software\Bang & Olufsen\Beolink PC`; **up to 2 retries** per byte
  (`FlashRetryCountMax`).
- **"FLASH: START"** sends the erase; each byte goes out as a 3-byte message (address high,
  address low, data) once the board has answered the previous one; **"FLASH: STOP"** sends the
  install. Errors: "Byte Flash Error", "Byte Flash Timeout", "Premature flashing end".
- In its own numbering these are object `0x11` with services 3 (start), 4 (stop) and 5 (write).
  Its numbers match the firmware's for other messages (`0x16` is the `F6` option message,
  `0x0B` volume), but the firmware handles flashing under object `0x10` (`90`, `B0`, `F0`), and
  object `0x11` is the factory tests (`F1`). Either the software translates `0x11` on the way
  out, or the flash object moved between firmware versions **[unknown]**. The firmware is what
  counts: send `90`, `F0`, `B0`.
- The message "BeoLink-Active firmware version is too low" suggests older boards had other
  firmware and the software checks the version first.

### Writing to the spare half [proved, 2026-12-18]

`tools/pc/pc2-flash.py` does it, with the BS5 software stopped:

```text
systemctl --user stop beosound5c
.venv/bin/python tools/pc/pc2-flash.py ~/bm5/installers/app/BLM_FW/BLMedia.hex
systemctl --user start beosound5c
```

1. It sends **`80 01 00`** first. This is the set-up message the BS5 software also sends; it
   sets flag `26h.6`, and without it task 6 never replies. (The board still acts on commands:
   it just doesn't answer.)
2. **`90`** (erase the spare half): the reply `10 00` comes back within a second.
3. **`F0 hh ll dd`** for every byte that isn't `FF`, at `8000` + its address, each answered by
   `10 00`. About 19 ms a byte: the original image (18,444 bytes) takes 6 minutes.
4. It never sends `B0`, and refuses any address below `8000`.

The first run wrote the original `BLMedia.hex`: every byte was acknowledged, and the board
went on working as before. So the commands and replies are as read from the code.

**The install works [proved, 2026-12-18].** `pc2-flash.py --install` wrote the original
`BLMedia.hex` again, then sent `B0`. It refuses to install an image whose install routine
(`2030`-`20E9`) isn't byte for byte B&O's.

- `B0` is answered with `10 00`.
- The board drops off USB within a fraction of a second and comes back **15 seconds** later
  (the copy). Linux sees an ordinary unplug and replug.
- Afterwards it reported firmware 02.36, and the BS5 software set it up as usual.

## Ways to make the Beo4 switch the PC on

1. **Change the firmware** so that a wake key, while the PC is asleep, also presses the power
   button for about 200 ms. The plan:
   - **Where:** task 6's wake branch (`284D`), where it already sends the USB resume. That
     branch only runs while the USB bus is suspended, so the PC is asleep or off and a press
     wakes it or switches it on. The wake keys follow the mode table above, so the BS5 software
     would send mode 6 (wake on CD, RADIO and the other audio source keys).
   - **The press can't simply write F3.0,** because the polling task copies P2.2 back into
     F3.0 every few milliseconds. The copy at `3493` has to become "F3.0 = P2.2, unless a press
     is in progress", and the wake branch sets and clears that "press" flag.
   - **Room:** the firmware ends at `48DE`, and the lower half runs to `7FEF`, so there is
     plenty of space for the new code. The 4 bytes at `7FF0`-`7FF3` must be left alone.
   - **Checks before flashing:** run the patched code in the 8051 emulator from the old
     notes (`~/bm5/work/emu51.py`); confirm the install routine (`2030`-`2097`) is byte for
     byte the same; do the safe test above first.
   - The way back: flash the original `BLMedia.hex` the same way; if the install itself fails,
     the boot block's serial mode.
   **Built and tested in the emulator [2026-12-18]:** `tools/pc/pc2-patch.py` makes the
   patched image from `BLMedia.hex`. It checks the original bytes at both spots first, and that
   `2030`-`2097` and `7FF0`-`7FF3` come out unchanged. 65 bytes change:

   | Where | Was | Now |
   |---|---|---|
   | `3497` (polling task) | F3.0 = P2.2 | `LCALL 4900`: F3.0 = P2.2, flipped while the press flag is set |
   | `284D` (task 6, wake) | P2.5 low, wait 1 tick | `LJMP 4920` |
   | `4900` (new) | free | The flip, keeping DPTR and the other latch bits |
   | `4920` (new) | free | Flag on, wait 20 ticks, flag off, then the original P2.5 low and wait, back to `2854` |

   - **The press flag** must be in the chip's **on-board RAM, which is only 768 bytes
     (`0000`-`02FF`)**. The firmware uses up to `0186`; the tool now uses `02F0` and refuses
     anything from `0300` up. See "What went wrong" below.
   - **Flipping rather than forcing a level** makes the press the opposite of the resting state
     whichever way round the button is wired.
   - **The waits stay at task level** (reached by `LJMP`, not `LCALL`): the kernel's wait only
     saves the return address of the wait call itself.
   - **Press length:** the kernel tick counts once every 16 timer 2 interrupts (12.5 ms) on the
     timer's idle path (`1581`) and pauses while a PowerLink message is being sent, so 20 ticks
     is roughly 0.25 to 0.5 s. A PC forces itself off only after 4 s.
   - **Emulator results** (`~/bm5/work/emu51.py`, the two pieces of code run directly):
     the original gives F3.0 = P2.2 in all four cases; the patched gives P2.2 with the flag
     clear and NOT P2.2 with it set; the latch's other bits, DPTR and the stack come out
     unchanged; the wake branch waits 20 ticks with the flag set and P2.5 high, then 1 tick
     with the flag clear and P2.5 low, and reaches `2854` as before.
   - **Still needed for it to work:** the BS5 software must send mode 6 in the `F6` option
     message, so that CD, RADIO and the other audio source keys count as wake keys. And the
     PC2's USB port must stay at `power/control` = `on`: if Linux put just that port to sleep
     while the PC was on, a wake key would press the button and send the PC to sleep.

   **What went wrong [2026-12-18, 17:30].** The first patched image put the flag at `03F0`.
   On this chip that isn't memory: `MOVX` above `02FF` goes out on the board's bus (P0, P2, and
   the read strobe P3.7, shared with the USB chip), so the flag read back as noise. The
   polling task then flipped the button output every few milliseconds. Straight after the
   install, with no Beo4 key pressed, Linux logged dozens of "Power key pressed short" a
   second; the PC shut down and kept restarting until the switch wire was taken off the
   motherboard. The original firmware went back on at 17:47, the same way as before, and the
   BS5 software back to mode 5. The emulator missed it because it treats every address as
   memory: it should fail on `MOVX` from `0300` up.

   Lessons for the next attempt:
   - Keep the flag at `02F0`, and make the emulator refuse addresses outside `0000`-`02FF`.
   - Watch `journalctl -f | grep "Power key"` for a minute after the install, before
     reconnecting anything or pressing a key; keep the motherboard wire off for that minute.
   - Separately, the "a key has arrived" flag (`22h.4`) is not cleared on the wake path
     (`284D`-`28A2`), only on the other paths. A wake key could then count again at the next
     USB suspend: the board would press the button whenever the PC goes to sleep or shuts
     down. The patch should clear `22h.4` after pressing.

   **Version 2 [built and emulator-tested, 2026-12-18].** Same tool; the image is
   `~/bm5/BLMedia-2.36-power-button-v2.hex` (103 bytes changed or added). Changes from
   version 1:

   - **The flag and a counter at `01F0` and `01F1`,** in on-board RAM (the tool refuses
     anything outside `0187`-`02FF`).
   - **Only fresh keys:** where the USB task notes that the bus has gone to sleep (`0861`,
     `SETB 26h.5`), it now also clears `22h.4`, "a key has arrived". So only a key pressed
     after the PC went to sleep can press the button. In B&O's firmware a key pressed while
     the PC was on stays "arrived" and counts at the next sleep: a likely cause of the
     unexplained wake 4 seconds after a suspend on 2026-12-17.
   - **A lockout:** after a press the flag goes to 2 (button released) for 4 × 240 ticks,
     about 12 to 24 seconds, so more keys while the PC starts can't press again; then `22h.4`
     is cleared and the original USB wake follows. The counter lives in RAM because registers
     don't survive a kernel wait.
   - **The emulator test** is `~/bm5/work/test_pc2_patch.py`. External RAM outside
     `0000`-`02FF` raises an error; it fails on version 1 and passes version 2.

   **On the hardware [proved, 2026-12-18, 18:03-18:50].** Installed with `pc2-flash.py
   --install`, BS5 software in mode 6:
   - No stray presses: none in the journal with the switch wire connected, nor while
     pressing CD, volume and RADIO with the PC on.
   - With only the PC2's USB port asleep (and then the BS5's too), CD pressed the power
     button ("Power key pressed short"); the USB wake followed after the lockout, about
     50 s later, so a kernel tick is nearer 50 ms than 12.5 ms here.
   - **From real sleep (S3), CD woke the PC,** both after `systemctl suspend` and after the
     Beo4's standby with the BS5 software running. One earlier try (18:11) didn't wake;
     the cause wasn't found.
   - Standby needs 5 seconds before the PC sleeps, and any key in that time calls it off, so
     a CD pressed too soon just keeps the PC up. With the screen already dark the wait is now
     1 second (`SUSPEND_DELAY_DARK` in `services/input.py`).

   **The remote is dead for the lockout [found, 2026-12-18, 19:03].** After a CD wake the
   Beo4 did nothing for about 50 seconds. Task 6, which waits out the lockout, is also the
   task that passes the Beo4's keys on to the PC, so no key gets through until it ends. The
   USB side looks normal meanwhile: the BS5 software only sees `libusb` lose its handle at
   the resume (the board doesn't leave USB) and reopens it at once. The task's first sign of
   life after the lockout is the firmware version report (`PC2 firmware 02.36` in
   `masterlink.log`), here 48 s after the wake.

   **Version 3 [built and emulator-tested, 2026-12-18].** `~/bm5/BLMedia-2.36-power-button-v3.hex`.
   The only change: the lockout is 1 × 200 ticks, about 10 seconds (`LOCKOUT_ROUNDS`,
   `LOCKOUT_TICKS`). The PC is back on USB about 5 seconds after the press, so that still
   covers the start-up. Installed 2026-12-18 at 19:15 (all 18529 bytes acknowledged, back
   on USB after 15 s, no stray presses).

   **But the remote was still silent for about a minute [found, 2026-12-18, 19:20-19:25].**
   After the lockout the patch carried on with B&O's USB wake (`2854`), which then waits
   for the PC to answer: signal 13, up to 4 × 240 ticks (`2865`-`2880`, about 48 s; `27h.4`
   is the kernel's "signalled, not timed out" bit). On this PC the answer never comes,
   because the power button, not the USB wake, woke it. Task 6 passes no keys on while it
   waits. So the silence after a Beo4 wake was the lockout plus up to 48 s: about 97 s with
   version 2 (19:03 wake, keys back by 19:05:25) and about 58 s with version 3 (19:20:21
   wake, the first try at 19:24:59 worked). The PC2 stays on USB and answers the BS5
   software throughout; it just sends no keys.

   **Version 4 [built and emulator-tested, 2026-12-18].** `~/bm5/BLMedia-2.36-power-button-v4.hex`
   (120 bytes changed or added). After the lockout the wake block does the original
   `2854`-`2864` itself (USB resume `48C6`, P2.5 high, clear `26h.5`), then jumps to
   `2881`, skipping the wait. `2881` waits for signal 0C (at most 16 ticks) and sends the
   `FF FF FF FF` frame as before. The emulator test now follows the branch to `2881`, with
   the resume stubbed; version 3 fails it (it runs into the wait). Installed 2026-12-18 at
   19:35.

   **Still unreliable [2026-12-18, 19:36].** With version 4, CD didn't wake the PC from a
   90-second sleep, and neither did the keyboard or the BS5 (its light flashed when the
   wheel turned, so it was powered and signalling, but the PC stayed asleep). Only the case
   button woke it, and that goes through the PC2 too (P2.2 in, copied to F3.0 out), so
   the board was running and its button output worked. Today's sleeps: woken by CD after
   3, 7, 12 and probably 35 s; not after 24, 53 and 90 s. Short sleeps tend to work. The
   chip doesn't power itself down (PCON is only ever set to idle, `0089`, which keeps the
   timers and the IR running).

   **Version 5: diagnostics [built and emulator-tested, 2026-12-18].**
   `~/bm5/BLMedia-2.36-power-button-v5.hex`. Version 4 plus counters in free on-board RAM
   (`0200`-`020F`), so we can see where the wake stops instead of guessing:

   | Byte | Counts or holds |
   |---|---|
   | `0200` | USB bus went to sleep (USB task, `0861`) |
   | `0201` | USB bus woke (USB task, `0871`) |
   | `0202` | task 6 ran (`2840`) |
   | `0203` | ... with the bus asleep, so it checked for a wake key (`38E5`) |
   | `0204` | the last check's result: 0 no, 1 wake, 2 other |
   | `0205` | power button presses completed |
   | `0206`-`0208` | the last check's device type (`00C9`), key (`00CC`) and mode (`017B`) |
   | `0209` | flags when read: bus asleep (`26h.5`), key arrived (`22h.4`), P2.5, P2.2, `26h.4` |
   | `020A`-`020E` | how many checks returned 0, 1, 2, 3, 4 |

   They're read over USB with a new opcode, `1F`: send `60 02 1F pp 61` (page `pp` 0-3, or
   `FF` to clear them all), reply `60 05 1F` + 4 bytes + `61`. It is handled where the
   firmware answers objects `1B`-`1F` as unknown (`0FD2`); other objects still get the
   original `60 01 17 61`. The reply is 8 bytes, the most the firmware's own replies put in
   that buffer (idata `C2`). With `masterlink.pc2_diag` set, the BS5 software asks for them
   each time it connects to the PC2 (at start and after every wake) and logs one line,
   "PC2 diag: ...", in `masterlink.log`.

   On the board [2026-12-18, 21:16]: installed, and opcode `1F` answers (B&O's `1B` still
   gets `17`). Two things learned: the counters start with whatever the RAM held (here
   B&O's start-up pattern 00, 01, 02, ...), so clear them (`FF`) before a test; and
   requests sent straight after the address filter (`F6`) get no answer, so the software
   waits 2 s and spaces them 0.2 s apart.

   **What version 5 showed [2026-12-18, 21:24-21:28].** Two sleeps (89 s and 19 s), CD
   pressed during each, neither woke the PC. For each sleep the PC2 counted one "bus went to
   sleep" and one "bus woke", and task 6 ran several times, but **never with the bus
   asleep**: by the time CD came, the USB chip already said the bus was awake, so task 6
   didn't even check the key. Yet the PC was still asleep. So partway through a sleep of
   this PC the USB chip reports the bus awake (its SUSPEND output drops). That fits every
   result so far: CD worked when pressed within a few seconds of the sleep (3-12 s) and
   failed later; the USB-only sleep tests, where the bus stays properly asleep, worked; and
   in the long sleeps the keyboard and the BS5 couldn't wake the PC either, so the PC's
   USB ports change state during its sleep. Why (the port's power, the controller going
   into a deeper state) is still [unknown].

   **Version 6 [built and emulator-tested, 2026-12-18].** `~/bm5/BLMedia-2.36-power-button-v6.hex`.
   The PC2 keeps its own "PC asleep" flag (`ASLEEP`, on-board RAM `01F2`): set when the
   bus goes to sleep (`0861`), cleared only when the PC sends the PC2 a message (a hook at
   `08C3`, where every message from the PC is dispatched) or by a press. The chip's own
   "bus woke" (`0871`) no longer counts. Task 6 checks for a wake key when either the bus
   or the PC is asleep. If the bus already looks awake when the press is done, no USB
   resume is sent (it would be a resume on an awake bus). The BS5 software sends the PC2
   a message within seconds of any wake, and every minute after, so the flag can't stay
   set for long while the PC is on. The risk: a wake key in those few seconds after the PC
   woke some other way, or while the BS5 software isn't running after a sleep, presses the
   button again (with GNOME's action "suspend", the PC goes back to sleep).

   Version 6 also keeps an **event log**, the last 32 events at `0210`-`022F` (slot of the
   latest at `020F`): `10` bus slept, `20` bus woke, `3x` task 6 ran (bit 0 bus asleep,
   bit 1 PC asleep), `4r` check result `r`, `50` pressed, `60` the PC's first message after
   a sleep. The readout covers pages 0-15 (`0200`-`023F`), and the BS5 software logs the
   events in order ("PC2 diag events, oldest first: ...").

   **Version 6.1** (`~/bm5/BLMedia-2.36-power-button-v6.1.hex`): the clear (`FF`) now
   clears all 64 bytes, the event log included. In 6.0 it cleared only the counters, and
   the log started with the RAM's start-up pattern (each byte its own address), which
   reads as junk events.

   **What version 6 showed [2026-12-18, 22:02-22:04], and the real cause.** A 98-second
   sleep, CD pressed during it, no wake. The event log: task 6 ran often before the sleep,
   then "bus slept", then **nothing** until the case button woke the PC ("bus woke", then
   "PC message"). So there was no false "woke" (version 6's premise was wrong), and the CD
   presses never reached task 6's check at all. Yet keys are decoded in the timer 2
   interrupt (`1140`-`123B`), which sets `22h.4` and signals task 6 (`1233`) whatever the
   USB is doing. The answer is in task 6 itself: besides checking for a wake key it sends
   the PC reports, and before each it waits for the USB chip's "buffer free" signal (0C)
   **with no time limit** (`FF`), in 16 places (`28E3`-`2C78`). While the PC sleeps nothing
   empties the buffer, so once task 6 has anything to send after the PC stops reading
   (the last moments before a sleep, or any report during it), it is stuck until the PC
   wakes some other way, and never sees a wake key. Whether a CD wake worked was luck:
   short sleeps usually, longer ones rarely. B&O's own design has the same flaw; it
   relies on the PC answering a USB resume, which this PC doesn't.

   **Version 7 [built and emulator-tested, 2026-12-18].** `~/bm5/BLMedia-2.36-power-button-v7.hex`.
   The wake moves out of task 6 into the polling task, which drives the button output
   anyway, runs every pass (1-2 ticks), and never waits for the USB (its only USB wait,
   `3530`, times out after one tick). Each pass: if `ASLEEP` and a key has arrived
   (`22h.4`) that B&O's wake key check (`38E5`) accepts, press for 14 passes (about 1 s),
   then hold off for 150 passes (about 10 s) and forget the keys from that time. Task 6
   only hands a wake key over (back to its wait, `2839`); B&O's wake branch (`284D`) is
   restored and no longer reached. Kept from version 6: `ASLEEP` (set at `0861`, cleared
   by the PC's next message at `08C3`), the counters, the event log and opcode `1F`.

   How to read a failed wake: if "bus slept" didn't go up, the PC2 never saw the PC's USB go
   to sleep (the PC may cut USB power instead). If it did but "task 6 ran ... with the bus
   asleep" didn't, the key never reached task 6. If the checks said "no", the key or mode
   was wrong. If they said "yes" but no press followed, the fault is in the press itself.

   **Testing it safely:** set GNOME's power button action to "nothing" first
   (`gsettings set org.gnome.settings-daemon.plugins.power power-button-action 'nothing'`,
   normally `'interactive'`). Waking from sleep and switching on still work, because the
   hardware handles those, but a stray press while the PC is on is only logged
   ("Power key pressed short" in the journal) instead of shutting the PC down.

2. **Extra hardware:** a small board on standby power (an ESP32, for example) that listens to
   the BS5's IR_IN line and closes the power button contacts.
3. **Leave it:** the BS5's own controls wake the PC.

   **What version 7 showed, and every sleep compared [2026-12-19].** Sleep 09:50:57-09:56:35,
   CD pressed, case button needed. The event log has nothing between "bus slept" and "bus
   woke": task 6 never ran and the polling task never pressed. Across every sleep since
   version 2 (journal and session notes), the CD wakes that worked were all short: 18:48 (12 s)
   and 18:50 (7 s), both version 2. Version 2 also failed at 18:11 (53 s) and 19:00 (24 s).
   So no version has ever woken the PC after about 20 s of sleep: the problem is time in S3,
   not a change between versions. The IR decoder (`1140`-`123B`, in the timer 2 interrupt)
   sets `22h.4` for every valid telegram without conditions, so either no telegram arrives
   after about 20 s of S3, or the polling task stops, or the wake check (`38E5`) says no.
   Version 7's log can't tell these apart (only task 6's checks are counted). Not the IR eye's
   power: the PSU's 5 V standby feeds the PC2's 5 V standby, which feeds the BS5 [user, wired].
   In the long sleeps the keyboard and the BS5 couldn't wake the PC either, so the HP's USB
   ports change some time into S3. If the PC2's USB chip runs on the port's 5 V and loses it,
   it could hold its interrupt line (external 1) and stall the processor [guess]. Test without
   new firmware: sleep in s2idle (USB stays powered) for 2 minutes, then CD.

   **Every sleep, with what woke it [2026-12-19].** CD woke the PC at 18:48 (12 s asleep),
   18:50 (7 s), 19:03 (5 s), all version 2, and 19:20 (37 s, version 3). It failed at 18:11
   (53 s) and 19:00 (24 s) on version 2, and every time from version 4 on (19 s to 5½ min).
   No USB setting, reflash or udev change lines up with the successes. From a clean state
   (udev rule removed, restart): the keyboard wakes it (18 s, 23 s); CD fails (68 s); in
   s2idle CD works (12 s, 2½ min). The supply's lights go out about 2 s into deep sleep. In the
   BeoMaster this board itself switches the supply's +12 V, +6 V and -12 V off ("Power On
   SMPS") and lives on 5 V standby, so it was built to hear IR with those rails off. Here
   Mains_Fail is pulled up to 5 V standby through 4.7 kΩ [user]; P2.1 is probably Mains_Fail
   (low raises signal `17`, which nothing seems to wait for).

   **Version 7.1 [built and emulator-tested, 2026-12-19].** `~/bm5/BLMedia-2.36-power-button-v7.1.hex`.
   Version 7 plus logging only, in `0230`-`023A` (zeroed when the bus goes to sleep): the
   polling task's passes while the PC sleeps, IR telegrams decoded (a hook at `1233`, in the
   timer 2 interrupt) with the pass count at the last one and its device and key, P2.7 at the
   start and each change (event `7p`, and the pass count), and the audio task's power state
   (`00E3`). The BS5 software logs it as "PC2 diag sleep". One failed CD test shows whether
   the board kept running, whether it heard the Beo4, and what P2.7 did.

   **What version 7.1 showed: the IR signal stops reaching the board [proved, 2026-12-19].**
   Flashed 11:00. 100 s deep sleep: 2,047 polling passes (about 20 a second, the whole
   sleep), **0 IR telegrams**, case button needed. 4 s deep sleep: 130 passes, 7 telegrams
   (CD, device 01 key 92), pressed, woke. So the firmware runs through the sleep and does its
   job whenever a telegram arrives. P2.7 is not Power Good: low at the sleep's start and now
   (PC awake), high for part of the sleep.

   **The IR line, measured [user, 2026-12-19].** DIN pin 2 (5 V standby) stays at 5 V in deep
   sleep. Pin 3 (+12 V) falls to 0 in about 5 s. Pin 4 (IR): PC awake, about 2 V on a meter
   and dips to 0 with each Beo4 key; deep sleep, a few mV, and still dips to 0 on a key. On
   the PC2 (a spare board, unpowered), pin 4 goes through 10 kΩ to a diode whose anode is on
   ground (0 Ω): input protection, not a pull-up. So the PC2 doesn't hold the line up; the
   BS5 drives it, and in deep sleep the BS5's IR output loses its power although pin 2 keeps
   5 V, most likely because it runs from the +12 V (pin 3) inside the BS5, held up for a while
   by the BS5's own capacitors. A BeoMaster's "standby" kept its supply running (the manual
   gives a standby noise level, so the fan runs), so B&O never met this. Not done: feeding 12 V
   to pin 3 in deep sleep to prove it. The ST890C on the PC2 is a current-limited power switch
   (1.2 A), not part of the IR path.

   **A pull-up on the IR line doesn't help [measured, 2026-12-19].** The PC2's input has no
   capacitor (pin 4 → 10 kΩ → protection diode to ground → the input). With 10 kΩ from pin 4
   to pin 2 (5 V standby), pin 4 in deep sleep rose from a few mV to 0.5 V; with 5 kΩ (two
   10 kΩ in parallel) it stayed at 0.5 V. So the BS5's unpowered IR driver clamps the line
   through a diode into its dead supply; no resistor lifts it to the processor's "high" (about
   2 V). Resistors removed. (These tests ran with the spare PC2 board, original firmware; the
   line voltage doesn't depend on the board.) The BS5's wheel wakes the PC by a different
   route: its own USB controller, on USB power, when Linux's wake setting for it is on.
   Remaining fixes are inside the BS5 (power the IR driver from standby) or keep the main
   supply on in sleep.

## Still to map

The aim is a full description of what the firmware does, not only the power button. Still
to work through, task by task:

- **The options:** everything the `F6` option message sets (mode, reroute, compatibility and the
  other bytes), and what each mode changes besides waking. Mode 6 also passes keys differently.
- **The inputs:** how the input switch (latch F3.5), the S/PDIF receiver and the local and
  MasterLink sources are chosen (`E5`, `4240`), and what the board reports back.
- **Volume and tone:** the ramp state machine (`33C7`-`3493`), the volume table (`1E0C`), and
  how bass, treble, balance and loudness reach the chips (`1800`).
- **PowerLink:** the transmitter (`1409`-`157D`), the data messages, speaker sense (P1.4), and
  power control of the speakers.
- **MasterLink:** the serial interrupt (`3010`), the telegram tasks (2 and 7), addresses, the
  "audio master" role, and the clock telegrams the BS5 software sends.
- **The infrared path:** the receiver (`12FD`, `1696`), how a Beo4 telegram is decoded, the
  `C9`/`CC` fields, and what decides whether a key is passed to the PC or kept.
- **Reports to the PC:** every message type the board sends (`01`, `03`, `0A`, `12`, `1C`,
  `1D`, `41`, `49` …) and what triggers it.
- **The text strings** in the firmware (`GET_STATUS`, `CLEAR` … at `3680`): a debug or service
  interface **[unknown]**.

## Open questions

1. **Why the software calls the flash object `0x11`** while the firmware handles it as `0x10`.
2. **What P2.1, P1.6 and P2.3 are wired to.** The service manual's schematic would settle them.
3. **Task 3** (`439F`) and **signal `17`** (set when P2.1 is low).
4. **Why the USB wake signal doesn't wake this PC from sleep** when it wakes the USB port with
   the PC on. Not yet tried: another USB port, the BIOS wake settings.

## 19 December afternoon: USB wake was broken, then CD woke the PC through the PC2

- From the 14:31 start until a restart at 15:39, no USB device could wake the PC from deep sleep: not the keyboard, not the BS5 wheel, even with the PC2's USB and button wire unplugged. A restart cured it. Afterwards the keyboard and the BS5 wheel woke it after sleeps of 93 s and 3 min 40 s, also after re-running setup-standby-suspend.sh. So the setup script, the power-button wakes, the PC2 and a time limit were not the cause. If USB wake stops working again, restart before testing anything else.
- 15:58, the spare PC2 board (original B&O firmware, mode 6, 10k||10k pull-up from DIN pin 4 to pin 2): after a 46 s deep sleep, pressing CD many times woke the PC. The xHCI controller was credited, the BS5 and the keyboard were not.
- 16:02, the same with the PC2's USB unplugged: CD never woke it (the BS5 wheel did, after 72 s). So the BS5's own microcontroller does not wake on Beo4 keys, and the 15:58 wake came from the PC2 over USB, even though Linux showed its wakeup as disabled.
- So the original firmware can wake the PC over USB, as B&O meant. What fails in deep sleep is the IR signal reaching the PC2. With the pull-up the line rests at about 0.5 V and the keys pull it lower, which the PC2 sometimes decodes.
