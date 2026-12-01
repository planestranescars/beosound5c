#!/usr/bin/python3
"""Talks to the Spotify desktop app over D-Bus (MPRIS) for spotify_local.py.

Runs with the system Python, because the venv has no PyGObject. Reads one JSON
request per line on stdin, {"id": 1, "cmd": "state"}, and answers on stdout.
Prints {"event": "changed"} when the app's track or playback state changes.
Exits when stdin closes, so it can't outlive the Spotify source.
"""

import json
import os
import sys

NAME = "org.mpris.MediaPlayer2.spotify"
PATH = "/org/mpris/MediaPlayer2"
IFACE = "org.mpris.MediaPlayer2.Player"
PROPS = "org.freedesktop.DBus.Properties"
COMMANDS = ("Play", "Pause", "Next", "Previous")


def main():
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    loop = GLib.MainLoop()

    def send(message):
        print(json.dumps(message), flush=True)

    def call(iface, method, args=None):
        """The reply, or None if the app isn't running or refuses."""
        try:
            return bus.call_sync(NAME, PATH, iface, method, args, None,
                                 Gio.DBusCallFlags.NO_AUTO_START, 2000, None).unpack()
        except GLib.Error as e:
            if iface == IFACE:   # state is asked often, also while the app is closed
                print(f"mpris {method}: {e.message}", file=sys.stderr, flush=True)
            return None

    def handle(line):
        try:
            request = json.loads(line)
            number, cmd = request["id"], request["cmd"]
        except (ValueError, KeyError, TypeError):
            return
        if cmd == "state":
            got = call(PROPS, "GetAll", GLib.Variant("(s)", (IFACE,)))
            send({"id": number, "ok": got is not None, "props": got[0] if got else None})
        elif cmd == "SetPosition":
            # Only within the track that was meant: it may have just changed.
            got = call(PROPS, "GetAll", GLib.Variant("(s)", (IFACE,)))
            playing = str(((got[0] if got else {}).get("Metadata") or {}).get("mpris:trackid") or "")
            ok = (playing.startswith("/")
                  and playing.rsplit("/", 1)[-1] == request.get("track")
                  and isinstance(request.get("position_us"), int)
                  and call(IFACE, cmd, GLib.Variant(
                      "(ox)", (playing, request["position_us"]))) is not None)
            send({"id": number, "ok": ok})
        elif cmd in COMMANDS:
            send({"id": number, "ok": call(IFACE, cmd) is not None})
        else:
            send({"id": number, "ok": False})

    def changed(*_):
        send({"event": "changed"})

    bus.signal_subscribe(NAME, PROPS, "PropertiesChanged", PATH, None,
                         Gio.DBusSignalFlags.NONE, changed)
    bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus",
                         "NameOwnerChanged", "/org/freedesktop/DBus", NAME,
                         Gio.DBusSignalFlags.NONE, changed)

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
