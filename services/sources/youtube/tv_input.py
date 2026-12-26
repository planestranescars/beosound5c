"""Switches the TV on and to the PC's input, over the network.

For the B&O TVs with the BeoZone API on port 8080 (BeoVision Avant). No login.
Choosing an input also wakes the TV from standby.
"""

import asyncio
import json
import logging

from aiohttp import ClientError, ClientTimeout

log = logging.getLogger('beo-source-youtube')

TIMEOUT = ClientTimeout(total=5)


class TvInput:
    def __init__(self, host, source):
        self._url = f"http://{host}:8080/BeoZone/Zone/" if host and source else None
        self._source = source

    async def choose(self, session) -> bool | None:
        """True: it was off or on something else, and changes now. False: it
        shows the PC already. None: not set up, or no answer."""
        if not self._url:
            return None
        try:
            now = await self._get(session, "ActiveSources")
            if self._is_ours((now.get("activeSources") or {}).get("primary")):
                return False
            sources = (await self._get(session, "Sources")).get("sources") or []
            ours = next((s[0] for s in sources if self._is_ours(s[0])), None)
            if not ours:
                log.warning("TV: it has no input called %s", self._source)
                return None
            async with session.post(self._url + "ActiveSources", timeout=TIMEOUT,
                                    json={"activeSources": {"primary": ours}}) as resp:
                resp.raise_for_status()
            log.info("TV: switched to %s", self._source)
            return True
        except (ClientError, asyncio.TimeoutError, OSError, ValueError,
                AttributeError, TypeError, IndexError) as e:
            log.warning("TV: %s: %s", type(e).__name__, e)
            return None

    def _is_ours(self, source):
        return isinstance(source, str) and source.split(":")[0] == self._source

    async def _get(self, session, what):
        async with session.get(self._url + what, timeout=TIMEOUT) as resp:
            resp.raise_for_status()
            return json.loads(await resp.text())
