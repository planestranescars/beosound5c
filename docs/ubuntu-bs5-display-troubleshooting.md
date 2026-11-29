# Ubuntu PC and BeoSound 5 display troubleshooting

Notes from running the BeoSound 5c project on an Ubuntu PC in place of the
original BeoMaster, with the BS5 display driven from the PC. **The display now
works.** This records the working setup, the two faults that had to be found,
and what was tried along the way.

## Summary

- **Status (2026-11-27): working.** The BS5 shows a correct picture at
  1024x768. The Acer monitor on `VGA-1` keeps working alongside it.
- **Fault 1: black screen.** Every early test forced the wrong connector.
  Through a passive DP-to-HDMI adapter, the port must be driven as `HDMI-A-1`,
  not `DP-1`. See [Fault 1](#fault-1-black-screen-wrong-connector-forced).
- **Fault 2: wrong colours.** Once a picture appeared, the red channel was
  garbled (black showed as orange, red as black). The cause was the
  HDMI-to-mini-HDMI cable, a hardware fault. See
  [Fault 2](#fault-2-wrong-colours-faulty-cable).
- The working setup needs a GRUB boot option and an EDID override file on this
  PC. Neither is part of the project repository. See
  [Working configuration](#working-configuration).

## Working configuration

### Signal path

```text
PC DisplayPort socket → passive DP++ to HDMI adapter (Amphenol, no power lead)
  → HDMI-to-mini-HDMI cable → BS5 display
```

The Acer monitor is on the PC's separate VGA output (`VGA-1`).

### Boot option

`/etc/default/grub`:

```text
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash video=HDMI-A-1:D drm.edid_firmware=HDMI-A-1:edid/beosound5.bin"
```

- `video=HDMI-A-1:D` forces the HDMI/DVI connector on. The BS5 does not
  signal hot-plug, so it is not detected without this.
- `drm.edid_firmware=…` supplies an EDID because the BS5 provides none.
- Do **not** put a resolution in `video=`. See
  [Timing](#timing-no-resolution-in-video).

### Files

```text
/lib/firmware/edid/beosound5.bin           synthetic 128-byte EDID, 1024x768@60 (VESA DMT, 65 MHz)
/etc/dracut.conf.d/beosound5c-edid.conf    puts the EDID and i915 into the initramfs
```

`beosound5c-edid.conf` contains:

```text
install_items+=" /lib/firmware/edid/beosound5.bin "
force_drivers+=" i915 "
```

Ubuntu on this machine builds initramfs images with **dracut**, not
`initramfs-tools`. After changing either file or the GRUB line, run:

```text
sudo update-grub
sudo dracut --force
```

### Checking it is active

```text
$ cat /sys/class/drm/card1-HDMI-A-1/status
connected
$ cat /sys/class/drm/card1-DP-1/status
disconnected
```

If GNOME starts with the BS5 disabled, enable it in **Settings → Displays**.

### Booting without the override

If a change stops the PC booting properly, hold **Esc** (or Shift) at power-on
for the GRUB menu, press **e** on the Ubuntu entry, delete the `video=…` and
`drm.edid_firmware=…` options, and press **Ctrl+X**.

## Fault 1: black screen (wrong connector forced)

On this Haswell `i915` GPU, one physical DisplayPort socket (DDI B) is exposed
as **two** DRM connectors:

| Connector  | Signal             | Works through a passive DP++ → HDMI adapter? |
|------------|--------------------|-----------------------------------------------|
| `DP-1`     | native DisplayPort | No: needs DP link training with a DP sink      |
| `HDMI-A-1` | TMDS (HDMI/DVI)    | Yes: what a passive dual-mode adapter carries  |

The adapter has no power lead, so it is a passive DP++ adapter. A Samsung
monitor on the same adapter came up on **`HDMI-A-1`**, which shows the adapter
path uses the TMDS connector. Every BS5 test instead forced **`DP-1`**, so the
driver tried native DisplayPort link training into an adapter that can only
pass TMDS:

```text
[drm] forcing DP-1 connector on
[CONNECTOR:75:DP-1][ENCODER:74:DDI B/PHY B][DPRX] Failed to enable link training
```

No signal reached the panel, so none of the resolution or EDID changes could
help. Forcing `HDMI-A-1` instead produced a picture on the first boot.

The BS5 does not signal hot-plug or provide an EDID. That is why the Pi
installer sets `hdmi_force_hotplug=1`, and why the PC needs a connector forced
on and an EDID supplied.

### Timing: no resolution in `video=`

A resolution in `video=` (for example `1024x768@60e`) makes the kernel
generate a CVT timing: 63.5 MHz / 59.92 Hz. The Pi installer
(`install/modules/boot.sh`) sets `hdmi_group=2` / `hdmi_mode=16`, which is
VESA DMT 1024x768@60 at 65 MHz. The synthetic EDID's preferred timing matches
that. With `video=HDMI-A-1:D` and no resolution, the EDID timing is used.

## Fault 2: wrong colours (faulty cable)

With the picture showing, the colours were wrong:

| Shown        | Seen on the BS5 | Blue | Green        | Red                         |
|--------------|-----------------|------|--------------|-----------------------------|
| white        | white           | ✓    | ✓            | ✓                           |
| yellow       | yellow          | ✓    | ✓            | ✓                           |
| purple       | purple          | ✓    | ✓            | ✓                           |
| cyan         | white           | ✓    | ✓            | on when it should be off    |
| green        | yellow          | ✓    | ✓            | on when it should be off    |
| black        | reddy orange    | ✓    | slightly on  | on when it should be off    |
| red          | black           | ✓    | ✓            | off when it should be on    |

Blue and green were correct. Red was garbled, and not consistently: sometimes
on when it should be off, sometimes the reverse. A colour profile, the wrong
RGB range or the wrong colour format would shift every colour in the same
direction. It would not leave two channels untouched.

HDMI carries red, green and blue on separate wire pairs. One pair delivering
scrambled data, with the other two intact, points at a bad connection on that
pair. The HDMI-to-mini-HDMI cable was the only part of the path the Samsung
test had not covered (the Samsung has a full-size HDMI socket). Dealing with
that cable fixed the colours. Mini-HDMI plugs are easy to leave not fully
seated.

Ruled out first: setting the BS5's colour profile to none in
**Settings → Color** made no difference.

### EDID colour data

The synthetic EDID's colour data (bytes `0x19`–`0x22`) is all zeros. This
did **not** cause Fault 2 and the display works with it. A copy with standard
sRGB colour data (`ee 91 a3 54 4c 99 26 0f 50 54`, sRGB flag set in byte
`0x18`, checksum fixed) was prepared but not installed. If GNOME colour
management ever misbehaves on the BS5, installing such a copy is a reasonable
cleanup.

## Earlier attempts (all on the wrong connector)

All of these forced `DP-1` and left the BS5 black, for the reason in
[Fault 1](#fault-1-black-screen-wrong-connector-forced):

```text
video=DP-1:1024x768@60e
video=DP-1:1024x768@60e drm.edid_firmware=DP-1:edid/beosound5.bin
video=DP-1:e drm.edid_firmware=DP-1:edid/beosound5.bin
video=DP-1:D drm.edid_firmware=DP-1:edid/beosound5.bin
```

Also tried:

- `xrandr --newmode` to replace the 63.5 MHz timing. This doesn't work on a
  Wayland session.
- A second DP-to-DVI adapter. It also gave no picture, probably for the same
  reason.
- An `initramfs-tools` hook for the EDID. It had no effect because this
  machine uses dracut, and it has been removed.

## Machine and project checks

- OS: Ubuntu 26.04.
- PC: HP ProDesk 400 G2.5 SFF. It has DisplayPort and VGA outputs and no HDMI.
- Graphics: Intel Xeon E3-1200 v3 / 4th Gen Core integrated graphics
  (`8086:0412`), using `i915`; graphical session is Wayland.
- Original BS5 controls detected as USB `0cd4:1112`.
- The PC2 / MasterLink USB interface was not connected during these checks.
- Python test dependencies were installed into the repository's ignored
  `.venv`.
- Python unit tests: **942 passed, 12 skipped, 4 warnings**.
- Static web UI smoke test returned HTTP 200. The project has no conventional
  compile step. JavaScript tests were not run because Node.js was unavailable.
- The Raspberry Pi installer was not run on Ubuntu. It configures Pi-specific
  boot, display, and audio settings and is not an Ubuntu PC installer.

## Removing the PC display setup

1. Restore `GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"` in `/etc/default/grub`.
   A backup from before the `HDMI-A-1` change is at
   `/etc/default/grub.bak-<timestamp>`; it contains the old `DP-1` options,
   so don't restore it as-is.
2. Delete `/etc/dracut.conf.d/beosound5c-edid.conf` and
   `/lib/firmware/edid/beosound5.bin`.
3. Run `sudo update-grub` and `sudo dracut --force`.
