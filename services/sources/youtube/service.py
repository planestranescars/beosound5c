#!/usr/bin/env python3
# BeoSound 5c
# SPDX-License-Identifier: GPL-3.0-or-later
"""
BeoSound 5c YouTube (beo-source-youtube)

Follows VacuumTube, YouTube's TV app in a window (Flathub: rocks.shy.VacuumTube),
so that a video cast from a phone plays as an ordinary source: title and
channel, progress, pause, next and previous, seeking. There is nothing to browse
here; the phone chooses. Off unless the menu has it:

    "menu": { "YOUTUBE": "youtube" }

With "youtube": {"tv": "BeoVision"} the song menu can show the picture on that
screen and bring it back. The sound stays here, held back by tv_sound_delay_ms
while the picture is there, as a TV shows it a little late. With tv_host and
tv_input too, a B&O TV is switched on and to the PC's input first.

The app must run to be found by phones (tools/pc/run-on-pc.sh starts it). Its
sound goes to the default output. Port: 8784
"""

import asyncio
import logging
import os
import sys
import time

from aiohttp import web

# Shared library (services/) — must come first so ``lib`` is importable.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from lib.config import cfg
from lib.endpoints import YOUTUBE_PORT, source_url
from lib.source_base import SourceBase, _action_ts_ctx
from sources.youtube import youtube_thumbnail as thumbnail
from sources.youtube.youtube_app import App
from sources.youtube.tv_input import TvInput
from sources.youtube.tv_sound import TvSound

logging.basicConfig(level=logging.INFO, format='[%(levelname)s] %(message)s')
log = logging.getLogger('beo-source-youtube')

# A TV that wakes leaves the PC for a moment. The picture goes there once the
# screen has been back this long, else it would lose it and return to the BS5.
TV_STEADY_S = 4
TV_WAIT_S = 30
TV_LOOK_S = 0.5

POLL = 5.0            # besides what the app says itself
SETTLE = 0.4          # a new video's title comes a moment after it starts
WINDOW_S = 12         # the PLAYING view asks for the picture this often, or it goes
PAUSE_DEBOUNCE = 0.8  # between videos it is paused for a moment


