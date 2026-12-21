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

## Interrupts the program uses

From the H8S/2215 manual (Rev. 9.00, `~/bm5/docs-dl/h8s2215.pdf`):

| Vector | Source | Handler | What it does |
|---|---|---|---|
| 22 | IRQ6, USB suspend/resume | 8620 | USB state |
| 40 | TPU1 TGI1A | 7124 | A 4-phase measurement on TPU1 |
| 64 | TMR0 CMIA0 | 5F2E | System tick: 7 software timers, callbacks listed at 12B0A |
| 68 | TMR1 CMIA1 | 2848 | One-shot: stops itself |
| 104 | USB EXIRQ0 | 82E6 | USB transfers |

TPU channel 0 is the backlight's PWM (TGRB_0/TGRD_0, 3C84 and 3F90). The
listing with register names is `~/bm5/bs5fw/app_annot.lst`, and the names
come from `regs.json` (taken from the manual's register list).

## Where is the IR?

Not found yet. None of the external-pin interrupts (IRQ0-5) is used, and
TPU0 is the backlight. The block diagram in the service manual draws the IR
receiver going into the processor, and IR_TX coming out of it to DIN pin 4,
but the program may only gate the signal, or the path may be hardware. The
quickest way to settle it: trace, on PCB01, which pin of the HD64F2215 the IR
receiver's output reaches, and which pin drives IR_TX. The pin number gives
the port, and the port gives the code.

If the program does decode IR while the PC sleeps, a small patch could call
82A4 on a Beo4 key, as the wheel does. The board also has a "Debug
Connector" (block diagram), probably the way in for Renesas' E10A debugger
or the chip's own boot mode.

## Still to do

- Try `tools/pc/bs5-flash.py` read-only on the panel.
- Find the IR pins (above), then the IR code.
- The feature commands one by one, the power states in FFA580, the laser.
- Writing: erase, write and CRC check of one block, only after the reads
  match.

## Safety

- Never touch 0000-1FFF.
- Keep command 0E working in any patched program, or the only way back into
  flash mode is the chip's own boot mode (mode pins on the board).
- Test the protocol first with reads only (version, CRC of a page).
