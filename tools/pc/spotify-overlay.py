#!/usr/bin/python3
"""Show Spotify's own music video over the BS5 app (Ubuntu PC only).

Started by run-on-pc.sh when spotify.video_overlay is true. Needs the system
Python (PyGObject), Spotify started with --force-renderer-accessibility so its
buttons are visible to AT-SPI, and the bs5-kiosk GNOME extension, which owns
the window: this only decides when it should be seen.

A song is showing video while Spotify offers "Switch to audio". The English
button names below are Spotify's, so this needs Spotify in English.
"""

import json
import logging
import signal
import sys
import time
import urllib.request

ROUTER_STATUS = "http://localhost:8770/router/status"
ROUTER_BROADCAST = "http://localhost:8770/router/broadcast"
ANNOUNCE_S = 10
TICK_MS = 250
# A track's buttons appear a moment after the track: look again at these ages.
SCAN_AGES = (0.7, 1.5, 3.0, 6.0)
RESCAN_S = 15            # afterwards; the user may switch video on or off
PRESS_COOLDOWN_S = 6
MAX_PRESSES = 3          # per track: a press that does nothing must not repeat
MAX_NODES = 6000
PLACE_S = 1.0            # moving may leave full screen: look again before showing

SWITCH_TO_AUDIO = "Switch to audio"
ENTER_FULLSCREEN = "Enter Full screen"
EXIT_FULLSCREEN = "Exit full screen"

KIOSK_NAME = "org.gnome.Shell"
KIOSK_PATH = "/org/beosound5c/Kiosk"
KIOSK_IFACE = "org.beosound5c.Kiosk"
OWN_NAME = "org.beosound5c.SpotifyOverlay"   # the extension releases on exit
MPRIS_NAME = "org.mpris.MediaPlayer2.spotify"
MPRIS_PATH = "/org/mpris/MediaPlayer2"
MPRIS_IFACE = "org.mpris.MediaPlayer2.Player"

log = logging.getLogger("spotify-overlay")


def wanted(router, playback, video):
    """Should Spotify's video be on the BS5 now?"""
    return bool(router
                and router.get("active_source") == "spotify"
                and router.get("active_view") == "menu/playing"
                and playback == "Playing"
                and video)


def action(want, fullscreen, can_press):
    """'hide', 'show', 'press' (go full screen first) or 'wait'."""
    if not want:
        return "hide"
    if fullscreen:
        return "show"
    return "press" if can_press else "wait"


class Presses:
    """Limits how often the full-screen button is pressed."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.count, self.last = 0, float("-inf")

    def allowed(self, now):
        return self.count < MAX_PRESSES and now - self.last >= PRESS_COOLDOWN_S

    def pressed(self, now):
        self.count, self.last = self.count + 1, now


class ScanTimer:
    """When to look at Spotify's buttons: soon after a change, then rarely."""

    def __init__(self, now):
        self.restart(now)

    def restart(self, now):
        self.due = [now + a for a in SCAN_AGES]

    def ready(self, now):
        if now < self.due[0]:
            return False
        self.due = [t for t in self.due if t > now] or [now + RESCAN_S]
        return True


class Buttons:
    """Spotify's window through AT-SPI."""

    def __init__(self, atspi):
        self._atspi = atspi
        atspi.set_timeout(800, 800)
        self.enter = None

    def scan(self):
        """Return (video, fullscreen), or None if Spotify can't be read."""
        self.enter = None
        desktop = self._atspi.get_desktop(0)
        for i in range(desktop.get_child_count()):
            app = desktop.get_child_at_index(i)
            if app and app.get_name() == "Chromium":   # what CEF calls itself
                found = self._find(app)
                if SWITCH_TO_AUDIO in found:
                    self.enter = found.get(ENTER_FULLSCREEN)
                    return True, EXIT_FULLSCREEN in found
                if found:
                    return False, EXIT_FULLSCREEN in found
        return None

    def _find(self, app):
        names = {SWITCH_TO_AUDIO, ENTER_FULLSCREEN, EXIT_FULLSCREEN}
        found, stack, seen = {}, [app], 0
        while stack and seen < MAX_NODES:
            node = stack.pop()
            seen += 1
            try:
                role = node.get_role_name()
                if "button" in role:
                    if node.get_name() in names:
                        found[node.get_name()] = node
                    continue
                if role in ("table", "list"):
                    continue   # the library: thousands of nodes, no controls
                for j in range(min(node.get_child_count(), 200)):
                    child = node.get_child_at_index(j)
                    if child:
                        stack.append(child)
            except Exception:
                continue   # went away while we looked
        return found

    def press_enter(self):
        try:
            return bool(self.enter and self.enter.do_action(0))
        except Exception as e:
            log.warning("Full screen press failed: %s", e)
            return False


