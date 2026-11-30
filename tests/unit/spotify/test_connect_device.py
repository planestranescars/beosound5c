"""Which Spotify Connect device is used (spotify_connect.py)."""

import asyncio

import pytest
from sources.spotify.spotify_connect import SpotifyConnect

OTHER = {"id": "other", "name": "Office PC", "is_active": True}
MINE = {"id": "mine", "name": "Study PC", "is_active": False}


def _connect(devices, **kw):
    c = SpotifyConnect(None, "Study PC", **kw)
    c.devices, c.sent = devices, []

    async def req(method, path, *, params=None, body=None):
        if path.endswith("/devices"):
            return 200, {"devices": c.devices}
        c.sent.append((path, (params or {}).get("device_id")))
        return 204, None
    c._req = req
    return c


def _run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize("action", ["play", "pause", "resume", "next", "previous"])
def test_strict_never_uses_another_device(action):
    c = _connect([OTHER], strict=True)
    assert _run(getattr(c, action)()) is False
    assert c.sent == []


def test_strict_finds_the_device_once_it_appears():
    c = _connect([OTHER], strict=True)
    assert _run(c.play()) is False
    c.devices = [OTHER, MINE]
    assert _run(c.next()) is True
    assert c.sent == [("/me/player/next", "mine")]


def test_not_strict_falls_back_as_before():
    c = _connect([OTHER])
    assert _run(c.play()) is True
    assert c.sent == [("/me/player/play", "other")]
