# BeoSound 5 firmware (FEP)

Notes from reading B&O's BS5 firmware, started 21 December 2026. The BS5 is the
panel itself: wheel, laser pointer, buttons, IR eye, backlight and LED. Its
processor is a Renesas H8S/2215 (HD64F2215, 256 KB flash) on PCB01, powered
from 3V3 standby. B&O calls this processor the FEP (front-end processor).

## Files

- `installers/app/BLM_FW/9100255_SW_BS5_MaU_FEP_x.xxa.mot` (identical to
  `usb/firmwares/fep.mot`): the firmware as Motorola S-records, header
  "MasterUnmotr". 76,506 bytes.
- `BS5FEPUpdateDll.dll` in `BLM_Main` (BeoMaster 7.0.0.511) and an older one
  in the service tool `usb/tools/BM5MT`: B&O's updater. Exported functions
  `UpdateFEP(const char*, int)` and `CheckBS5()`. The class inside is
  `FEPUpdater2`.
- Work files: `~/bm5/bs5fw/` (`bs5fep.bin` the flat image, `boot.lst` and
  `app.lst` the disassembly, made with `h8300-hms-objdump -b binary -m h8300s`
  from the Ubuntu package `binutils-h8300-hms`).

## Layout of the flash

| Address | What |
|---|---|
| 0000-01FF | Vector table. Reset goes to 0200, every other vector to 2000 + 4×n |
| 0200-07FF | Bootloader: start-up and its EEPROM reader |
| 0280 | Magic value 27 11 19 74, then jump addresses 00002000 (program) and 00FFA7A0 (flasher in RAM) |
| 07A0-1FFF | The flasher. Copied to RAM at FFA7A0 and run from there |
| 1EEC | USB device descriptor of the flasher: 0cd4:1212, "BeoFlash 5" |
| 2000-21FF | The program's vector table: one BRA per vector into 2200-22AB |
| 2200-22AB | Interrupt stubs: RTE, or save registers, call the handler, RTE |
| 2400 | The program's start |
| 2800-13010 | The program |
| 12C1C | USB device descriptor of the program: 0cd4:1112, device version 1.38 |
| 3FFF0-3FFF6 | 01 26 61 01 0B 14 0C, probably version and build date |

The bootloader (0000-1FFF) is never part of an update: B&O's updater erases
and writes pages above it.

## How the bootloader decides

At reset (0200) the bootloader reads 4 bytes from the I2C EEPROM at device
address A0 into RAM. If they are 27 11 19 74, it copies the flasher to RAM at
FFA7A0 and runs it: the BS5 appears on USB as 0cd4:1212 "BeoFlash 5". If they
are anything else, it jumps to 2000 and the normal program starts (0cd4:1112).

So the switch into flash mode lives in the EEPROM, not in the flash. The
magic stays there until the flasher clears it, so an update that fails half
way should come back up in flash mode, not as a dead panel.

## How the program enters flash mode

HID feature reports (SET_REPORT type 3) go to the command handler at 3618;
output reports (type 2, the two-byte LED, backlight and click writes that
`services/input.py` sends) go to 3C02. Byte 0 of a feature report is the
command. Commands handled: 02 04 05 07 08 0A 0C 0D 0E 0F 11 12 14 16 17 19
1A 1C 1D 1F FC FD FE.

- **0E 'K' 'O' 'D'**: reads the EEPROM, writes 27 11 19 74 to it, reads it
  back, then sets the watchdog to reset the chip at once. The panel comes
  back as BeoFlash 5.
- **0F**: resets the chip through the watchdog, nothing else.

## The flasher's protocol

Read from the flasher itself (07A0-1FFF, run from RAM at FFA7A0; listing
`~/bm5/bs5fw/flasher.lst`). HID without report IDs:

- To the panel: 62-byte output reports `[length, command, arguments...]`,
  length counting the command and its arguments. Longer messages continue in
  further reports.
