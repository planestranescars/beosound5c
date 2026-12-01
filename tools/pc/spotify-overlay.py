#!/usr/bin/python3
"""Show Spotify's own music video over the BS5 app (Ubuntu PC only).

Started by run-on-pc.sh when spotify.video_overlay is true. Needs the system
Python (PyGObject), Spotify started with --force-renderer-accessibility so its
buttons are visible to AT-SPI, and the bs5-kiosk GNOME extension, which owns
the window: this only decides when it should be seen.

In the "cinema" layout a YouTube video as long as the track goes first (choose),
and Spotify's is shown within the layout's frame, while there is room (has_room).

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
VERDICT_S = 8            # without an answer about YouTube's video by then
LOOKUP_S = 2             # it is being looked for by then, or won't be
TICK_MS = 250
# A track's buttons appear a moment after the track: look again at these ages.
SCAN_AGES = (0.7, 1.5, 3.0, 6.0)
RESCAN_S = 15            # afterwards; the user may switch video on or off
PRESS_COOLDOWN_S = 6
MAX_PRESSES = 3          # per track: a press that does nothing must not repeat
MAX_NODES = 6000
MIN_PICTURE = 200        # smaller is a video that is still being laid out
PICTURE_S = 10           # without its place by then, show the whole window
PLACE_S = 1.0            # moving may leave full screen: look again before showing

SWITCH_TO_AUDIO = "Switch to audio"
ENTER_FULLSCREEN = "Enter Full screen"
EXIT_FULLSCREEN = "Exit full screen"
VIDEO = "video"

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


def choose(router, track, age):
    """'spotify', 'youtube' or 'wait' for the track that has played for age
    seconds. A YouTube video as long as the track goes first: it stays within
    the BS5 app. That takes the app a few seconds to find out."""
    display = (router or {}).get("display") or {}
    found = (router or {}).get("music_video")
    if (found is None or display.get("playing_view") != "cinema"
            or display.get("show_video") is False):
        return "spotify"
    if track and found.get("track") == track.rsplit("/", 1)[-1]:
        return "youtube" if found.get("exact") else "spotify"
    if age >= VERDICT_S or (age >= LOOKUP_S and not found.get("url")
                            and not found.get("pending")):
        return "spotify"
    return "wait"


def framed(router):
    return ((router or {}).get("display") or {}).get("playing_view") == "cinema"


def has_room(router):
    """Within the frame it must not lie over the menu. An older router doesn't say."""
    return not framed(router) or (router or {}).get("picture_room", True)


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


def visible(extents):
    """What is left of the first rectangle (x, y, width, height) within all the
    others, or None if that is too little."""
    left, top, width, height = extents[0]
    right, bottom = left + width, top + height
    for x, y, w, h in extents[1:]:
        left, top = max(left, x), max(top, y)
        right, bottom = min(right, x + w), min(bottom, y + h)
    if right - left < MIN_PICTURE or bottom - top < MIN_PICTURE:
        return None
    return left, top, right - left, bottom - top


class Buttons:
    """Spotify's window through AT-SPI."""

    def __init__(self, atspi):
        self._atspi = atspi
        atspi.set_timeout(800, 800)
        self.enter = None
        self.picture = None   # where its video is in the window

    def scan(self):
        """Return (video, fullscreen), or None if Spotify can't be read."""
        self.enter = None
        self.picture = None
        desktop = self._atspi.get_desktop(0)
        for i in range(desktop.get_child_count()):
            app = desktop.get_child_at_index(i)
            if app and app.get_name() == "Chromium":   # what CEF calls itself
                found = self._find(app)
                if SWITCH_TO_AUDIO in found:
                    self.enter = found.get(ENTER_FULLSCREEN)
                    self.picture = self._place(found.get(VIDEO))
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
                if role == VIDEO:
                    # the one on show, not a small one elsewhere
                    if self._area(node) > self._area(found.get(VIDEO)):
                        found[VIDEO] = node
                    continue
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

    def _extents(self, node):
        e = node.get_component_iface().get_extents(self._atspi.CoordType.WINDOW)
        return e.x, e.y, e.width, e.height

    def _area(self, node):
        try:
            _, _, width, height = self._extents(node)
            return width * height
        except Exception:
            return 0

    def _place(self, node):
        """The video may be larger than the box it is in: what is visible of it."""
        try:
            extents = [self._extents(node)]
            while (node := node.get_parent()) and node.get_role_name() not in (
                    "application", "desktop frame"):
                if node.get_component_iface():
                    extents.append(self._extents(node))
            return visible([e for e in extents if e[2] > 0 and e[3] > 0])
        except Exception:
            return None   # went away while we looked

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
        self._picture = None
        self._last = None
        self._placed_at = None   # when Spotify was put on the BS5 for this showing
        self._warned = False
        self._announced, self._announced_at = "", 0.0
        self._video_track = None   # the last answer is about this track
        self._track_at, self._choice, self._view = now, None, None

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

    def _kiosk(self, method, part=None):
        args = self._glib.Variant("(iiii)", part) if part else None
        if self._call(KIOSK_NAME, KIOSK_PATH, KIOSK_IFACE, method, args) is None:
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
            self._track_at, self._choice = now, None
            self._presses.reset()
            self._scan_timer.restart(now)
        router = self._router()
        could = wanted(router, playback, True)
        if could and self._scan_timer.ready(now):
            self._look()
        # Once it is Spotify's it stays: no change in the middle of a song.
        if self._choice != "spotify" or self._view != self._shown_view(router):
            self._view = self._shown_view(router)
            choice = choose(router, track, now - self._track_at)
            if choice != self._choice and choice != "wait":
                log.info("%s's video, if any (%s)", choice, track)
            self._choice = choice
        self._announce(now)
        act = action(could and has_room(router) and self._video
                     and self._choice == "spotify", self._fullscreen,
                     self._presses.allowed(now))
        if act == "hide":
            self._placed_at = None
        part = self._picture if framed(router) else None
        if act == "show" and framed(router) and not part and now - self._track_at < PICTURE_S:
            act = "same"   # about to be known
        show = ("ShowPart", part) if part else ("Show", None)
        if act == "show" and (self._last or ("",))[0] not in ("Show", "ShowPart"):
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
        elif act in ("show", "hide") and self._last != (
                do := show if act == "show" else ("Hide", None)):
            # An extension from before ShowPart shows the whole window.
            if not self._kiosk(*do) and not (part and self._kiosk("Show")):
                return True
            log.info("%s (%s)", do[0] if not do[1] else f"{do[0]} {do[1]}", track)
            self._last = do
        if act in ("press", "wait"):
            self._last = None
        return True

    @staticmethod
    def _shown_view(router):
        return ((router or {}).get("display") or {}).get("playing_view")

    def _announce(self, now):
        """Tell the PLAYING view which track has Spotify's own video, so that it
        doesn't play YouTube's. Repeated for a kiosk that has just started."""
        chosen = self._video_track if self._choice == "spotify" else None
        track = (chosen or "").rsplit("/", 1)[-1]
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
        self._picture = self._buttons.picture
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