class YouTubeService(SourceBase):
    id = "youtube"
    name = "YouTube"
    port = YOUTUBE_PORT
    player = "local"     # the sound goes to this device's own output
    action_map = {
        "play": "play", "pause": "pause", "go": "toggle", "stop": "stop",
        "next": "next", "prev": "prev", "right": "next", "left": "prev",
        "up": "next", "down": "prev",
    }

    def __init__(self):
        super().__init__()
        self.app = None
        self.state = "gone"        # gone | available | playing | paused
        self.now = None            # the last reading
        self._shown = None         # (track, title, channel) the PLAYING view has
        self._art = None           # (bytes, type) of what is shown
        self._art_rev = 0
        self._held = False         # stopped by the router, until it plays again
        self._art_task = None
        self._window = False       # its picture is on the BS5
        self._window_asked = 0.0
        self._tv = cfg("youtube", "tv", default="")   # what the TV calls itself
        self._tv_input = TvInput(cfg("youtube", "tv_host", default=""),
                                 cfg("youtube", "tv_input", default=""))
        self._tv_moving = False
        self._sound = TvSound(cfg("youtube", "tv_sound_delay_ms", default=100))

    # ── Lifecycle ──

    async def on_start(self):
        self.app = App()
        self._spawn(self._watch(), name="youtube_watch")

    async def on_stop(self):
        await self._sound.follow(False, None)
        await self.app.close()

    async def _watch(self):
        while True:
            self.app.changed.clear()
            try:
                await self._follow()
                await self._follow_tv()
                if self._window and (self.state not in ("playing", "paused")
                                     or time.monotonic() - self._window_asked > WINDOW_S):
                    await self._show_window(False)
            except Exception:
                log.exception("Following VacuumTube failed")
            try:
                await asyncio.wait_for(self.app.changed.wait(), POLL)
                await asyncio.sleep(SETTLE)
            except asyncio.TimeoutError:
                pass

    # ── Following the app ──

    async def _follow(self):
        now = await self.app.state()
        if now and now["status"] == "Paused" and self.state == "playing":
            await asyncio.sleep(PAUSE_DEBOUNCE)
            now = await self.app.state()
        self.now = now
        if now is None:
            if self.state != "gone":
                log.info("VacuumTube is not running")
                await self._become("gone")
            return
        status = now["status"]
        if status == "Playing":
            self._held = False
            if self.state != "playing":
                await self._take_over()
            elif self._key(now) != self._shown:
                await self._show("track_change")
        elif self._held or status == "Stopped" or self.state in ("gone", "available"):
            # A video that was paused before we looked is nobody's business yet.
            if self.state != "available":
                await self._become("available")
        elif self.state == "playing":
            await self._become("paused")
            await self._show("update")
        elif self._key(now) != self._shown:
            await self._show("track_change")

    async def _become(self, state):
        self.state = state
        if state in ("gone", "available"):
            self._shown = None
        _action_ts_ctx.set(0.0)
        self._action_ts = 0.0
        await self.register(state)

    async def _take_over(self):
        """It plays: by a phone, or because we asked. Stops what played before,
        wakes the speakers and shows PLAYING."""
        was = self.state
        self.state = "playing"
        self._action_ts = time.monotonic()
        _action_ts_ctx.set(self._action_ts)
        await self.register("playing", auto_power=True, navigate=was != "paused")
        await self._show("track_change" if self._key(self.now) != self._shown else "update")

    @staticmethod
    def _key(now):
        return now["track"], now["title"], now["channel"]

    async def _show(self, reason):
        now = self.now
        key = self._key(now)
        if key != self._shown:
            self._shown = key
            self._art = thumbnail.app_picture(now["art_file"])
            self._art_rev += 1
            if self._art_task and not self._art_task.done():
                self._art_task.cancel()
            self._art_task = self._spawn(self._find_art(key), name="youtube_art")
        await self._post(reason)

    async def _post(self, reason):
        art = source_url(self.port, f"/artwork?rev={self._art_rev}") if self._art else ""
        await self.post_media_update(
            title=self._shown[1] or self.name, artist=self._shown[2], album="", artwork=art,
            state="playing" if self.state == "playing" else "paused", reason=reason)

    async def _find_art(self, key):
        duration = (self.now or {}).get("duration_ms")
        video = await thumbnail.video_id(key[1], key[2], (duration or 0) / 1000)
        art = await thumbnail.picture(self._http_session, video) if video else None
        if art and key == self._shown and self.state in ("playing", "paused"):
            self._art = art
            self._art_rev += 1
            await self._post("update")

    # ── The TV ──

    async def _tv_now(self) -> tuple[bool, bool]:
        """(the TV can be used, the picture is on it), however it got there."""
        answer = await self.app.ask("tv", name=self._tv) if self._tv else None
        return bool(answer and answer.get("ok")), bool(answer and answer.get("on_tv"))

    async def _follow_tv(self):
        """The sound's delay goes with the picture, also when it was moved by hand."""
        if not self._tv:
            return
        playing = self.state == "playing"
        on_tv = (await self._tv_now())[1] if self.state in ("playing", "paused") else False
        await self._sound.follow(on_tv, (self.now or {}).get("track") if playing else None)

    async def _to_tv(self, on) -> dict:
        if self._tv_moving:
            return {"status": "error", "message": "Already moving"}
        if on:
            self._tv_moving = True
            try:
                ok = await self._send_to_tv()
            finally:
                self._tv_moving = False
        else:
            ok = await self.app.command("BringBack")
            self._window_asked = time.monotonic()
        if not ok:
            return {"status": "error", "message": "TV not found" if on else "Couldn't bring it back"}
        log.info("Picture %s", "on the TV" if on else "back from the TV")
        self._window = not on
        self.app.changed.set()       # the sound's delay follows
        return {"on_tv": on}

    async def _send_to_tv(self) -> bool:
        if not self._tv:
            return False
        if await self._tv_input.choose(self._http_session) and not await self._tv_steady():
            log.warning("TV: its screen didn't come back")
            return False
        answer = await self.app.ask("SendTo", name=self._tv)
        return bool(answer and answer.get("ok"))

    async def _tv_steady(self) -> bool:
        """Wait until the TV's screen has been there for a while."""
        start = since = time.monotonic()
        while time.monotonic() - start < TV_WAIT_S:
            await asyncio.sleep(TV_LOOK_S)
            if not (await self._tv_now())[0]:
                since = time.monotonic()
            elif time.monotonic() - since >= TV_STEADY_S:
                return True
        return False

    async def _handle_tv(self, request):
        """GET /tv — for the song menu."""
        there, on_tv = await self._tv_now() if self.state in ("playing", "paused") else (False, False)
        return web.json_response({"available": there, "on_tv": on_tv}, headers=self._cors_headers())

    async def _show_window(self, show) -> bool:
        ok = await self.app.command("Show" if show else "Hide")
        if (show and ok) != self._window:
            log.info("Picture %s", "on the BS5" if show and ok else "gone")
        self._window = show and ok
        return self._window

    # ── HTTP ──

    def add_routes(self, app):
        app.router.add_get("/position", self._handle_position)
        app.router.add_get("/artwork", self._handle_artwork)
        app.router.add_post("/window", self._handle_window)
        app.router.add_options("/window", self._handle_cors)
        app.router.add_get("/tv", self._handle_tv)

    async def _handle_position(self, request):
        """GET /position — same shape as the player's /player/position. Asked
        of the app each time: while a video loads, its position stands still."""
        now = await self.app.state() if self.state in ("playing", "paused") else None
        if not now or not now["duration_ms"]:
            return web.json_response({"supported": False}, headers=self._cors_headers())
        return web.json_response({
            "supported": True,
            "position_ms": min(now["position_ms"], now["duration_ms"]),
            "duration_ms": now["duration_ms"],
            "state": "playing" if now["status"] == "Playing" else "paused",
            "seekable": now["can_seek"],
        }, headers=self._cors_headers())

    async def _handle_window(self, request):
        """POST /window {"show": bool} — the PLAYING view has room for the picture,
        or hasn't. ``shown`` says whether it is there."""
        try:
            show = (await request.json()).get("show") is True
        except Exception:
            show = False
        show = show and self.state in ("playing", "paused")
        self._window_asked = time.monotonic()
        shown = await self._show_window(show) if show or self._window else False
        return web.json_response({"shown": shown}, headers=self._cors_headers())

    async def _handle_artwork(self, request):
        if not self._art:
            return web.Response(status=404, headers=self._cors_headers())
        return web.Response(body=self._art[0], content_type=self._art[1].split(";")[0],
                            headers={**self._cors_headers(), "Cache-Control": "no-store"})

    # ── Commands ──

    async def _play(self) -> bool:
        ok = await self.app.command("Play")
        self.app.changed.set()
        return ok

    async def _pause(self) -> bool:
        ok = await self.app.command("Pause")
        self.app.changed.set()
        return ok

    async def _seek(self, position_ms) -> bool:
        now = await self.app.state()
        if not now or not now["can_seek"] or isinstance(position_ms, bool) \
                or not isinstance(position_ms, int):
            return False
        position_ms = max(0, min(position_ms, now["duration_ms"] or 0))
        return await self.app.command("SetPosition", track=now["track"],
                                      position_us=position_ms * 1000)

    async def handle_command(self, cmd, data) -> dict:
        if cmd == "toggle":
            cmd = "pause" if self.state == "playing" else "play"
        if cmd == "play":
            await self._play()
        elif cmd == "pause":
            await self._pause()
        elif cmd == "stop":
            # Another source takes over, or standby. The router is in the middle
            # of that, so registering is left to _follow.
            self._held = True
            await self._pause()
        elif cmd in ("next", "prev"):
            await self.app.command("Next" if cmd == "next" else "Previous")
            self.app.changed.set()
        elif cmd == "seek":
            return {"state": self.state, "seeked": await self._seek(data.get("position_ms"))}
        elif cmd == "tv":
            return await self._to_tv(data.get("on") is True)
        else:
            return {"status": "error", "message": f"Unknown: {cmd}"}
        return {"state": self.state}

    async def handle_activate(self, data):
        """GO in the menu, or a source button: carry on with what it has."""
        now = await self.app.state()
        if now and now["status"] != "Stopped" and now["title"]:
            await self._play()
        else:
            log.info("Nothing to play: choose a video on a phone")
        return {"state": self.state}

    async def handle_resync(self) -> dict:
        if self.state == "gone":
            return {"status": "ok", "resynced": False}
        await self.register(self.state)
        if self.state in ("playing", "paused") and self._shown:
            await self._post("resync")
        return {"status": "ok", "resynced": True}

    async def handle_status(self) -> dict:
        now = self.now or {}
        return {"source": self.id, "name": self.name, "play_state": self.state,
                "title": now.get("title", ""), "channel": now.get("channel", "")}


if __name__ == "__main__":
    asyncio.run(YouTubeService().run())