- From the panel: 16-byte input reports. The first is `[length, message...]`
  with up to 15 message bytes; if the message is longer, the next reports
  start with the length minus 15, minus 30, and so on. A message is
  `[reply code, data...]`; the reply code is the command plus one.
- Addresses and lengths are 4 bytes, most significant first.

| Cmd | Arguments | Reply | What it does |
|---|---|---|---|
| 01 | 00 | 02 | Start: marks every block unknown, sets bit 6 of port F (probably an LED). Any other argument: no reply |
| 03 | | 04 nblocks size(4) | Info: 12 blocks, 0x40000 bytes |
| 05 | n | 06 version(7) start(4) end(4) x(4) | Block n, plus the 7 bytes at 3FFF0 |
| 07 | start end | 08 00/FF | Erase the block that starts and ends exactly there. Refused for protected blocks |
| 09 | start end | 0A 00/FF | Get an erased block ready for writing |
| 0D | size data | | Write data into the block being written (size 0-3 = 1-4 bytes, FF = a full 128) |
| 0B | | 0C 00 | Finish the block being written |
| 11 | start end | 12 crc(2) | CRC-16/XMODEM (polynomial 1021, start 0) of a range |
| 0E | start end | 0F 03 address(4) data, repeated | Read memory, up to 128 bytes per reply |
| 15 | n | 16 FF 01, or FF | Check a block number |
| 17 | | 00 ... | Packet size |
| 18 | 00/other | | Record whether the host's check passed |
| 13 | | 14 00 | Leave: writes "BS5_" over the magic in the EEPROM (bootloader routine 02A0) and resets |
| 55 | | | Runs 02A0 only: clears the magic, no reset |

The flasher's block table (FFBE2A: start, end, protected flag):

| Block | Range | Protected | CRC in B&O's file |
|---|---|---|---|
| 0 | 00000-00FFF | yes | 3254 |
| 1 | 01000-01FFF | yes | 887B |
| 2 | 02000-02FFF | | A2B7 |
| 3 | 03000-03FFF | | 509C |
| 4 | 04000-04FFF | | 0DB0 |
| 5 | 05000-05FFF | | D194 |
| 6 | 06000-06FFF | | CFAB |
| 7 | 07000-07FFF | | 7421 |
| 8 | 08000-0FFFF | | E26F |
| 9 | 10000-1FFFF | | 5D2A |
| 10 | 20000-2FFFF | | 1D0F |
| 11 | 30000-3FFFF | | A188 |

The flasher refuses to erase blocks 0 and 1, so the bootloader can't be
overwritten through this protocol at all. B&O's updater (`FEPUpdater2`) names
the steps BootMode, PrepareProgramming, ErasePage, PrepPage, ProgramPage,
ProgramData, RequestCRC16, SendVerificationStatus and ExitBootMode, which
match 0E KOD, 01/03/05, 07, 09, 0B, 0D, 11, 18 and 13.

`tools/pc/bs5-flash.py` does the read-only part: `enter`, `info`, `crc`,
`read` and `exit`. Not yet tried on a panel. The first test: enter, info,
CRC of blocks 2-11 against the table above, read 0-3FFFF, exit.

## The program's USB side

- HID without report IDs: 6-byte input reports (navigation wheel delta,
  volume wheel delta, laser position, buttons, then two bytes the software
  ignores: byte 4 bit 6 is the backlight state), 2-byte output reports, and
  32-byte feature reports for B&O's commands.
- The configuration declares remote wakeup (attributes E0); the flasher's
  does not (C0).
- Interrupt 22 (IRQ6, the USB suspend and resume interrupt) runs 8620. On
  suspend it sets the USB state (FFA80C) to 6.
- 82A4 wakes the host: if the USB state is 6 and the host has allowed remote
  wakeup (UDRR bit 1), it sets UDRR bit 0 (DVR).
