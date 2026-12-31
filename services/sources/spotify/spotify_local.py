"""
Spotify Connect control for the Spotify app on this computer.

The app itself says what it plays and takes play/pause/next/previous, over
D-Bus (mpris_helper.py). That costs no Web API quota, reports changes as they
happen, and works when Spotify's servers refuse us. Only starting a playlist or
track still needs the Web API. If the helper can't run here, everything falls
back to the Web API.
"""

import asyncio
import json
import logging
import os
import socket
import time

from lib.background_tasks import BackgroundTaskSet
from spotify_connect import SpotifyConnect

log = logging.getLogger('beo-source-spotify')

HELPER = [
    "/usr/bin/python3",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "mpris_helper.py"),
]
REPLY_TIMEOUT = 3
RESTART_DELAY = 30   # before trying a helper that failed again
PLAY_CONFIRM_TIMEOUT = 3
PLAY_CONFIRM_INTERVAL = 0.25


def is_this_computer(device_name: str) -> bool:
    """The Spotify app names its Connect device after the computer."""
    return bool(device_name) and device_name.strip().lower() == socket.gethostname().lower()


def track_uri(trackid: str) -> str:
    """'/com/spotify/track/ID' (or an older 'spotify:track:ID') as a URI."""
    if trackid.startswith("/com/spotify/"):
        return "spotify:" + trackid[len("/com/spotify/"):].replace("/", ":")
    return trackid


class SpotifyLocal(SpotifyConnect):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.changed = asyncio.Event()   # the app's track or state changed
        self._proc = None
        self._tasks = BackgroundTaskSet(log, label="spotify_local")
        self._pending = {}
        self._number = 0
        self._retry_at = 0.0
        self._start_lock = asyncio.Lock()

    @property
    def is_local(self) -> bool:
        """True while the helper is answering."""
        return self._proc is not None and self._proc.returncode is None

    async def start(self) -> bool:
        async with self._start_lock:
            if self.is_local:
                return True
            if time.monotonic() < self._retry_at:
                return False
            self._retry_at = time.monotonic() + RESTART_DELAY
            try:
                self._proc = await asyncio.create_subprocess_exec(
                    *HELPER, stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE, limit=1 << 20)
            except OSError as e:
                log.warning("Spotify app control can't start: %s", e)
                return False
            self._tasks.spawn(self._read(self._proc), name="spotify_app_reader")
        if await self._ask("state") is None:
            log.warning("Spotify app control isn't answering; using the Web API")
            self._kill()
            return False
        log.info("Controlling the Spotify app on this computer directly")
        return True

    async def close(self):
        self._kill()
        await self._tasks.cancel_all()
        await super().close()

    def _kill(self):
        if self.is_local:
            try:
                self._proc.kill()
            except ProcessLookupError:
                pass
        self._proc = None

    async def _read(self, proc):
        try:
            while line := await proc.stdout.readline():
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                if message.get("event") == "changed":
                    self.changed.set()
                    continue
                waiting = self._pending.pop(message.get("id"), None)
                if waiting and not waiting.done():
                    waiting.set_result(message)
        except ValueError as e:
            log.warning("Spotify app control: %s", e)
        finally:
            if self._proc is proc:
                self._kill()
            if self._proc is None:   # not already replaced by a new helper
                for waiting in self._pending.values():
                    if not waiting.done():
                        waiting.set_result(None)
                self._pending.clear()

    async def _ask(self, cmd, **more):
        """The helper's answer, or None if there is no working helper."""
        if not self.is_local:
            return None
        self._number += 1
        number = self._number
        waiting = self._pending[number] = asyncio.get_running_loop().create_future()
        try:
            self._proc.stdin.write(json.dumps({"id": number, "cmd": cmd, **more}).encode() + b"\n")
            return await asyncio.wait_for(waiting, REPLY_TIMEOUT)
        except (asyncio.TimeoutError, OSError) as e:
            log.warning("Spotify app control: no answer to %s (%s)", cmd, type(e).__name__)
            self._kill()
            return None
        finally:
            self._pending.pop(number, None)

    async def _command(self, cmd, fallback):
        await self.start()
        answer = await self._ask(cmd)
        if answer is None:
            return await fallback()
        return bool(answer.get("ok"))

    async def next(self) -> bool:
        return await self._command("Next", super().next)

    async def previous(self) -> bool:
        return await self._command("Previous", super().previous)

    async def pause(self) -> bool:
        return await self._command("Pause", super().pause)

    async def resume(self) -> bool:
        return await self._command("Play", super().resume)

    async def play(self, context_uri=None, uris=None, offset=None,
                   expected_uri=None) -> bool:
        ok = await super().play(context_uri, uris, offset, expected_uri)
        if not ok or not expected_uri or not self.is_local:
            return ok

        deadline = time.monotonic() + PLAY_CONFIRM_TIMEOUT
        while True:
            track = await self.currently_playing()
            if track and track.get("uri") == expected_uri:
                if track.get("is_playing"):
                    return True
                log.info("Spotify app loaded requested track paused; resuming via MPRIS")
                return await self.resume()

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                log.warning("Spotify app did not report requested track after Connect play")
                return True
            try:
                await asyncio.wait_for(self.changed.wait(),
                                       min(PLAY_CONFIRM_INTERVAL, remaining))
            except asyncio.TimeoutError:
                pass
            self.changed.clear()

    async def seek(self, position_ms: int, uri: str) -> bool:
        await self.start()
        answer = await self._ask("SetPosition", track=uri.rsplit(":", 1)[-1],
                                 position_us=position_ms * 1000)
        if answer is None:
            return await super().seek(position_ms, uri)
        return bool(answer.get("ok"))

    async def currently_playing(self):
        await self.start()
        asked_at = time.monotonic()
        answer = await self._ask("state")
        if answer is None:
            return await super().currently_playing()
        answered_at = time.monotonic()
        props = answer.get("props") or {}
        data = props.get("Metadata") or {}
        uri = track_uri(str(data.get("mpris:trackid") or ""))
        if not uri or props.get("PlaybackStatus") not in ("Playing", "Paused"):
            return None   # app closed, or nothing loaded
        position, length = props.get("Position"), data.get("mpris:length")
        return {
            "title": data.get("xesam:title") or "",
            "artist": ", ".join(data.get("xesam:artist") or []),
            "album": data.get("xesam:album") or "",
            "artwork": data.get("mpris:artUrl") or "",
            "uri": uri,
            "duration_ms": length // 1000 if length else None,
            "is_playing": props["PlaybackStatus"] == "Playing",
            "position_ms": position // 1000 if position is not None else None,
            "read_at": (asked_at + answered_at) / 2,
        }
