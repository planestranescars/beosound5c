# Reverse engineering the BeoMaster 5: PowerLink and BeoLab 5

Last updated 2026-11-29. Two parts:

- **Part 1:** what is known, and what works.
- **Part 2:** how it was found, with the tools and commands, so the work can be continued.

Claims are marked **[proved]** (read directly from B&O code or firmware, or tested),
**[inferred]** (fits the evidence) or **[unknown]**.

---

# Part 1: What is known

## Where things stand

- **Works:** music on BeoLab 5 from the original ML-PL board (a PC2, USB `0cd4:0101`) with
  a dead BeoMaster motherboard, over **analog PowerLink or S/PDIF**. The BeoSound 5 wheel
  controls volume.
- **The key:** PowerLink *data* messages, sent with PC2 opcode `FA`. Without them, silence.
  Neither the original `masterlink.py` nor libpc2 sends them.
- **S/PDIF works too**, since the converters were changed at about 09:05 (back of the machine
  -> optical -> coax at the speaker).
- **The source message chooses the input [proved on the owner's speakers]:** CD plays S/PDIF;
  every other source tried plays analog PowerLink. See "Choosing the input".

### Choosing the input

`tools/pc/which-input-test.py --skip-check`, with S/PDIF connected. The board's balance was at
+9, so analog plays from one speaker and S/PDIF from both:

| Source message | Result | Source message | Result |
|---|---|---|---|
| CD (`0x12`) | S/PDIF | A.MEM (`0x11`) | Analog |
| CD, flag set | S/PDIF | A.AUX (`0x03`) | Analog |
| CD, state 1 | S/PDIF | RADIO (`0x01`) | Analog |
| CD, state 3 | S/PDIF | RADIO, flag set | Analog |
| N.MUSIC (`0x14`) | Analog | no source (`0x00`) | Analog |
| N.RADIO (`0x13`) | Analog | | |

So only the source number matters here, and CD is why B&O's BEOLAB 5 setting says CD.

**All 32 source numbers [proved, 2026-12-27].** `tools/pc/line-input-test.py`, with S/PDIF and
PowerLink both playing and nothing in LINE: CD (18) played S/PDIF, the other 31 played analog
PowerLink, and none was silent. So no source number by itself selects the speakers' LINE input.
Not tested: whether they take LINE when it has a signal, or in Option 1 or 4 (these are the
settings B&O's guide gives for LINE), or whether other fields of the message matter.

**CD means "S/PDIF if there is one".** With S/PDIF selected in the INPUT menu, unplugging S/PDIF
during playback made the speakers fall back to analog PowerLink (reported by the owner), and plugging it back
in switched them back. That also explains why analog played with CD before S/PDIF worked. B&O's guide does not describe it.

Still **[unknown]**: for a while on 2026-11-29, after S/PDIF first worked, the speakers were silent
on analog with CD and S/PDIF unplugged. One possibility is that they still saw a digital signal, for
example from a converter that kept sending one. An earlier idea, that the speakers remember having
seen S/PDIF, is contradicted by the fallback.

Built in: an **INPUT** menu item, shown only when `volume.type` is `powerlink` and
`volume.speaker_type` is `beolab5`. It calls `/mixer/input` on port 8768, and the choice is saved
as `volume.speaker_input` (`spdif` or `powerlink`). Analog uses RADIO. The owner has tried it
on the real speakers and it works.

### Physical setup

As of 2026-12-27 (reported by the owner), S/PDIF is wired all the way:

```
Ubuntu --USB--> CM102S dongle --pin 17, logic level--> ML-PL board S/PDIF in
                                                            |
                                                            +--> PowerLink (audio, power, data) --> BeoLab 5
                                                            |
                                                            +--> SPDIF OUT --coax--> BeoLab 5 DIGITAL IN
```

No hum from a ground loop has been noticed. The board's SPDIF OUT goes through a transformer
(service manual 7.3). Until some time after 2026-11-29 the S/PDIF link went through a coax to
optical converter at the back of the machine and an optical to coax converter at the speaker;
the tests from November below used that.

Ubuntu's output is the CM102S **Digital Stereo
(IEC958)** profile. `masterlink.py` runs with `volume.speaker_type: "beolab5"`.

### Evidence, in order

| Test | Result | Shows |
|---|---|---|
| Power and volume commands, no `FA` | Speakers on, silent | Not enough |
| With `FA`, before 08:12 | Silent | Something else was also wrong |
| Dongle switched from Analog Stereo to IEC958 (08:12), with `FA` | **Music** | Working setup |
| Same, without `FA` (`--no-data`) | Silent | `FA` is needed. Caveat: Spotify was turned down for this run |
| S/PDIF unplugged at the speakers | Music continues | The audio is analog |
| S/PDIF unplugged, analog switched off in the board (`E5 04`) | Silent | Confirms analog **[proved]** |
| S/PDIF plugged in, analog off, 12 source messages, volume 30 | Silent | S/PDIF was not reaching the speakers then |
| New converters, then balance marker and 11 source messages | CD: both speakers; others: one | Source picks the input |

Why the IEC958 switch helped is **[unknown]**. Line-out had already played with the analog
profile, and quieter test levels were also in use at the time. In the 12-message test,
"CD, state 1" may not have been listened to, and the speakers were not power-cycled.

## The PowerLink data messages [proved]

```
Volume   FA 30 D0 65 80 <0x28 + 2*vol> <vol>           vol = 0..90
Mute     FA 30 D0 65 90 00 FF
Source   FA 38 F0 <src*8> 40 <state*16 + flag*2> <track>
```

Built as bit fields, most significant bit first:

| Volume message | Bits | Source message | Bits |
|---|---|---|---|
| `30` | 8 | `38` | 8 |
| `D0` | 8 | `F0` | 8 |
| 6 | 4 | source * 8 | 8 |
| 5 | 4 | 4 | 4 |
| 4 | 3 | 0, 0, 0 | 2 + 3 + 1 |
| mute | 1 | state | 2 |
| 0 | 4 | 0 | 2 |
| table[vol] | 8 | flag | 1 |
| vol | 8 | 0 | 1 |
| | | track | 8 |

- The last four volume fields are only sent in B&O system configurations 4 to 10.
- `table[vol]` is `0x28 + 2*vol` for 0 to 90.
- `state`: 0 playing. B&O maps its activity codes 1, 2, 3, 4 to 3, 0, 1, 2.
- `flag`: had no effect on the input in our test. B&O sets it when no source is active, or when the active source's type is 5 to 9.
  Which sources those are is **[unknown]**.
- `track`: copied from the active source; meaning **[unknown]**.
- B&O sends on changes only, at most one message per 340 ms.

### Source numbers

From the lookup in the source-message code (B&O key code, then PowerLink source):

| Key code | Source | Key code | Source |
|---|---|---|---|
| 81 | 1 (RADIO) | 8A | 10 |
| 82 | 2 | 8D | 7 |
| 83 | 3 (A.AUX) | 91 | 17 (A.MEM) |
| 85 | 5 | 92 | 18 (CD) |
| 86 | 6 | 93 | 19 (N.RADIO) |
| | | 94 | 20 (N.MUSIC) |

Anything else gives 1. The numbers are **[proved]**; the names in brackets are standard
Beo4 key names **[inferred]**.

### The SPEAKER TYPE setting [proved]

SETTINGS > SOUND > SPEAKER TYPE = BEOLAB 5 stores `StaticPLAdr = 0x12` (18, CD). Any other
choice stores 0. A non-zero value replaces the source number in every source message, so in
BEOLAB 5 mode it is always CD. No other effect was found. The menu item only appears when
speakers are sensed on PowerLink (`PLSpeakers` in the registry, read as 1 if missing).

## PC2 opcodes

USB frame: `60 <length> <opcode> <data...> 61`. The opcode is *service* (top 3 bits) plus
*object* (bottom 5 bits). Services include `E0` set, `20` get, `A0` and `80`.

| Opcode | Firmware handler | Effect |
|---|---|---|
| `E3 v b t bal` | `0F36` | Stores target volume, sets bass, treble, balance. Bit 7 of `v` is loudness |
| `E4 01` | `0998` | Releases the Masterlink bus lock. Not "activate source" |
| `E5 a d 0 m` | `4240` | `a`: 01 local input, 04 Masterlink; **any other value, including 00 and 03, leaves the input switch unchanged**. `d`: Masterlink output |
| `E7 x` | `09C2` | Masterlink receive mode. **`E7 FF` reboots the PC2** |
| `EA FF` / `EA 00` | `3FA4` | Speaker-on bit set / ramp down, then clear |
| `EA 81` / `EA 80` | `3FA4` | Unmute and ramp up / ramp down |
| `EB v`, `80`, `81`, `82`, `83` | `268A` | Set volume / +1 / -1 / +2 / -2 |
| `EC`, `ED`, `EE`, `EF` | `4152`, `4100`, `0F08`, `41A4` | Bass, treble, balance, loudness |
| `F1 xx` | `0AF5` | Factory tests (below) |
| `F2 x` | `0CC4` | Pin P1.6 or an unread flag; no relevant effect found |
| `F6 ...` | `0DAD` | Masterlink address filter / system option |
| `F9 x` | `0E4E` | Fan duty |
| **`FA` + 6 bytes** | `0E6D` | **PowerLink data message.** First byte must be `30` or `38` |

Useful factory tests: `F1 25` selects the local input, turns the speakers on, unmutes, sets
volume 72 and flat tone. `F1 26` is similar at volume 89. `F1 27` sends a test data message.
`F1 30` checks the speaker-sense pin. They are documented, not recommended for casual use.

Messages from the board: `01`/`41` Masterlink status; `03` and `1D` volume and tone; `0A x`
pin P1.4 (believed to be speaker sense; polarity **[unknown]**, always 0 so far); `12` pin
P1.6; `1C` temperature; `49` firmware version.

**The volume it reports is only what the firmware stored.** It ignores whether the volume
chip answered.

## Firmware map (BLMedia.hex 2.36, 8051, P89V51RD2)

How the firmware as a whole is organised, and the power button, are in
[pc2-firmware.md](pc2-firmware.md).

| Address | Purpose |
|---|---|
| `08C3`-`08E4` | Opcode dispatch, jump table at `08E5` |
| `0E6D` | `FA`: checks for `30`/`38`, copies 9 bytes to XRAM `D4`-`DC`, sets flag 22h.3 |
| `1409`-`157D` | Bit transmitter. Output flag 21h.7, inverted onto P1.7 at `1060` |
| `12FD` | Receiver for the same pulse format (Beo4 and similar) |
| `1800` | Audio hardware routine: R7 selects one of 21 functions |
| `1DF0`, `1DFC` | I2C setup tables (S/PDIF receiver, TDA7409) |
| `1E0C` | Volume table, 6 bytes per step: gain, 2nd gain, balance base, attenuator, bass, treble |
| `33C7`-`3493` | Volume ramp state machine (XRAM `017E`, `017F`, `0180`) |
| `3493`-`34FF` | Polling, including P2.7, taken to be power-good |
| `3A91` | Audio start-up task; polls the S/PDIF receiver through `4697` |
| `3578`-`3680` | Bit-banged I2C on P1.0 and P1.1 |

Two output latches are written through P0, with shadows in XRAM `F3` and `F4`:

| Bit | Meaning |
|---|---|
| F3.3, F3.4 | Mutes, 1 = playing; F3.4 for Masterlink out; F3.3 perhaps line-out **[inferred]** |
| F3.5 | Input switch: 0 local, 1 Masterlink |
| F4.0-1 | PowerLink attenuator |
| F4.3 | Speakers on (`EA FF`) |
| F4.6-7 | Follow the P2.7 input; purpose **[unknown]** |
| P3.5 | High when unmuted; believed to be the PowerLink mute **[inferred]** |

### On the wire

Emulating the transmitter with our bytes **[proved]**: both messages are sent and their bits
decode back correctly. The first byte is shortened (`30` goes out as `001100`, `38` as
`001110`), and the firmware omits some low bits that carry nothing: the second byte is cut
to its top five bits, and in source messages so is the source byte (`10010` = 18).

Assuming a 14.7456 MHz crystal **[inferred]**: pulses of 1.56 ms, spaced 3.1, 6.3 or 9.4 ms
for "bit is 0 after 1 / same as last / 1 after 0", a 15.6 ms start gap, about 302 ms per
message. That is B&O Datalink timing, and fits the 340 ms limit. That P1.7 is the PowerLink
Data pin is **[inferred]**, now well supported because the messages make the speakers play.

## Audio path (service manual 7.3)

```
S/PDIF in -> receiver -> DAC -> input switch -+-> line-out
                  |                           +-> TDA7409 volume -> attenuator -> PowerLink L/R
                  +-> transformer -> SPDIF OUT socket
```

- Line-out is **after** the input switch and **before** the volume control. On Masterlink
  input it is silent, and it stays that way after power-off, because `E5 00` does not move
  the switch.
- The manual names a MAS3530 DSP, but the board has a CS8416 receiver: its marking, `8416CN`, was
  read on 2026-12-28 **[proved]**. Its setup table at I2C address `0x20` (12 bytes:
  `20 00 08 10 4b 20 80 85 18 00 00 3f`) sets a pass-through to SPDIF OUT **[inferred]**.
- Level: wheel 100% is `volume.max`; B&O's scale is 0 to 90. Table gains look like 1 dB steps
  **[inferred]**: about -46 dB at 25, -31 at 40, -11 at 60, -5 at 70, before the attenuator.

### PowerLink pins (service manual 6.4)

| Pin | Signal |
|---|---|
| 1 | Power up: on at least 2.5 V, off at most 0.5 V |
| 2 | Signal ground |
| 3, 5 | Audio L, R: 0 to 6.5 V RMS |
| 4 | Loudspeaker ON: on at least 2.5 V, off at most 0.5 V |
| 6, 7 | Data (high over 3.5 V, low under 0.8 V), data ground |
| 8 | Not used |

### BeoLab 5 user guide (B&O 3511123)

- Use fully mounted Power Link cables; with the thin type "the loudspeaker will not play".
- Digital is connected *as well as* Power Link, for best quality "when playing digital
  sources (CD's)". It does not say how the speaker chooses.
- DIGITAL IN is coax S/PDIF carrying both channels; DIGITAL OUT feeds the next speaker. Set
  RIGHT-LEFT on each speaker.
- Option 0 (factory) is for a B&O system. Options 1 and 4 are for other systems, where a
  Beo4 sets the speaker's own volume.

## Software added to this project

| File | Purpose |
|---|---|
| `services/lib/powerlink_data.py` | Builds and sends the messages, with spacing and repeats |
| `services/masterlink.py` | Uses it when `volume.speaker_type` is `beolab5` |
| `services/router.py`, `web/softarc/speaker_input.html` | The INPUT menu item and its page |
| `tests/unit/python/test_powerlink_data.py`, `test_speaker_input_menu.py` | Unit tests |
| `tools/pc/powerlink-data-test.py` | Manual test with the PowerLink messages |
| `tools/pc/which-input-test.py` | One-speaker marker test: analog or S/PDIF |
| `tools/pc/spdif-input-test.py` | Analog-off test for S/PDIF (`--cycle`, `--auto`, `--quiet`) |

The repeats (15 s while waking, then every 10 s) are our precaution; B&O does not do them.

## Open questions

1. **Why S/PDIF did not play earlier.** This was resolved by new converters. The old advice: measure it at the speaker plug: about 0.5 V
   peak to peak, with the cable attached, while music plays. It needs no speaker sound. Then
   try a source known to work before (the Realtek adapter), and `--cycle`.
2. **Whether the owner's old setup differed.** They used A.AUX with external S/PDIF, which
   overrode PowerLink audio while PowerLink still set the volume. In B&O's software A.AUX is
   a USB sound input (`AAuxUsbSoundPlaybackMgr` in `BeoSound5.exe`). Whether B&O's frame
   for it differs from ours, beyond source 3, is **[unknown]**.
3. The `flag` and `track` fields, and which parts of the messages matter.
4. Speaker sense (`0A`) polarity, and what F4.6-7 and P2.7 do.
5. Why the IEC958 profile mattered, if it did.

---

# Part 2: How it was done

## The starting point

We could power the speakers but not hear them. Guessing at settings (libpc2's
`SystemConfiguration` values and routing bytes) got nowhere. What worked was reading B&O's
own program and the board's firmware, and comparing them with what we send. The idea of
running the old Windows install in a virtual machine to record USB traffic was dropped:
turning on VT-x caused disk errors on this PC, and reading the files was enough.
**Do not enable VT-d here.** The errors are most likely a kernel bug in VT-d on Haswell; VT-x
alone, with `intel_iommu=off`, should be safe. See
[Disk errors after turning on virtualization](ubuntu-pc.md#disk-errors-after-turning-on-virtualization).

## Step by step

1. **Get the files.** The B&O service tool archive (`BM5 Servicetool.7z`) holds the factory
   USB image, the service manual and other manuals.
2. **Open the USB image.** `bm5 imageusb.bin` is a raw disk after a 512-byte header:
   `tail -c +513`. Its MD5 matches the log supplied with it. `7z` lists the FAT32 files.
3. **Choose targets.** `firmwares/BLMedia.hex` (firmware), `tools/BM5MT/BeoIpcML.exe` (talks
   to the board) and `images/Image700.GHO` (the BeoMaster's disk). The board reports firmware
   `02 36`, and `fw.ini` says `ml=2.36`, so this is the same firmware.
4. **Read the manuals first.** `pdftotext` and a search found the SPEAKER TYPE menu, the
   PowerLink pinout, and a block diagram showing "PL Data" from the microcontroller.
5. **Disassemble the firmware.** A small 8051 disassembler, then:
   - find the opcode dispatch by its `ANL A,#1F` and `JMP @A+DPTR`;
   - follow each opcode handler to the hardware routine `1800`;
   - notice `F1` (factory tests), which describe known-good sequences;
   - notice `FA`, which nobody sends, and which fills a buffer and starts a transmitter.
6. **Find `FA` in the software.** Searching `BeoIpcML.exe` for strings gave "Do not send
   PL-data for BeoPort" and "Sending PL-standby". The class built next to the first string
   handles SOURCESTATUSCHANGE, POWERSTATUSCHANGED and SOUNDSTATECHANGED. It calls a send
   function with codes 5 and `0x18`, which a lookup table turns into service `E0` and object
   `1A`: opcode `FA`. So the two ends agree.
7. **Decode the messages** by reading the bit-packing calls (value, number of bits), and
   check with an emulation of the packing.
8. **Check the firmware end** with a small 8051 emulator running the real transmitter code.
   Decoding its output gives back the bits put in.
9. **Find the speaker setting.** The service-tool program did not contain it, so the Ghost
   image was unpacked. It contained the 7.0 installer, from which `BeoIpcComObjects.dll` came.
10. **Compare versions.** 7.0 builds the messages identically to 6.2.
11. **Test on hardware**, change one thing at a time, and use a control run (`--no-data`).

## The Ghost image

`Image700.GHO` is a chain of records. After a 2-byte type and 2 flag bytes comes a magic
number, `d8 18 2f 01` (a second, `a7 cc 04 00`, appears later), then a 2-byte length, then
data:

| Type | Content |
|---|---|
| `0x0104` | Directory entry (8.3 name, long-name pieces) |
| `0x0002` | File data block, zlib compressed (32 KB) |
| `0x0102` | Last data block of a file |
| `0x0103` | End of file, with checksum |

`w3.py` maps the records and `w4.py` rebuilt one file, `BeoMaster5.exe`. It is an
InstallShield launcher: after its sections (offset `0xC4000`) comes a count, then for each
file a name, path, version and size as UTF-16 text, then the data. `unshield` unpacks
`data1.cab` into 293 files.

## Tools and how to run them

Working folder: `~/bm5` (about 12 GB). **It is not in git and has no backup.** B&O's files
must not be added to this repo.

```
P=~/bm5/re/bin/python          # has capstone and pefile
W=~/bm5/work
B=~/bm5/installers/app/BLM_Main
```

| Tool | Use | Example |
|---|---|---|
| `dis51.py` | Disassemble firmware | `python3 -I $W/dis51.py ~/bm5/fw.bin > fw.lst` |
| `emu51.py` | Run the transmitter on a message | `cd $W; python3 -I emu51.py 38 F0 90 40 00 01` |
| `dec.py` | Decode emulated waveforms to bits | `cd $W; python3 dec.py` |
| `emu.py` | Emulate the packing (needs `cd ~/bm5/usb/tools/BM5MT`) | `$P -I $W/emu.py` |
| `xref.py` | Find a string and its uses | `$P -I $W/xref.py $B/BeoIpcML.exe "SOUNDSTATECHANGED"` |
| `d86.py` | Disassemble (hex address, hex length) | `$P -I $W/d86.py $B/BeoIpcML.exe 426eae0 1d0` |
| `calls.py` | Find callers of an address | `$P -I $W/calls.py $B/BeoIpcComObjects.dll 419fa10` |
| `ops.py` | Find code loading a byte value | `$P -I $W/ops.py $B/BeoIpcML.exe 18 \| grep " cl,"` |
| `s.py` | Search the unpacked disk image | `python3 -I $W/s.py "beolab"` |

Every tool above was run to check it. `fw.lst` is the firmware listing; it is worth opening
beside the map above.

### Files

| File | Size | SHA-256 starts |
|---|---|---|
| `usb/firmwares/BLMedia.hex` (the same in the 7.0 installer) | 53,916 | `39b282e5cc359b30` |
| `fw.bin` (made from it) | 18,655 | `e6fbba881ed0065f` |
| `usb/tools/BM5MT/BeoIpcML.exe` 6.2.0.1327 | 737,096 | `1e21c1ec5a5aca77` |
| `installers/app/BLM_Main/BeoIpcML.exe` 7.0.0.511 | 1,145,200 | `83be83917e8ad1c7` |
| `installers/app/BLM_Main/BeoIpcComObjects.dll` 7.0 | 190,320 | `1335deafb57d387c` |
| `installers/BeoMaster5.exe` | 200,254,160 | `dad867921f09d6a4` |
| `usb/images/Image700.GHO` | 1,573,768,887 | `1ebef09f7e690ef9` |

Not used, and safe to ignore: `usb.img`, `usb.bin`, `fs/`, `gho.raw` (only for `s.py`).

### Addresses in the PL-data class

| Purpose | 6.2 | 7.0 |
|---|---|---|
| Constructor | `4215790` | |
| Add bits to the message | `4215c70` | `426e868` |
| Reset the message | `4215970` | `426e5b0` |
| Read the active source and state | `4215d48` | `426e940` |
| Build volume message | `4215ee8` | `426eae0` |
| Build source message | `4215fa8` | `426eba0` |
| 340 ms timer | `4215bb4` | `426e7ac` |
| Send source / send volume | `4215e84` / `4215e28` | `426ea7c` / `426ea20` |
| Source number lookup | `4215994` | `426e5d4` |
| Volume table | `4223844` | |
| Service, object tables | `422378c`, `42237b0` | |

`BeoIpcComObjects.dll` 7.0: SpeakerType setter `41a0ab4`, registry reader `419f8xx`, writer
`419fa10` (index 5 is `StaticPLAdr`, 6 is `PLSpeakers`).

## Useful facts about B&O's code

- `BeoIpcML.exe` is Borland (its libraries are `vcl50.bpl` and similar). Object methods are
  called through tables (`call [reg+offset]`), so searching for a function's address often
  finds only its table entry.
- Registers carry arguments: EAX is the object, then EDX, then ECX. In message sends, `dl` is
  the service index and `cl` the object index.
- Debug strings are plentiful, in English and Danish ("NU SKRIVER VI SPEAKERMODE"). They
  are the fastest way in.
- "SPEAKERMODE" there is a TV surround setting, not the BeoLab 5 one.
- Settings live in `Software\Bang & Olufsen\Beolink PC` (`StaticPLAdr`, `PLSpeakers`,
  `DefaultVolume`, `RSIenabled`, `SSIenabled`).
- `BeoSound5.exe` (43 MB) is Microsoft C++ with about 1,600 full function signatures and 290
  source-file paths in its strings. It is the main interface and the richest target.
- The decoded `BeoIpcML.exe` 6.2 is from the service tool; 7.0 is what ran on the BeoMaster.

## Mistakes worth not repeating

- **Trusting the board's own reports.** It reported volume 70 from memory.
- **Testing while something masked the result.** Several tests ran with S/PDIF connected, or
  at volumes too low to hear.
- **Not checking the PC's output.** The profile was on "Analog Stereo" in plain sight.
- **Plausible explanations presented as facts:** SystemConfiguration, the chassis SPDIF OUT
  socket, the IEC958 profile fixing S/PDIF, the converter loading the dongle's pin, and a bad
  board reset. Each was wrong or unproved.
- **Tests that leave the board changed.** The analog-off test left the input switch on
  Masterlink, making line-out nearly silent.
- **Strings that look like matches.** `421ff66` in 7.0 loads `0x18`, but it is an error code,
  not a sender.

## Good next targets

1. **A.AUX and S/PDIF in `BeoSound5.exe`:** search for `AAuxUsbSoundPlaybackMgr` and
   `AauxGain`, then see which BeoIpcML calls it makes.
2. **The `flag` rule:** `BeoIpcML.exe` 6.2 `4219450` and the type byte at object offset
   `+0x30`, to list source types 5 to 9.
3. **The `track` byte:** where object offset `+0x6C` is written.
4. **Speaker sense:** how the `0A` message becomes `SpeakersAvailable`.
5. **What else is reported:** `RSIenabled` and `SSIenabled`, set by the MLGW registry files
   in `BLM_MLGW`.
6. A tool such as Ghidra would make `BeoIpcML.exe` and `BeoSound5.exe` much easier to
   follow than the small scripts here. It is not installed.

## Related documents

- [pc2-firmware.md](pc2-firmware.md): how the PC2 firmware is organised (tasks, interrupts,
  pins), the power button, and waking the PC.
- [ubuntu-pc.md](ubuntu-pc.md): running the system on an Ubuntu PC.
- [audio-setup.md](audio-setup.md): the `speaker_type` setting.
- [masterlink-roles.md](masterlink-roles.md): Masterlink roles.