- The wheel and button code calls 82A4 whenever its state changes while the
  power state (FFA580) is 2 or 3. Call sites: 6818, 6830, 688E, 68A6, 7108,
  7292, 7314, 7B28.
- The program never executes SLEEP, so the processor keeps running while
  the PC sleeps.

## What is where in the flash

- 0000-1FFF bootloader and flasher (see above).
- 2000-27FF vector table, interrupt stubs, start-up.
- 2800-A7FF the program's code (about 32 KB).
- A800-123FF the click and sound recordings (about 31 KB). Disassembled as
  code they look like nonsense with port accesses; they are audio.
- 12400-13010 tables: the jump tables, the light-sensor curve (1247E), the
  laser-position decode table (12B2C), the USB descriptors (12C1C).
- 3FFF0 7 bytes: 01 26 61 01 0B 14 0C (version 26 61; the last bytes look
  like a date).

The system clock is the 16 MHz crystal (the USB clock setting, UCTLR = 1F,
is "16 MHz crystal tripled by the PLL"; nothing changes SCKCR).

## Interrupts

From the H8S/2215 manual (Rev. 9.00, `~/bm5/docs-dl/h8s2215.pdf`):

| Vector | Source | Handler | What it does |
|---|---|---|---|
| 22 | IRQ6, USB suspend/resume | 8620 | USB state |
| 40 | TPU1 TGI1A | 7124 | 10 kHz input scan (TPU1 counts 1600 clocks, no pin) |
| 64 | TMR0 CMIA0 | 5F2E | System tick: 7 software timers, callbacks at 12B0A |
| 68 | TMR1 CMIA1 | 2848 | End of a sound: stops timer 1 |
| 104 | USB EXIRQ0 | 82E6 | USB transfers |

IRQ0-5 are not used. The listing with register names is
`~/bm5/bs5fw/app_annot.lst` (names in `regs.json`, from the manual).

## Peripherals

| Part | Used for |
|---|---|
| D/A 0 + DTC + 8-bit timer 1 | Sounds: the DTC copies one sample per timer tick to the D/A |
| 8-bit timer 0 | System tick |
| TPU0 (TGRB_0, TGRD_0) | Backlight PWM dimming |
| TPU1 | 10 kHz interrupt for the input scan |
| A/D channels A-C | Light sensor and two analogue inputs (board version and BOM revision in the block diagram) |
| Port B bits 0-1 | I2C, bit-banged, to the EEPROM at A0 (5B70 read, 5C3E write) |
| Port 7 bit 1 | Standby LED |
| Port 3 bit 6 | USB connect (set when the USB side starts) |
| Port E (all), PG4, P1.4, P1.6, P3.5, P3.2 | Wheels, buttons and the laser pointer's position code |
| PD0-2, PD4, PD5, PC5-7 | Board version straps (FFA38E/F), which change the input bit layout |
| WDT | Reset (commands 0E, 0F) |

Port directions set at start-up (5FDA, again at 6042; 1 = output): P1 AF,
P3 59, P7 0F, PA 0F, PB FC, PC 13 (pull-ups E8), PD 80 (pull-ups 3F),
PE 00, PF 96, PG 0D.

## The output report (what our software sends)

Two bytes. Handler 3C02.

| Bits | Handler | What |
|---|---|---|
| byte 0, bits 0-3 | 2A1C | Play sound 0-12 (0 stops a running sound) |
| byte 0, bit 7 | 5814 | Standby LED on |
| byte 0, bit 4 | 5814 | LED blinks (250 ms timer) |
| byte 0, bit 6 | 5780 | Backlight on (with fading) |
| byte 0, bit 5 | 5780 | Second backlight flag |
| byte 1, bits 7-6 | 4EF8 | Backlight mode 1, 2 or 3 (changes the light-sensor behaviour) |

`services/input.py` sends bit 0 for a click, which is sound 1.

## The sounds

