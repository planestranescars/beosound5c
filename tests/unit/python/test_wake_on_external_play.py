"""Music started outside the BS5 (Spotify app, phone) wakes it from standby."""

import asyncio
import time
from unittest.mock import AsyncMock

import pytest

import router as router_mod


@pytest.mark.parametrize("was,player,on,off_ago,wakes", [
    ("paused", "local", False, 60, True),
    ("available", "local", False, 60, True),
    ("paused", "local", True, 60, False),     # already on: leave the view alone
    ("paused", "remote", False, 60, False),   # plays on another speaker
    ("paused", "local", False, 1, False),     # the tail of our own standby
    (None, "local", False, 60, False),        # resync after a restart
])
def test_external_play(was, player, on, off_ago, wakes):
    async def go():
        r = router_mod.EventRouter()
        r._volume = AsyncMock()
        r._volume.is_on.return_value = on
        r._wake_screen = AsyncMock()
        r.media.broadcast = AsyncMock()
        r.registry._persist_active = lambda: None
        r._output_off_at = time.monotonic() - off_ago
        if was:
            await r.registry.update("spotify", "available", r, player=player)
            if was == "paused":
                await r.registry.update("spotify", "paused", r)
        await r.registry.update("spotify", "playing", r, player=player)
        assert r._volume.power_on.await_count == int(wakes)
        assert r._wake_screen.await_count == int(wakes)
    asyncio.run(go())
