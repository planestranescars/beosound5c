# Running BeoSound 5c on an Ubuntu PC

BeoSound 5c is built for a Raspberry Pi. This guide runs it on an ordinary PC
with Ubuntu instead, in place of the BeoMaster 5. The BS5 screen is a second
monitor, and the music plays through the PC. This is the single reference for
it: setup, daily use, how it works, and what goes wrong.

It has run on one machine:

| | |
|---|---|
| PC | HP ProDesk 400 G2.5 SFF, Intel 4th-gen (Haswell) graphics, 8 GB RAM, DisplayPort and VGA, no HDMI |
| OS | Ubuntu 26.04 LTS, GNOME Shell 50 on Wayland, the snap Firefox |
| Speakers | BeoLab 5, S/PDIF and PowerLink through the BeoMaster 5's own PC2 board |
| Music | Spotify (desktop app), YouTube (VacuumTube), a record player (USB sound card) |

Other PCs, other desktops and X11 are untested.

**Contents:** [What runs](#what-runs) · [Setup](#setup) · [Daily use](#daily-use) ·
[How it works](#how-it-works) · [Troubleshooting](#troubleshooting) ·
[Differences from a Pi](#differences-from-a-pi) · [Removing it](#removing-it)

## What runs

The Pi installer (`install/install.sh`) is **not** used. Two scripts replace
it, and nothing is installed as a systemd service:

- `tools/pc/setup-ubuntu-pc.sh`: once, with sudo.
- `tools/pc/run-on-pc.sh`: starts everything, no sudo. Ctrl+C stops it.

| Piece | Port | What it is |
|---|---|---|
| beo-http | 80 | The web UI and the `/config` setup page |
| beo-router | 8770 | Menu, events, volume, music video lookup |
| beo-input | 8765, 8767 | BS5 controls (USB `0cd4:1112`) |
| player-local | 8766 | Plays through PipeWire (mpv) |
| spotify source | 8771, 8772 (HTTPS) | Playlists, Web API; 8772 is the login callback |
| masterlink | 8768 | PC2 board (USB `0cd4:0101`): PowerLink volume, power, Beo4 IR. Only if plugged in |
| audio inputs | | Record player, line-in. Only if `audio_inputs` is configured ([audio-inputs.md](audio-inputs.md)) |
| youtube source | 8784 | Only if YOUTUBE is in the menu |
| Spotify app | | Flatpak `com.spotify.Client`, plays Spotify. Left running on exit |
| VacuumTube | | Flatpak `rocks.shy.VacuumTube`, YouTube's TV app. Left running on exit |
| spotify-overlay | | Shows Spotify's own music videos. Only with `spotify.video_overlay` |
| Firefox | | The kiosk, fullscreen on the BS5 |

## Setup

### 1. Packages and the repository

```text
sudo apt install git python3-venv python3-gi gir1.2-atspi-2.0 gir1.2-gdkpixbuf-2.0 \
                 flatpak mpv yt-dlp openssl
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
git clone https://github.com/mkirsten/beosound5c.git ~/beosound5c
cd ~/beosound5c
python3 -m venv .venv && .venv/bin/pip install -r install/requirements.txt hidapi
```

- `python3-gi` and the two `gir1.2` packages are for the video helper, which
  runs on the system Python.
- `hidapi` is for the BS5 controls (`input.py`). It isn't in `requirements.txt`
  because the Pi gets it from apt (`python3-hidapi`). Without it the input
  service stops at once with `No module named 'hid'`.
- `mpv` plays radio, USB and CD; Spotify doesn't need it.
- Ubuntu's `yt-dlp` lags behind YouTube's changes (the Pi installer uses pip's
  latest). If music videos stop being found, update it.

### 2. The BS5 screen

The BS5 doesn't report itself to the PC (no hot-plug signal, no EDID), so
the PC has to be told it's there and what it can show: 1024 × 768 at 60 Hz.

`sudo tools/pc/setup-bs5-display.sh` does the EDID file, boot option and
initramfs steps below in one go (Intel graphics, `HDMI-A-1`); then reboot.
The wiring is still up to you.

**Wiring.** On a PC without HDMI: DisplayPort socket → **passive** DP++ to
HDMI adapter (no power lead) → HDMI to mini-HDMI cable → BS5. Push the
mini-HDMI plug fully home (see [Wrong colours](#wrong-colours)).

**The connector's name.** Through a passive adapter the port is driven as
HDMI. On Intel graphics one DisplayPort socket appears as two connectors,
`DP-1` and `HDMI-A-1`; the BS5 needs **`HDMI-A-1`**. List them with
`ls /sys/class/drm/`.

**An EDID file.** Make `/lib/firmware/edid/beosound5.bin` (128 bytes,
1024 × 768 at 60 Hz, VESA timing, as the Pi uses):

```text
sudo mkdir -p /lib/firmware/edid
echo '00ffffffffffff0009f301050100000001240104801e1778020000000000
000000000000080001010101010101010101010101010101641900404100
263018883600000000000018000000fc0042656f536f756e6420350a2020
000000fd00324b1e3c110000000000000000000000ff00425335432d3030
30310a202020004d' | xxd -r -p | sudo tee /lib/firmware/edid/beosound5.bin >/dev/null
```

**The boot option.** In `/etc/default/grub`:

```text
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash video=HDMI-A-1:D drm.edid_firmware=HDMI-A-1:edid/beosound5.bin"
```

`video=HDMI-A-1:D` forces the connector on. Don't add a resolution to it:
that makes the kernel use a slightly different timing (63.5 instead of
65 MHz) instead of the EDID's.

**The EDID at boot.** It has to be in the initramfs. Ubuntu 26.04 builds it
with **dracut**: create `/etc/dracut.conf.d/beosound5c-edid.conf` with

```text
install_items+=" /lib/firmware/edid/beosound5.bin "
force_drivers+=" i915 "
```

(`i915` is Intel graphics.) Then `sudo update-grub && sudo dracut --force`,
and reboot. Releases that use `initramfs-tools` need a hook instead.

**Check:** `cat /sys/class/drm/card*-HDMI-A-1/status` says `connected`. If
GNOME starts with the BS5 switched off, switch it on in **Settings → Displays**.
GNOME calls it `HDMI-1`.

**If the PC no longer boots properly:** hold Esc at power-on for the GRUB menu,
press **e**, delete the `video=` and `drm.edid_firmware=` options, Ctrl+X.

**The boot splash (optional).** `sudo tools/pc/setup-boot-splash.sh` replaces
Ubuntu's with the one in `plymouth/`; `--undo` puts Ubuntu's back. The PC maker's
logo before it comes from the BIOS.

### 3. The setup script

```text
sudo ~/beosound5c/tools/pc/setup-ubuntu-pc.sh
```

Running it again is safe. It:

1. Lets your user open the BS5 controls and the PC2 board (a udev rule). Unlike
   the Pi installer's, it doesn't make every `/dev/tty*` writable by everyone.
2. Lets the web server use port 80 without root
   (`net.ipv4.ip_unprivileged_port_start=80`). See [Port 80](#port-80).
3. Creates `/etc/beosound5c/`, owned by you, from `config/default.json`, with
   an empty `secrets.env`.
4. If ufw is on, opens ports 80, 8772, 37373 (TCP) and 5353 (UDP) to the LAN
   only.
5. Makes a self-signed certificate for the Spotify login
   (`/etc/beosound5c/ssl/`), for the PC's IP and `<hostname>.local`.
   `PC_IP=…` overrides the address.
6. Sets up zram (see [Memory](#memory-zram)). `ZRAM=0` skips it.

Unplug and replug the BS5's USB lead if the controls aren't found afterwards.

### 4. The GNOME extension

```text
~/beosound5c/tools/pc/install-gnome-extension.sh
```

Then log out and in: GNOME on Wayland loads new and changed extensions only at
login. It keeps the kiosk on the BS5 and shows the music videos (see
[The GNOME extension](#the-gnome-extension)). Without it the kiosk opens on
whichever monitor GNOME likes; **Super+Shift+← / →** moves it.

### 5. Spotify

Spotify no longer lets most accounts play through unofficial receivers
([below](#go-librespot-fails-with-aes-key-code-1)), so the **official desktop
app** plays the music, and BeoSound 5c controls it through Spotify's Web API
(Spotify Connect mode, Premium needed).

1. `flatpak install flathub com.spotify.Client`, start it once, log in.
   Note its device name in the app's device list (usually the PC's hostname).
2. Create a Spotify developer app at
   [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard):
   tick **Web API**, set the Redirect URI to exactly
   `https://<PC IP>:8772/callback`, add your Spotify account's email under
   **User Management**, and copy the Client ID.
3. In `/etc/beosound5c/config.json`:

   ```json
   "player": { "type": "local", "ip": "" },
   "spotify": { "connect_device": "<the app's device name>" }
   ```

4. Start `run-on-pc.sh`, turn to **SPOTIFY** on the BS5 and scan the QR code
   with your phone (or open `https://<PC IP>:8772/setup`). Accept the
   certificate warning, paste the Client ID, tap Connect.

**Reserve the PC's IP in your router.** The redirect address contains it; if it
changes, login breaks and the certificate no longer matches (delete
`/etc/beosound5c/ssl/` and re-run the setup script, then update the Redirect
URI). Spotify ends logins after 6 months; logging in again takes seconds.

### 6. Speakers

Everything plays to **PipeWire's default output**: the Spotify app, and mpv
for the other sources. The volume wheel is separate: it goes to the router's
volume adapter (`volume.type`).

**BeoLab 5 through the BeoMaster 5's PC2 board** (the setup this was built on):

- A USB S/PDIF adapter carries the sound. Set it as the default output, with
  its **Digital Stereo (IEC958)** profile, at 100%:
  `wpctl status`, then `wpctl set-default <id>` and `wpctl set-volume <id> 1.0`.
  Keep the Spotify app's own volume at 100% too. The speakers stayed silent
  once on the analog profile.
- The S/PDIF goes to the speakers' S/PDIF input (or to the PC2 board's S/PDIF
  input, which puts it on PowerLink). PowerLink stays connected: it carries
  power, volume and the data messages BeoLab 5 needs.
- In `config.json`:

  ```json
  "volume": { "type": "powerlink", "speaker_type": "beolab5", "max": 70, "step": 3, "output_name": "BeoLab 5" }
  ```

  See [audio-setup.md](audio-setup.md) and [powerlink-data.md](powerlink-data.md).
- When `run-on-pc.sh` stops, it puts the speakers in standby first.

**PC speakers instead:** `"volume": { "type": "rca", ... }`. The launcher
points the `rca` adapter at the PC's own sound card (`ALSA_CARD=PCH`,
`ALSA_CONTROL=Master`) instead of the Pi's DAC HAT.

### 7. Optional extras

- **Record player, line-in:** a USB sound card as a source.
  See [audio-inputs.md](audio-inputs.md).
- **YouTube:** add YOUTUBE to the menu and
  `flatpak install flathub rocks.shy.VacuumTube`. Cast to it from the YouTube
  app on a phone. Its picture shows in the PLAYING view's Cinema layout.
  It can also go to a TV: see [YouTube on a TV](#youtube-on-a-tv).
- **Spotify's own music videos:** `"spotify": { "video_overlay": true }`, then
  restart the launcher. See [Music videos](#music-videos).

## Daily use

```text
~/beosound5c/tools/pc/run-on-pc.sh
```

- Logs: `~/.cache/beosound5c/logs/` (`router`, `input`, `spotify`,
  `spotify-overlay`, `firefox`, …).
- Settings: `http://localhost/config`. Saving there tries to restart Pi
  services; restart the launcher instead.
- More services: `EXTRA="sources/radio.py" tools/pc/run-on-pc.sh`.
- Only one copy runs at a time: starting it again stops the one that is running
  and takes over. Leftovers from a crashed run are cleared at start.
- If it starts at login as a user service, stop or restart that copy with
  `systemctl --user stop beosound5c` or `restart`.

### Standby

The power button on the BS5 pauses the music and turns the speakers and the
BS5's backlight off. The PC keeps running. Any control on the BS5 wakes the
screen; the speakers come back when music starts, also from the Spotify app.

To suspend the PC as well, five seconds after the button:

```text
tools/pc/setup-standby-suspend.sh           # --undo turns it off
```

Then restart the launcher. The BS5 wakes the PC over USB; the PC's own power
button and keyboard do too. While suspended the PC can't be reached by Spotify
Connect, Home Assistant or MasterLink. Auto-standby doesn't suspend it.

With a GT 710, see also [The PC hangs on suspend](#the-pc-hangs-on-suspend-gt-710).

A Beo4's standby key suspends the PC the same way, but the Beo4 can't wake it: the PC2
board's USB wake signal doesn't get through from sleep on this PC. See
[remotes.md](remotes.md) and [pc2-firmware.md](pc2-firmware.md).

**After a change:**

| Changed | Do |
|---|---|
| Web UI (`web/`) | Reload the kiosk |
| Python services, `config.json`, the launcher | Restart `run-on-pc.sh` (it puts the speakers in standby and restarts the Spotify app) |
| GNOME extension | Re-run `install-gnome-extension.sh`, log out and in |
| Video helper only | Kill it, then `setsid nohup /usr/bin/python3 tools/pc/spotify-overlay.py >>~/.cache/beosound5c/logs/spotify-overlay.log 2>&1 </dev/null & disown` |

## How it works

### Port 80

The UI treats itself as a real device only when served over plain HTTP on
port 80. On another port it shows demo data, and `?demo=false` doesn't reach
the pages it loads in frames. Hence the setup script's port-80 setting.

The launcher also links `web/json/config.json` to
`/etc/beosound5c/config.json`, as `install.sh` does on a Pi. Without it the UI
quietly loads the demo config (its device name, menu and scenes) while the
services use the real one.

### The kiosk

Firefox runs with its own profile in `~/snap/firefox/common/bs5-kiosk` (the
snap can only reach folders like that), so everyday browsing is unaffected. It
is started with `--name bs5kiosk`, which gives the window its own app id. The
snap Firefox refuses to be killed, so the launcher stops it through its
systemd scope; otherwise a restart would keep the old page.

### The GNOME extension

GNOME on Wayland doesn't let an app choose its monitor, and the snap Firefox
fails under X11 ("cannot open display"). The extension
`tools/pc/gnome-extension/bs5-kiosk@beosound5c` does three jobs:

1. **Keeps the kiosk on the BS5, fullscreen.** It watches the `bs5kiosk`
   window for its whole life, and puts it back 250 ms after it moves or leaves
   fullscreen: Firefox's own fullscreen request can land after a one-off move.
   Other Firefox windows are left alone.
2. **Spotify's music videos.** At the video helper's request (D-Bus
   `org.beosound5c.Kiosk`: `ShowPart`, `Hide`, `Snapshot`) it shows Spotify's
   window over the kiosk, drawing only the video picture, moved into the
   PLAYING view's 1024 × 576 frame and centred in it.
3. **VacuumTube's picture** in the same frame, at the YouTube source's request,
   with the wheel's circle cut out so its arcs stay visible. A window moved off
   the BS5, by hand or with SHOW ON TV, stays where it was put, and is full
   screen again there if it was before.

Logs: `journalctl -b | grep bs5-kiosk`.

### YouTube on a TV

The picture goes to a TV connected to the PC; the sound stays on the BS5's
speakers. In `config.json`:

```json
"youtube": {
  "tv": "BeoVision", "tv_sound_delay_ms": 100,
  "tv_host": "192.168.1.50", "tv_input": "hdmi_6"
}
```

- `tv` is part of what the TV calls itself: its maker, model or connector.
- While a video plays, move the laser past the top of PLAYING: **SHOW ON TV**,
  then GO. **BRING BACK** is in the same place.
- A TV shows the picture a little late, so the sound is held back by
  `tv_sound_delay_ms` while the picture is there, also when the window was
  moved by hand. `tools/pc/tv-sound-delay.sh <ms>` tries another figure on the
  video that's playing.
- `tv_host` and `tv_input` are for a B&O TV with the BeoZone API (tried on a
  BeoVision Avant): SHOW ON TV switches it on and to that input. Waking, the
  TV's screen leaves the PC for a moment, so the picture goes there once the
  screen has been back for four seconds. Give the TV a fixed address in the
  router. Without the two settings, or if the TV doesn't answer, switch it on
  by hand. BRING BACK leaves the TV on.
- If the TV disappears, the picture comes back to the BS5.

### Music videos

**Spotify's own** (`spotify.video_overlay`). Some songs come with a video in
the Spotify app. `tools/pc/spotify-overlay.py` watches the app through the
accessibility tools: a "Switch to audio" button means a video is playing. It
then presses full screen, measures where the picture is, and asks the
extension to frame it. Film-shaped videos have black bars inside Spotify's
picture, so it measures their real shape from two snapshots and frames them
without the bars. Songs seen with a video are remembered in
`web/json/spotify_videos.json` (not in git) and marked in the Spotify list.

Accessibility must be on **before** the Spotify app starts, and it's off after
logging in. The launcher switches it on and starts the app with
`--force-renderer-accessibility`, closing any copy that was already open.

**YouTube matches** for other songs: the router looks the song up on YouTube
(`services/lib/music_video.py`, with yt-dlp) and the kiosk plays it muted, in
step with the music. These are **360p**. YouTube's sharper picture-only
streams stop after about a minute without a "PO token", which needs a yt-dlp
plugin (bgutil) and a JavaScript runtime.

### Memory: zram

8 GB is tight for Firefox, the Spotify app, VacuumTube and the services. On
the test PC the whole machine became sluggish, and `systemd-oomd` once killed
the Spotify app, while the only swap was a file on disk. zram fixes it:
compressed swap in RAM, used before the disk.

The setup script installs `systemd-zram-generator` with
`/etc/systemd/zram-generator.conf`:

```ini
[zram0]
zram-size = ram / 2
compression-algorithm = zstd
swap-priority = 100
```

Measured a day later: no memory pressure, no processes killed, 3.3 GB
available, 1.4 GB of idle memory held in 0.5 GB of RAM, the disk swap almost
untouched. If zram was already running before the config was written, the
settings apply after a reboot; `cat /sys/block/zram0/comp_algorithm` shows the
one in use in brackets.

Check with `zramctl`, `swapon --show`, `free -h` and
`cat /proc/pressure/memory` (all zeros is good).

## Troubleshooting

### BS5 screen stays black

Almost certainly the wrong connector is forced. Through a passive adapter it
must be `HDMI-A-1`. Forcing `DP-1` makes the driver attempt DisplayPort link
training into an adapter that only passes HDMI signals; the kernel log shows
`[DPRX] Failed to enable link training`, and no resolution or EDID change can
help. A normal monitor on the same adapter shows which connector it uses.

### Wrong colours

On the test PC, black showed as orange and red as black, while blue and green
were right. One colour channel garbled and the others intact points at one
bad wire pair, not at a colour setting (those shift every colour). It was the
HDMI to mini-HDMI cable. Colour profiles made no difference.

### Kiosk on the wrong monitor

The extension isn't active: the launcher says so. Install it and log out and
in. Meanwhile **Super+Shift+← / →**.

### BeoLab 5 on, volume works, but silent

- The S/PDIF isn't reaching the speakers or the PC2 board's S/PDIF input.
- The adapter is on its analog profile: choose Digital Stereo (IEC958).
- `volume.speaker_type` isn't `beolab5`: BeoLab 5 needs PowerLink data
  messages to play.

### Spotify plays nothing

- **The app isn't running, or `connect_device` doesn't match its name.**
- **A startup race (handled):** the Spotify source asks the player what it can
  do once, at start. If the player isn't listening yet, it never enters Connect
  mode. The launcher waits for port 8766 first.
- **Only Liked Songs appear:** revoke the app at
  [spotify.com/account/apps](https://www.spotify.com/account/apps) and log in
  again.

### go-librespot fails with "aes key … code 1"

Pairing works, then every track fails with
`failed retrieving audio key: failed retrieving aes key with code 1`. Spotify
is phasing out unofficial Connect receivers: only accounts that used one in the
past year still can ([go-librespot#279](https://github.com/devgianlu/go-librespot/issues/279)).
That's why the desktop app plays instead. `USE_LIBRESPOT=1` makes the launcher
start go-librespot (`~/.local/bin/go-librespot`) if you want to try. On x86
the Pi installer's download fails: it asks for `amd64`, but the release file
is named `x86_64`.

### No Spotify music video

`spotify-overlay.log` shows nothing while a video plays: the app was started
before accessibility was on. Restart it through the launcher.

### The machine is sluggish

`cat /proc/pressure/memory`: anything well above zero is memory pressure.
See [Memory: zram](#memory-zram).

### Disk errors after turning on virtualization

On this PC (HP ProDesk 400 G2.5, Haswell i5-4590S, Intel graphics as the main
GPU), turning on virtualization in the BIOS once caused disk errors. The likely
cause is a kernel bug in **VT-d** (the IOMMU), not VT-x. On Haswell with the
integrated graphics in use, the Intel IOMMU driver uses superpages that one of its
DMA remapping units can't handle, which causes DMAR faults and data corruption.
It has been there since kernel 6.13. The fix, "iommu/vt-d: Disable superpages on
Haswell when integrated graphics is enabled", was posted in December 2026 and
was not in a released kernel on 26 Dec 2026 (this PC ran 7.0.0-56).

- **Keep VT-d off** in the BIOS (F10 → Security → System Security).
- **VT-x alone is safe.** Virtual machines need only VT-x. If you turn it on, also add
  `intel_iommu=off` to `GRUB_CMDLINE_LINUX_DEFAULT` and run `sudo update-grub`, in
  case VT-d is ever switched on by mistake. `intel_iommu=sp_off` is the narrower
  workaround.
- **Check:** `ls /sys/class/iommu` should be empty, and `grep -c vmx /proc/cpuinfo`
  above zero only if you meant VT-x to be on.
- A spare Home Assistant VM for this PC, with scripts that check all this, is kept
  outside this repository, in `~/home-assistant/spare-vm/` (README.md there).

### The PC hangs on suspend (GT 710)

On suspend the nouveau driver copies the card's memory into RAM. With too little
RAM free that fails ("page allocation failure" and "failed to suspend async: error
-12" in the kernel log), and the PC can hang. To prevent it:

```text
tools/pc/setup-suspend-memory.sh            # --undo turns it off
```

Before every suspend, however it is started, this pauses VacuumTube and frees
memory. VacuumTube stays open, and is closed only if memory is still short (restart
the launcher to get it back). If even that isn't enough the suspend is cancelled. A
message on the desktop says so in both cases. `journalctl -u bs5-suspend-prepare`
shows what it did. Run the script again after changing `suspend-prepare.py`: the
system uses its own copy.

## Differences from a Pi

- **Screen off** uses `xrandr`, which does nothing on GNOME Wayland (only a
  warning in the log).
- **Update and restart buttons** call `systemctl` on `beo-*` services, which
  don't exist here.
- **Saving settings** in `/config` can't restart services: restart the
  launcher.
- **Tone controls** do nothing: the Pi's PipeWire filter (`beo_tone_sink`)
  isn't installed.
- **The Pi runs Chromium**, the PC Firefox. Small layout differences are
  possible.

## Removing it

1. Run the undo commands the setup script prints at the end (udev rule,
   port 80, `/etc/beosound5c`, ufw rules, zram).
2. Remove the extension:
   `rm -r ~/.local/share/gnome-shell/extensions/bs5-kiosk@beosound5c`.
3. Delete `~/.cache/beosound5c` and `~/snap/firefox/common/bs5-kiosk`.
4. Display: restore `GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"`, delete
   `/etc/dracut.conf.d/beosound5c-edid.conf` and
   `/lib/firmware/edid/beosound5.bin`, then `sudo update-grub` and
   `sudo dracut --force`.
5. Optionally the Flatpaks (`com.spotify.Client`, `rocks.shy.VacuumTube`).

## Further reading

- [audio-setup.md](audio-setup.md): players, volume adapters, `speaker_type`.
- [audio-inputs.md](audio-inputs.md): record player and line-in.
- [powerlink-data.md](powerlink-data.md): the PowerLink data BeoLab 5 needs.
- [bm5-powerlink-reverse-engineering.md](bm5-powerlink-reverse-engineering.md): how that data was found, from the BeoMaster 5's own software.