8-bit unsigned samples played at 16 MHz / 8 / 91 = 21,978 Hz. Saved as WAV
in `~/bm5/bs5fw/sounds/`.

| Sound | Address | Samples | Length |
|---|---|---|---|
| 1 | B156 | 1407 | 64 ms (the click our software uses) |
| 2 | A800 | 1408 | 64 ms |
| 3 | B6D5 | 18129 | 825 ms |
| 4 | A800 | 1408 | 64 ms (same as 2) |
| 5 | AD80 | 610 | 28 ms |
| 6 | FDA6 | 477 | 22 ms |
| 7-9 | | | none |
| 10 | FF83 | 9339 | 425 ms |
| 11 | AFE2 | 44 | 2 ms |
| 12 | B00E | 44 | 2 ms |

## The feature commands (normal mode)

Sent with SET_REPORT (feature), first byte the command; the answer is read
back with GET_REPORT (feature) from the buffer at FFA024.

| Cmd | What (as far as read) |
|---|---|
| 02 | Version and board version (FEP version, read by B&O's updater) |
| 04 / 05 | Read / write 19 bytes of product data in the EEPROM (type, item, serial number) |
| 07 | Short reply |
| 08 | Something on a 100 ms timer |
| 0A | Fills the reply from 65AA |
| 0C n | Read port n live: 1 P1, 2 P3, 3 P4, 4 P7, 5 P9, 6 PA, 7 PB, 8 PC, 9 PD, 10 PE, 11 PF, 12 PG |
| 0D n ... | Write a port's output register (test command) |
| 0E 'KOD' | Enter flash mode |
| 0F | Reset |
| 11 / 12 | Read / write 7 bytes in the EEPROM |
| 14, 16, 1C | Light sensor: raw A/D, and through the curve table |
| 17, 19, 1A, 1D, 1F | Not yet read |
| FC | Read 2 bytes of the EEPROM at 10A0 |
| FD | Backlight routine 4F44 |
| FE addr(4) len(2) | Send memory from any address as 6-byte input reports: the flash can be read without flash mode |

## Does the panel process IR?

No, as far as the program shows:

- No interrupt watches a pin: IRQ0-5 are unused, TPU0 drives the backlight,
  TPU1 is a plain 10 kHz timer.
- The 10 kHz scan reads only the wheels, the buttons and the laser position.
- No Beo4 key table, no pulse timing, nothing sent to the PC about IR.
- Inputs that the program never reads in normal use: P3.1, P3.7, PC2, PC3,
  PD3, PD6, PF0, PF3, PF5, PF6, PG1, port 9 and PA4-7 (only command 0C reads
  them).
- No output pin is toggled fast enough to re-transmit IR.

Tested 21 December 2026 (`~/bm5/work/bs5-port-watch.py`, BS5 software
stopped): every port read about 100 times a second through command 0C, 10 s
untouched, then 30 s of Beo4 keys pointed at the panel. No pin changed in
either phase (about 3,000 reads of each port while the keys were pressed,
where an IR input would have shown roughly 90 changes). The processor does
not see the Beo4.

So the IR eye's signal goes to DIN pin 4 through hardware only
(receiver, then the driver that dies when the 12 V goes), even though the
block diagram draws it next to the processor. Two ways to settle it without
opening anything: poll feature command 0C on each port while pressing Beo4
keys (a pin that flickers is the IR), or trace the receiver's output on
PCB01.

## Still to do

- Try `tools/pc/bs5-flash.py` read-only on the panel.
- The rest of the feature commands, the power states in FFA580, the
  backlight state machine (40CE), the laser decoding.
- Writing: erase, write and CRC check of one block, only after the reads
  match.

## Safety

- Never touch 0000-1FFF.
- Keep command 0E working in any patched program, or the only way back into
  flash mode is the chip's own boot mode (mode pins on the board).
- Test the protocol first with reads only (version, CRC of a page).
