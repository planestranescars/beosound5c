"""Holds YouTube's sound back while its picture is on a TV (tools/pc/tv-sound-delay.sh)."""

import asyncio
import logging
import os
import time

log = logging.getLogger('beo-source-youtube')

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "..", "..", "..", "tools", "pc", "tv-sound-delay.sh")
TIMEOUT = 15
AGAIN_S = 30     # a video can open a new sound stream: put the delay on that too


class TvSound:
    def __init__(self, delay_ms):
        good = isinstance(delay_ms, int) and not isinstance(delay_ms, bool)
        self.delay_ms = max(0, min(delay_ms, 1000)) if good else 0
        self._on = False
        self._track = None
        self._at = 0.0

    async def follow(self, on_tv, track):
        """``track`` is what plays now, None while nothing does."""
        if not on_tv:
            if self._on:
                self._on = False
                self._track = None
                await self._run("off")
            return
        if not self.delay_ms or track is None:
            return
        if self._on and track == self._track and time.monotonic() - self._at < AGAIN_S:
            return
        self._on, self._track, self._at = True, track, time.monotonic()
        await self._run(str(self.delay_ms))

    async def _run(self, what):
        try:
            proc = await asyncio.create_subprocess_exec(
                SCRIPT, what, stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        except OSError as e:
            log.warning("TV sound: %s", e)
            return
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), TIMEOUT)
        except asyncio.TimeoutError:
            proc.kill()
            log.warning("TV sound: no answer")
            return
        if proc.returncode:
            log.warning("TV sound: %s", out.decode("utf-8", "replace").strip()[-300:])
