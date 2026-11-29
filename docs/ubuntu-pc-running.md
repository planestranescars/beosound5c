# Running BeoSound 5c on an Ubuntu PC (with Spotify)

Notes on running the BeoSound 5c software on the Ubuntu PC that replaces the
BeoMaster, with Spotify playing through the PC's own speakers. The BS5 display
setup is covered separately in
[ubuntu-bs5-display-troubleshooting.md](ubuntu-bs5-display-troubleshooting.md).

## Summary

- **Status (2026-11-28):** everything starts cleanly. Spotify login works:
  all scopes were granted and 9 playlists were fetched. Spotify Connect
  pairing (go-librespot) and playback are not yet tested.
- The Pi installer (`install/install.sh`) is **not** used here. Two scripts in
  `tools/pc/` replace it:
  - `setup-ubuntu-pc.sh`: run once with sudo.
  - `run-on-pc.sh`: starts everything; no sudo.
- Nothing runs as a systemd service. Ctrl+C in the launcher stops everything.
- Audio plays on the PC: player type `local` (go-librespot for Spotify, mpv
  for other sources).

## Day-to-day use

```text
~/beosound5c/tools/pc/run-on-pc.sh
```

- Firefox opens fullscreen on the BS5. See
  [Placing the kiosk on the BS5](#placing-the-kiosk-on-the-bs5). If it still
  lands on the Acer, move it with **Super+Shift+← / →**.
- Logs: `~/.cache/beosound5c/logs/` (`http`, `router`, `input`,
  `player-local`, `spotify`, `librespot`, `firefox`).
- Settings page: `http://localhost/config`.
- To start more services, use `EXTRA`, for example:
  `EXTRA="sources/radio.py" tools/pc/run-on-pc.sh`.

## What the launcher starts

| Piece          | Port(s)            | Notes                                        |
|----------------|--------------------|----------------------------------------------|
| go-librespot   | 3678 (local), 37373 | Spotify Connect receiver "BeoSound 5c"      |
| beo-http       | 80                 | Web UI and setup page                        |
| beo-router     | 8770               | Menu and event routing                       |
| beo-input      | 8765, 8767         | BS5 controls (USB `0cd4:1112`)               |
| player-local   | 8766               | Plays via go-librespot or mpv                |
| spotify source | 8771, 8772 (HTTPS) | Playlists, Web API; 8772 is the OAuth callback |

All Python runs from the repository's `.venv`.

The launcher links `web/json/config.json` to `/etc/beosound5c/config.json`,
as `install.sh` does on a Pi. Without the link, the UI quietly loads
`web/json/demo/config.json` instead: the demo's device name, menu and scenes.
The services still use the real config.

The launcher also sets `ALSA_CARD=PCH` and `ALSA_CONTROL=Master`. The `rca`
volume adapter otherwise targets the Pi DAC HAT (`sndrpihifiberry`).

Firefox uses its own profile at `~/snap/firefox/common/bs5-kiosk`, so normal
browsing is not affected. The snap Firefox can only use profile folders it is
allowed to reach, which is why the profile sits there.

## Placing the kiosk on the BS5

GNOME on Wayland doesn't let an app choose its monitor, and Firefox has no
command-line option for window position. The fix is a small GNOME Shell
extension in this repository, `tools/pc/gnome-extension/bs5-kiosk@beosound5c`:

- The launcher starts Firefox with `--name bs5kiosk`, which labels the
  kiosk window with its own app id.
- The extension waits for a window with that app id, moves it to the BS5
  and makes it fullscreen. GNOME calls the BS5 **`HDMI-1`**; the kernel
  calls the same port `HDMI-A-1`. Normal Firefox windows are left alone.
- Install it once with `tools/pc/install-gnome-extension.sh` (no sudo),
  then log out and back in. GNOME on Wayland only loads new extensions
  at login.
- If the extension isn't active, the launcher says so, and the window can
  be moved by hand with **Super+Shift+← / →**.
- To remove it: `rm -r ~/.local/share/gnome-shell/extensions/bs5-kiosk@beosound5c`.

What didn't work: running Firefox under XWayland so it would restore a saved
window position. The snap Firefox fails with `Error: cannot open display: :0`
whenever `MOZ_ENABLE_WAYLAND=0` forces X11 mode. With only `GDK_BACKEND=x11`
it quietly runs on Wayland anyway. Other X11 programs, and the snap's own
GTK library, connect to `:0` fine, so the fault is in Firefox's X11 startup.

Status (2026-11-28): version 1 moved the window once. That worked at 12:05.
At 12:10 it logged the move, but Firefox's own fullscreen request landed
afterwards and sent the window back to the main monitor. Version 2 watches the
kiosk window for its whole life: whenever it moves or leaves fullscreen, the
extension waits 250 ms and puts it back on the BS5, fullscreen. Logs:
`journalctl -b | grep bs5-kiosk`. After changing `extension.js`, re-run the
installer and log out and in; GNOME doesn't reload a changed extension in a
running session.

## One-time setup (`setup-ubuntu-pc.sh`)

Run with `sudo ~/beosound5c/tools/pc/setup-ubuntu-pc.sh`. Running it again
is safe. It:

1. Writes `/etc/udev/rules.d/99-bs5.rules` so the user can open the BS5
   controls (`0cd4:1112`) and the PC2/MasterLink box (`0cd4:0101`). Unlike the
   Pi installer's rule, it does not make every `/dev/tty*` writable by
   everyone.
2. Writes `/etc/sysctl.d/60-beosound5c-port80.conf`
   (`net.ipv4.ip_unprivileged_port_start=80`), so the HTTP server can use
   port 80 without root.
3. Creates `/etc/beosound5c/`, owned by your user, starting from
   `config/default.json`, plus an empty `secrets.env` (mode 0600).
4. If ufw is active, opens ports 80, 8772 and 37373 (TCP) and 5353 (UDP) to
   the LAN (`<LAN-range>`) only.

### Why port 80 matters

The UI decides it is running on a real device only when it is served over
plain HTTP on port 80. On any other port it switches to demo data.
`?demo=false` overrides that on the main page, but the pages it loads in
frames (`softarc`) don't carry the flag and still fall back to demo data.

## Spotify setup

### Done

- **go-librespot 0.7.1** is in `~/.local/bin/go-librespot`. All its shared
  libraries are present. Config is in `/etc/beosound5c/librespot/config.yml`:
  - the same as the Pi installer writes (`pulseaudio` backend, which goes
    through PipeWire on Ubuntu),
  - plus `zeroconf_port: 37373`, so the firewall can allow pairing.
    Otherwise the port is random. Don't use 5355: systemd-resolved
    already listens there.
- **Self-signed certificate** for `<PC-IP>` / `<hostname>.local` in
  `/etc/beosound5c/ssl/` (`cert.pem`, `key.pem` mode 0600). Spotify only
  accepts HTTPS redirect addresses on a LAN IP. Without the certificate, the
  service falls back to plain HTTP and login fails.
- **Config changes** in `/etc/beosound5c/config.json` (the earlier version is
  saved as `config.json.bak-pre-spotify`):

  ```json
  "player": { "type": "local", "ip": "" },
  "volume": { "type": "rca", "max": 70, "step": 3, "output_name": "PC speakers" }
  ```

### Still to do

1. **Create a Spotify developer app** at
   [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard):
   - Tick **Web API**.
   - Set the Redirect URI to exactly `https://<PC-IP>:8772/callback`.
   - Under **User Management**, add the email address of your Spotify
     account.
   - Copy the Client ID.
2. **Re-run** `sudo tools/pc/setup-ubuntu-pc.sh` to open the firewall ports.
3. **Restart the launcher** to pick up the new services and config.
4. **Log in:**
   - On the BS5, turn to **SPOTIFY** and scan the QR code with your phone, or
     open `https://<PC-IP>:8772/setup` on the phone.
   - Accept the certificate warning, paste the Client ID and tap Connect.
5. **Pair the receiver once:** in the Spotify app, on the same Wi-Fi, pick
   **BeoSound 5c** from the device list. go-librespot keeps the login.

### go-librespot can't play on this account

Pairing worked (11:00, "accepted zeroconf from <phone>"), but every
track failed:

```text
failed creating stream for spotify:track:…: failed retrieving audio key:
failed retrieving aes key with code 1
```

This happens on Spotify's side and won't be fixed by changing settings or
upgrading. Spotify is phasing out unofficial Connect receivers: only accounts
that played on such a device in the last year can still use one. The
go-librespot developer quoted Spotify on this on 2026-11-19 in
[go-librespot#279](https://github.com/devgianlu/go-librespot/issues/279)
(see also #317). Newer go-librespot releases (0.10.x) don't change this.

**New plan: the official Spotify desktop app as the Connect target.**
- `run-on-pc.sh` no longer starts go-librespot (`USE_LIBRESPOT=1` turns it
  back on).
- Without go-librespot, the local player doesn't claim Spotify support, so
  the Spotify source switches to Connect mode
  (`services/sources/spotify/spotify_connect.py`, marked experimental). It
  uses the Web API to start playback on the device named in
  `spotify.connect_device`.
- Steps:
  1. `sudo snap install spotify`, then log in and leave the app running.
  2. Find the app's Connect device name.
  3. Set `spotify.connect_device` to that name.
  4. Restart the launcher.
- Status (2026-11-28): the Spotify app is installed and shows up as
  **`<hostname>`** (type Computer), and `connect_device` is set to it.
  Playback through it is not yet tested.
- **Startup race (fixed in the launcher):** the Spotify source asks the
  player for its capabilities once, at startup.
  - If the player isn't listening yet, it logs "Player service does not
    support Spotify playback", never enters Connect mode, and sends every
    play to the local player, which fails.
  - `run-on-pc.sh` now waits for port 8766 before starting the Spotify
    source.
  - On a Pi, `beo-source-spotify.service` doesn't order itself after the
    player unit either, so the same race could happen there.

### Things to know

- **The redirect address contains the PC's IP.** If `<PC-IP>` changes,
  login breaks and the certificate no longer matches. Reserve the address for
  the PC in the router. If it does change, regenerate the certificate and
  update the Redirect URI.
- **Login expires.** Spotify ends logins 6 months after you first log in.
  Logging in again via `/setup` takes seconds.
- **Missing playlists.** If only Liked Songs appears, revoke the app at
  [spotify.com/account/apps](https://www.spotify.com/account/apps) and log in
  again. See [audio-setup.md](audio-setup.md#spotify-setup).
- **mpv is not installed.** Spotify doesn't need it; radio, USB and CD do
  (`sudo apt install mpv`).

## BeoLab 5 output (S/PDIF audio + PowerLink volume)

The previous setup is rebuilt: sound reaches the BeoLab 5s over S/PDIF, and
volume and power go over PowerLink.

**How output is decided.** The BS5c doesn't choose an audio device:
- Spotify plays in the Spotify desktop app.
- Other sources play through mpv in the local player (`--ao=pulse`).
- Both send sound to **PipeWire's default output**.

Volume is separate. The wheel goes to the router's volume adapter
(`volume.type`), which here commands the speakers over PowerLink.

**Hardware:**
- USB S/PDIF adapter `0bda:4e27` (Realtek), ALSA card `Adapter`. PipeWire
  calls it "USB SPDIF Adapter Analog Stereo". The "analog" label is just
  the generic profile name; the output really is S/PDIF. Its only ALSA
  control is an on/off switch, so PipeWire's volume is the only thing that
  could turn the signal down.
- B&O PC2 `0cd4:0101`, with PowerLink to the speakers. The udev rule
  already covers it.

**Settings (2026-11-28):**
- Default output: S/PDIF adapter, PipeWire volume **100%** (was 40%), set
  with `wpctl set-default` / `wpctl set-volume … 1.0`. Keep it at 100%, and
  keep the Spotify app's own volume at 100%, so the speakers get full level.
- `config.json` volume: `{"type": "powerlink", "max": 70, "step": 3,
  "output_name": "BeoLab 5"}`. The earlier version is saved as
  `config.json.bak-pre-beolab5`.
- `run-on-pc.sh` starts `masterlink.py` when the PC2 is plugged in, and
  waits for its mixer interface (port 8768) before starting the router.

**Test result:** `masterlink.py` opened the PC2, took the MasterLink `master`
role, and served `/mixer/status` with `"connected": true`. It warns that
the PipeWire filter-chain `beo_tone_sink` is missing. That filter is the Pi's
bass/treble filter (`install/configs/53-beosound5c-tone.conf`). It's not
installed here, so tone controls do nothing; it would alter the digital
signal anyway.

**Audio path: S/PDIF goes into the PC2 board, not the speakers.** The "PC2"
(`0cd4:0101`, "BeolinkPC2") is the BeoMaster 5's own daughterboard, a modified
PC2 with a S/PDIF input. That input used to be fed from the BeoMaster 5
motherboard, which has died. The board puts that audio onto PowerLink along
with power and volume. So the USB S/PDIF adapter has to feed the board's
S/PDIF input; the project's site suggests putting an RCA plug on the old
motherboard-to-daughterboard cable.

At power-on, `masterlink.py` routes the board's local input onto PowerLink
(`Routing: local=True`). That is what carries the S/PDIF to the speakers, so
it must stay on.

What went wrong first (2026-11-28): with the S/PDIF not reaching the board's
input, the speakers powered on and took volume but played silence. I wrongly
blamed the routing and added a `masterlink.route_audio` option to switch it
off. That made no difference and has been reverted.

**Shutdown:** Ctrl+C in `run-on-pc.sh` first sends `POST /mixer/power
{"on": false}` to `masterlink.py`, so the BeoLab 5s go into standby. Before
this was added (2026-11-28), stopping the launcher left them switched on.

**Still to check on the speakers:**
- the wheel changes the BeoLab 5 volume;
- the speakers power on when playback starts;
- they stay on the digital input rather than switching to PowerLink audio.

## What doesn't work as on a Pi

- **Screen off.** `input.py` turns the screen off with `xrandr --output HDMI-1`,
  which does nothing on GNOME Wayland. It only logs a warning.
- **Updates and restart buttons.** The in-app update and restart buttons call
  `sudo systemctl …` on `beo-*` units, which don't exist here.
- **Saving settings.** Saving in `/config` tries to restart services through
  systemd. Restart the launcher instead for changes to take effect.

## Open issues

- **The main arc menu looks too small** on the BS5. The rest of the UI looks
  right. Not investigated yet. The Pi runs Chromium, so differences between
  Firefox and Chromium (zoom, font sizing, the kiosk window size) are the
  first thing to check.

## Installer bug found

`install/modules/librespot.sh` maps `x86_64` to `amd64`, but the go-librespot
release file is `go-librespot_linux_x86_64.tar.gz`. The download 404s on x86
machines. It doesn't affect a Pi (`arm64`).

## Removing it all

1. Run the undo commands printed at the end of `setup-ubuntu-pc.sh`. They
   remove the udev rule, the port-80 sysctl, `/etc/beosound5c` and the ufw
   rules.
2. Delete `~/.local/bin/go-librespot`, `~/.cache/beosound5c` and
   `~/snap/firefox/common/bs5-kiosk`.
3. Delete `tools/pc/` from the repository.

## PowerLink data for BeoLab 5 (music playing 2026-11-29)

Full write-up, evidence and open questions:
[bm5-powerlink-reverse-engineering.md](bm5-powerlink-reverse-engineering.md).

Working recipe: Ubuntu sound output = the CM102S **Digital Stereo (IEC958)** (Analog
Stereo was set when it was silent, cause unproven), `volume.speaker_type: "beolab5"` in
`/etc/beosound5c/config.json`, PowerLink connected, dongle output straight to the speakers' S/PDIF. Config backup:
`config.json.bak-pre-speaker-type`.

From disassembling the BM5 service image (firmware `BLMedia.hex` v2.36, the same
version as this board; `BeoIpcML.exe` 6.2 and 7.0; `BeoIpcComObjects.dll` 7.0):

- B&O sends PowerLink **data** frames with PC2 opcode `FA`; neither
  `masterlink.py` nor libpc2 does. The firmware shifts the 6 bytes out on P1.7.
  `E3`/`EB` only set the analog volume (TDA7409); `EA` is speaker power/mute.
- Volume: `FA 30 D0 65 80 <0x28+2*vol> <vol>` (vol 0-90). Mute: `FA 30 D0 65 90 00 FF`.
- Source: `FA 38 F0 <src<<3> 40 <state<<4 | standby<<1> <track>`.
- SETTINGS > SOUND > SPEAKER TYPE = BEOLAB 5 writes registry `StaticPLAdr = 0x12`
  (CD), which overrides `src`: the source frame becomes `FA 38 F0 90 40 00 01`
  (the last byte, track, is assumed). Any other speaker type writes 0.
- B&O limits these frames to about one per 340 ms.
- The BM5 installation guide says to connect both PowerLink and S/PDIF to BeoLab 5.
- PowerLink pins (service manual 6.4): 1 power up, 2 signal GND, 3 L, 4 speaker ON,
  5 R, 6 data, 7 data GND.
- `E4 01` is "release bus lock", not "activate source". `E5 03` changes nothing in
  the local-output byte on this firmware.
- Test: `tools/pc/powerlink-data-test.py`. Working files: `~/bm5/`.
- Do not enable VT-x/VT-d for a VM on this PC (disk I/O errors). The VM scripts
  (`bm5-vm.sh`, `bm5-image-disk.sh`) are no longer needed.