class Overlay:
    def __init__(self, gio, glib, buttons):
        self._gio, self._glib, self._buttons = gio, glib, buttons
        self._bus = gio.bus_get_sync(gio.BusType.SESSION, None)
        now = time.monotonic()
        self._scan_timer, self._presses = ScanTimer(now), Presses()
        self._track = None
        self._video = self._fullscreen = False
        self._last = None
        self._placed_at = None   # when Spotify was put on the BS5 for this showing
        self._warned = False
        self._announced, self._announced_at = "", 0.0
        self._video_track = None   # the last answer is about this track

    def _call(self, name, path, iface, method, args=None):
        try:
            return self._bus.call_sync(name, path, iface, method, args, None,
                                       self._gio.DBusCallFlags.NO_AUTO_START,
                                       1000, None).unpack()
        except self._glib.Error:
            return None

    def _mpris(self):
        got = self._call(MPRIS_NAME, MPRIS_PATH, "org.freedesktop.DBus.Properties",
                         "GetAll", self._glib.Variant("(s)", (MPRIS_IFACE,)))
        props = got[0] if got else {}
        return (props.get("PlaybackStatus"),
                (props.get("Metadata") or {}).get("mpris:trackid"))

    @staticmethod
    def _router():
        try:
            with urllib.request.urlopen(ROUTER_STATUS, timeout=0.8) as r:
                return json.load(r)
        except (OSError, ValueError):
            return None

    def _kiosk(self, method):
        if self._call(KIOSK_NAME, KIOSK_PATH, KIOSK_IFACE, method) is None:
            if not self._warned:
                self._warned = True
                log.warning("bs5-kiosk extension didn't answer %s: reinstall it, "
                            "then log out and in", method)
            return False
        return True

    def tick(self):
        now = time.monotonic()
        playback, track = self._mpris()
        if track != self._track:
            # Keep the last answer until the scan: video to video shouldn't blink.
            self._track = track
            self._video_track = None
            self._presses.reset()
            self._scan_timer.restart(now)
        could = wanted(self._router(), playback, True)
        if could and self._scan_timer.ready(now):
            self._look()
        self._announce(now)
        act = action(could and self._video, self._fullscreen,
                     self._presses.allowed(now))
        if act == "hide":
            self._placed_at = None
        if act == "show" and self._last != "show":
            # Spotify can be full screen on another monitor already (it outlives
            # this helper), and the extension won't show it there: move it first.
            if self._placed_at is None:
                if self._kiosk("Prepare"):
                    self._placed_at = now
                    self._last = None
                    self._scan_timer.restart(now)
                return True
            if now - self._placed_at < PLACE_S:
                return True
        if act == "press":
            # Full screen lands on the monitor the window is on, so move first.
            if self._kiosk("Prepare"):
                self._presses.pressed(now)
                self._placed_at = now
                self._glib.timeout_add(700, self._press)
                self._scan_timer.restart(now + 1)
        elif act != "wait" and act != self._last:
            if not self._kiosk("Show" if act == "show" else "Hide"):
                return True
            log.info("%s (%s)", act, track)
            self._last = act
        if act in ("press", "wait"):
            self._last = None
        return True

    def _announce(self, now):
        """Tell the PLAYING view which track has Spotify's own video, so that it
        doesn't play YouTube's. Repeated for a kiosk that has just started."""
        track = (self._video_track or "").rsplit("/", 1)[-1]
        if track == self._announced and (not track or now - self._announced_at < ANNOUNCE_S):
            return
        self._announced, self._announced_at = track, now
        body = json.dumps({"type": "external_video", "data": {"track": track}}).encode()
        try:
            urllib.request.urlopen(urllib.request.Request(
                ROUTER_BROADCAST, body, {"Content-Type": "application/json"}), timeout=0.8).close()
        except OSError:
            self._announced = None

    def _look(self):
        seen = self._buttons.scan()
        self._video, self._fullscreen = seen if seen else (False, False)
        self._video_track = self._track if self._video else None

    def _press(self):
        # Moving may itself have left full screen, so look again first.
        self._look()
        if self._video and not self._fullscreen:
            log.info("pressing full screen: %s", self._buttons.press_enter())
        return False


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    import gi
    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi, Gio, GLib
    overlay = Overlay(Gio, GLib, Buttons(Atspi))
    loop = GLib.MainLoop()
    Gio.bus_own_name(Gio.BusType.SESSION, OWN_NAME, Gio.BusNameOwnerFlags.NONE,
                     None, None, lambda *_: (log.error("already running"), loop.quit()))
    for sig in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, sig, loop.quit)
    GLib.timeout_add(TICK_MS, overlay.tick)
    loop.run()


if __name__ == "__main__":
    sys.exit(main())
