# Remotes & IR

## BeoRemote One (Bluetooth)

BeoRemote One connects over BLE and is handled by the `beo-bluetooth` service. Pair it on the device: put the remote in pairing mode (a new remote is already; otherwise LIST > Settings > Pairing > Pair, until it shows "Open for pairing"), then open the **SYSTEM** menu, go to the **Remotes** tab, select **Pair New Remote** and press GO. The BS5c searches for up to 60 seconds, then pairs, trusts and connects the remote, and shows its progress on screen. From the command line, `sudo tools/bt/pair-remote.sh` does the same. Any paired BeoRemote One works; `bluetooth.remote_mac` in `config.json` is optional and only used for logging the remote's battery and signal.

## IR Source Buttons (Beo4 / BeoRemote One)

If a BeoRemote One or Beo4 IR remote is connected, its source buttons (RADIO, CD, TV, etc.) can be mapped to BS5c sources. When pressed, the mapped source activates and starts playback immediately.

Add a `"source"` field to any source in `config.json` (or use the IR trigger field in the web UI):

```json
{
  "spotify": { "client_id": "...", "source": "radio" },
  "usb":     { "source": "amem" },
  "cd":      { "source": "cd" },
  "plex":    { "source": "tv" }
}
```

If no source mappings are configured, the BS5c still handles volume, off, and power for audio commands — sources are just selected from the on-screen menu instead of the remote.

### Audio and Video Master

In B&O systems, each source is classified as Audio or Video. A device that handles a source type is the **audio master** or **video master** for that room. The BS5c auto-detects its role based on your source mappings:

- Only audio sources mapped → BS5c is the **audio master**. Video commands (volume, off) pass through to Home Assistant for an external video master (e.g. a BeoVision TV).
- Any video source mapped → BS5c is also the **video master**. Volume, off, and transport work for all source buttons.

| Audio sources | Video sources | Passthrough |
|---|---|---|
| `radio`, `amem`, `cd`, `n.radio`, `n.music`, `spotify` | `tv`, `dvd`, `dtv`, `v.aux`, `a.aux`, `vmem`, `pc`, `youtube`, `doorcam`, `photo`, `usb2` | `light` (always forwarded to HA) |

**Audio master only** (video handled by a BeoVision):
```json
{ "spotify": { "source": "radio" }, "cd": { "source": "cd" } }
```

**Audio + video master** (BS5c controls everything):
```json
{ "spotify": { "source": "radio" }, "plex": { "source": "tv" } }
```

### A Beo4 that controls only the BS5c

A Beo4 sends each key as Audio or Video, depending on the last source button pressed (TV
makes it Video). By default, presses of the type the BS5c isn't master for go on to Home
Assistant, so after TV the volume and GO keys seem dead. If another remote looks after the TV,
make the BS5c act on every Beo4 key:

```json
{ "remote": { "handle_all": true }, "spotify": { "source": "cd" } }
```

The router's log then shows `Device type handling: audio=True, video=True`.

### LIGHT keys and Home Assistant

LIGHT presses always go on to Home Assistant's `beosound5c` webhook, with `device_type`
`Light` and the key that followed (`1`, `2`, `go`, `0` …). A Home Assistant automation does
the rest. For example, LIGHT 1 toggles one lamp and LIGHT 0 turns everything off:

```yaml
triggers:
  - trigger: webhook
    webhook_id: beosound5c
    local_only: true
conditions:
  - condition: template
    value_template: "{{ trigger.json.device_type == 'Light' }}"
actions:
  - choose:
      - conditions: "{{ trigger.json.action == '1' }}"
        sequence:
          - action: light.toggle
            target: { entity_id: light.lamp_one }
      - conditions: "{{ trigger.json.action == '0' }}"
        sequence:
          - action: light.turn_off
            target: { entity_id: [light.lamp_one, light.lamp_two] }
```

### Standby, and why a Beo4 can't wake the PC

The Beo4's standby key does what the BS5's power button does, including suspending the PC
when that is set up (see [ubuntu-pc.md](ubuntu-pc.md)). Nothing on the Beo4 wakes the PC
again: the BS5's controls, or the PC's own button or keyboard, do that.

The PC2 board can send a USB wake signal when it receives a Beo4 key, but only in some of its
modes, and on the Ubuntu PC tested it doesn't wake the PC from sleep. The details are in
[pc2-firmware.md](pc2-firmware.md).

## Beo6

The BS5c can be controlled by a [Beo6](https://support.bang-olufsen.com/hc/en-us/articles/360041401952-Beo6) remote. Basic control (volume, source selection) works out of the box. For two-way artwork display and playlist browsing on the Beo6 screen, the `beo-beo6` service emulates a BeoMaster 5's XMPP-based BeoNet interface.

### Setup

1. **Add `"beo6": {}` to `config.json`** and restart services. This enables the `beo-beo6` service.
2. **Configure a BeoSound 5 in the Beo6 Configuration Tool** — add a BeoSound 5 device and sync it to the Beo6.
3. **Enable wireless on the Beo6** — hold the power button and press GO to enter settings. Turn on wireless networking.
4. **Set the BS5c IP address** in the Beo6 network settings.

The Beo6 connects to the BS5c over XMPP (port 5222). Cover art is served via HTTP on port 8080.
