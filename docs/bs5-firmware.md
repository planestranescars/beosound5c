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

## The flasher's commands (from the updater's messages)

`FEPUpdater2`: BootMode, PrepareProgramming, ProgramFlash, ErasePage(n),
PrepPage(n), ProgramPage(n), ProgramData, RequestCRC16(page), 
SendVerificationStatus, ExitBootMode. The command names it logs:
ATI_REQUEST_FLASH_INIT_COMMAND, ATI_FLASH_GET_INFO_COMMAND (reply 6 bytes),
ATI_FLASH_GET_BLOCK_INFO_COMMAND (reply at least 15 bytes),
ATI_PROGRAM_BLOCK_COMMAND (reply ATI_STATUS_OK), and a CRC-16 check per page.
The byte values are still to be read from the flasher at 07A0-1FFF.

## Interrupts the program uses

Vectors 22, 40, 64, 68 and 104 have handlers (8620, 7124, 5F2E, 2848, 82E6);
all others return at once. Which peripheral each one is still needs the
H8S/2215 hardware manual. The handler at 8620 talks to an external device at
C000C3 on the processor's bus.

## Still to do

- The flasher's command bytes, so a Linux tool can update the BS5.
- What each interrupt and feature command does: wheel, laser, buttons, IR,
  backlight, LED, USB suspend and resume.
- Whether the program sees the Beo4's IR while the PC sleeps, and whether it
  could send a USB remote wakeup on IR the way it does for the wheel.

## Safety

- Never touch 0000-1FFF.
- Keep command 0E working in any patched program, or the only way back into
  flash mode is the chip's own boot mode (mode pins on the board).
- Test the protocol first with reads only (version, CRC of a page).
