#!/usr/bin/python3
"""Talks to VacuumTube (YouTube's TV app in a window) over D-Bus for service.py.

Runs with the system Python, because the venv has no PyGObject. Reads one JSON
request per line on stdin and answers on stdout, like the Spotify source's
helper. Prints {"event": "changed"} when something changes there. Exits when
stdin closes.

Every Chromium-based app is "chromium.instanceN" on the bus, so ours is found
by what it calls itself.
"""

import json
import os
import sys

APP = "VacuumTube"
PREFIX = "org.mpris.MediaPlayer2.chromium."
PATH = "/org/mpris/MediaPlayer2"
ROOT = "org.mpris.MediaPlayer2"
IFACE = "org.mpris.MediaPlayer2.Player"
PROPS = "org.freedesktop.DBus.Properties"
COMMANDS = ("Play", "Pause", "Next", "Previous")
OWN_NAME = "org.beosound5c.YouTube"     # the extension gives the window back when it goes
PICTURE = ("org.gnome.Shell", "/org/beosound5c/Picture", "org.beosound5c.Picture")


def main():
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    loop = GLib.MainLoop()
    found = [None]

    def send(message):
        print(json.dumps(message), flush=True)

    def call(name, path, iface, method, args=None):
        try:
            return bus.call_sync(name, path, iface, method, args, None,
                                 Gio.DBusCallFlags.NO_AUTO_START, 2000, None).unpack()
        except GLib.Error as e:
            if iface == IFACE:
                print(f"mpris {method}: {e.message}", file=sys.stderr, flush=True)
            return None

    def app():
        if found[0] is None:
            names = call("org.freedesktop.DBus", "/org/freedesktop/DBus",
                         "org.freedesktop.DBus", "ListNames") or [[]]
            for name in names[0]:
                if name.startswith(PREFIX):
                    got = call(name, PATH, PROPS, "Get", GLib.Variant("(ss)", (ROOT, "Identity")))
                    if got and got[0] == APP:
                        found[0] = name
        return found[0]

    def props():
        name = app()
        got = call(name, PATH, PROPS, "GetAll", GLib.Variant("(s)", (IFACE,))) if name else None
        return got[0] if got else None

    def handle(line):
        try:
            request = json.loads(line)
            number, cmd = request["id"], request["cmd"]
        except (ValueError, KeyError, TypeError):
            return
        ok, now = False, None
        if cmd == "state":
            now = props()
            ok = now is not None
        elif cmd == "SetPosition":
            # Only within the video that was meant: it may have just changed.
            playing = props() or {}
            track = (playing.get("Metadata") or {}).get("mpris:trackid")
            ok = (bool(track) and track == request.get("track")
                  and isinstance(request.get("position_us"), int)
                  and call(found[0], PATH, IFACE, cmd, GLib.Variant(
                      "(ox)", (track, request["position_us"]))) is not None)
        elif cmd in ("Show", "Hide"):
            # Its window within the BS5's layout (tools/pc/gnome-extension)
            got = call(*PICTURE, cmd)
            ok = got is not None and (cmd == "Hide" or bool(got and got[0]))
        elif cmd in COMMANDS:
            ok = app() is not None and call(found[0], PATH, IFACE, cmd) is not None
        send({"id": number, "ok": ok, "props": now})

    def changed(*_):
        send({"event": "changed"})

    def owner(_c, _s, _p, _i, _m, args):
        name, _old, new = args.unpack()
        if name.startswith(PREFIX):
            if name == found[0] and not new:
                found[0] = None
            changed()

    bus.signal_subscribe(None, PROPS, "PropertiesChanged", PATH, None,
                         Gio.DBusSignalFlags.NONE, changed)
    bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus",
                         "NameOwnerChanged", "/org/freedesktop/DBus", None,
                         Gio.DBusSignalFlags.NONE, owner)

    Gio.bus_own_name_on_connection(bus, OWN_NAME, Gio.BusNameOwnerFlags.NONE, None, None)

    pending = bytearray()

    def on_stdin(fd, condition):
        data = os.read(fd, 65536) if condition & GLib.IO_IN else b""
        if not data:
            loop.quit()
            return False
        pending.extend(data)
        while b"\n" in pending:
            line, _, rest = bytes(pending).partition(b"\n")
            pending[:] = rest
            handle(line)
        return True

    GLib.io_add_watch(sys.stdin.fileno(), GLib.PRIORITY_DEFAULT,
                      GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, on_stdin)
    loop.run()


if __name__ == "__main__":
    main()
