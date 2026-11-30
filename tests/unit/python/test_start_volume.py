"""Speakers that come on at a set level: the router and the UI must hold that
level, not the one from before standby, or the first wheel turn jumps."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from lib.volume_adapters.powerlink import PowerLinkVolume
from test_router import make_router


class Mixer:
    """masterlink.py's mixer API; also the session that reaches it."""

    def __init__(self, on=False, volume=0, status=200):
        self.on, self.volume, self.status, self.posts = on, volume, status, []

    def _reply(self):
        mixer = self

        class Reply:
            status = mixer.status

            async def __aenter__(self):
                await asyncio.sleep(0.01)
                return self

            async def __aexit__(self, *a):
                pass

            async def json(self):
                return {"speakers_on": mixer.on, "volume_confirmed": mixer.volume}
        return Reply()

    def get(self, url, **kw):
        return self._reply()

    def post(self, url, json, **kw):
        self.posts.append(json)
        if self.status == 200:
            self.on = json.get("on", self.on)
            self.volume = json.get("volume", self.volume)
        return self._reply()


def scenario(steps, **mixer_args):
    async def main():
        mixer = Mixer(**mixer_args)
        router = make_router()
        router._session = mixer
        router.media = MagicMock(broadcast=AsyncMock())
        with patch("router.create_volume_adapter",
                   lambda s: PowerLinkVolume("localhost", 80, 30, s)):
            await router._init_volume_adapter()
        result = steps(router, mixer)
        await result
        await asyncio.sleep(0.4)   # debounce
        return router, mixer
    return asyncio.run(main())


def last_broadcast(router):
    return router.media.broadcast.await_args.args


def test_standby_forgets_the_level_without_showing_it():
    async def steps(r, m):
        assert r.volume == 71.25
        await r._volume.power_off()
        assert r.volume == 37.5
    r, m = scenario(steps, on=True, volume=57)
    assert last_broadcast(r) == ("volume_update", {"volume": 38, "show": False})


def test_coming_on_shows_the_start_level():
    async def steps(r, m):
        await r._volume.power_off()
        await r._volume.power_on()
    r, m = scenario(steps, on=True, volume=57)
    assert (r.volume, m.volume) == (37.5, 30)
    assert last_broadcast(r) == ("volume_update", {"volume": 38})


def test_first_turn_after_standby_moves_from_the_start_level():
    async def steps(r, m):
        await r._volume.power_off()
        await r._volume.power_on()
        await r.set_volume(r.volume + 2.5, broadcast=False)
    r, m = scenario(steps, on=True, volume=57)
    assert m.volume == 32


def test_turn_that_wakes_the_speakers_is_kept_and_shown():
    async def steps(r, m):
        await r._volume.power_off()
        await r.set_volume(40, broadcast=False)
    r, m = scenario(steps, on=True, volume=57)
    assert m.on and (r.volume, m.volume) == (40, 32)
    assert last_broadcast(r) == ("volume_update", {"volume": 40})


def test_two_wakes_at_once_send_one():
    async def steps(r, m):
        await r._volume.power_off()
        await asyncio.gather(r._volume.power_on(), r.set_volume(40))
    r, m = scenario(steps, on=True, volume=57)
    assert sum(p.get("on") is True for p in m.posts) == 1
    assert (r.volume, m.volume) == (40, 32)


def test_router_started_while_the_speakers_are_off():
    async def steps(r, m):
        assert r.volume == 37.5
    scenario(steps, on=False, volume=57)


def test_failed_power_off_changes_nothing():
    async def steps(r, m):
        m.status = 503
        await r._volume.power_off()
    r, m = scenario(steps, on=True, volume=57)
    assert r.volume == 71.25
