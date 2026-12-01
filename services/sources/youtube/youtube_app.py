"""The helper process that reaches VacuumTube over D-Bus (mpris_helper.py)."""

import asyncio
import json
import logging
import os
import time

from lib.background_tasks import BackgroundTaskSet

log = logging.getLogger('beo-source-youtube')

HELPER = ["/usr/bin/python3",
          os.path.join(os.path.dirname(os.path.abspath(__file__)), "mpris_helper.py")]
REPLY_TIMEOUT = 5
RESTART_DELAY = 10   # before trying a helper that failed again


class App:
    def __init__(self):
        self.changed = asyncio.Event()
        self._proc = None
        self._tasks = BackgroundTaskSet(log, label="youtube_app")
        self._pending = {}
        self._number = 0
        self._retry_at = 0.0
        self._lock = asyncio.Lock()

    def _running(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    async def _start(self) -> bool:
        async with self._lock:
            if self._running():
                return True
            if time.monotonic() < self._retry_at:
                return False
            self._retry_at = time.monotonic() + RESTART_DELAY
            try:
                self._proc = await asyncio.create_subprocess_exec(
                    *HELPER, stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE, limit=1 << 20)
            except OSError as e:
                log.warning("Can't reach VacuumTube: %s", e)
                return False
            self._tasks.spawn(self._read(self._proc), name="youtube_app_reader")
            return True

    async def close(self):
        self._kill()
        await self._tasks.cancel_all()

    def _kill(self):
        if self._running():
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
            log.warning("VacuumTube: %s", e)
        finally:
            if self._proc is proc:
                self._kill()
            if self._proc is None:
                for waiting in self._pending.values():
                    if not waiting.done():
                        waiting.set_result(None)
                self._pending.clear()

    async def ask(self, cmd, **more):
        """The helper's answer, or None if there is no working helper."""
        if not await self._start():
            return None
        self._number += 1
        number = self._number
        waiting = self._pending[number] = asyncio.get_running_loop().create_future()
        try:
            self._proc.stdin.write(json.dumps({"id": number, "cmd": cmd, **more}).encode() + b"\n")
            return await asyncio.wait_for(waiting, REPLY_TIMEOUT)
        except (asyncio.TimeoutError, OSError) as e:
            log.warning("VacuumTube: no answer to %s (%s)", cmd, type(e).__name__)
            self._kill()
            return None
        finally:
            self._pending.pop(number, None)

    async def command(self, cmd, **more) -> bool:
        answer = await self.ask(cmd, **more)
        return bool(answer and answer.get("ok"))

    async def state(self) -> dict | None:
        """What it plays, or None if it isn't running."""
        answer = await self.ask("state")
        props = (answer or {}).get("props")
        if props is None:
            return None
        data = props.get("Metadata") or {}
        length = data.get("mpris:length")
        return {
            "status": props.get("PlaybackStatus") or "Stopped",
            "track": data.get("mpris:trackid") or "",
            "title": data.get("xesam:title") or "",
            "channel": ", ".join(data.get("xesam:artist") or []),
            "art_file": data.get("mpris:artUrl") or "",
            "position_ms": (props.get("Position") or 0) // 1000,
            "duration_ms": length // 1000 if length else None,
            "can_seek": props.get("CanSeek") is True,
        }
