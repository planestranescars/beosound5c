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


def _wakeable(monkeypatch, wakes=True):
    """MINE is inactive; transferring to it makes it active (if wakes)."""
    from sources.spotify import spotify_connect as mod
    monkeypatch.setattr(mod, "WAKE_POLL", 0)
    monkeypatch.setattr(mod, "WAKE_TIMEOUT", 0.01)
    c = _connect([OTHER, dict(MINE)], strict=True)
    plain = c._req

    async def req(method, path, *, params=None, body=None):
        if path == "/me/player" and method == "PUT":
            c.sent.append((path, body["device_ids"][0]))
            if wakes:
                c.devices[1]["is_active"] = True
            return 204, None
        return await plain(method, path, params=params, body=body)
    c._req = req
    return c


def test_play_wakes_an_inactive_device_first(monkeypatch):
    c = _wakeable(monkeypatch)
    assert _run(c.play(uris=["spotify:track:x"])) is True
    assert c.sent == [("/me/player", "mine"), ("/me/player/play", "mine")]


def test_play_still_asks_if_the_device_does_not_wake(monkeypatch):
    c = _wakeable(monkeypatch, wakes=False)
    assert _run(c.play(uris=["spotify:track:x"])) is True
    assert c.sent == [("/me/player", "mine"), ("/me/player/play", "mine")]


def test_play_on_an_active_device_does_not_transfer():
    c = _connect([dict(MINE, is_active=True)], strict=True)
    assert _run(c.play()) is True
    assert c.sent == [("/me/player/play", "mine")]


def _offset_sent(**play):
    c = _connect([dict(MINE, is_active=True)], strict=True)
    bodies = []
    plain = c._req

    async def req(method, path, *, params=None, body=None):
        bodies.append(body)
        return await plain(method, path, params=params, body=body)
    c._req = req
    assert _run(c.play(**play)) is True
    return bodies[-1]["offset"]


def test_context_track_is_named_by_uri():
    assert _offset_sent(context_uri="spotify:user:u:collection", offset=1143,
                        expected_uri="spotify:track:x") == {"uri": "spotify:track:x"}


def test_context_position_without_a_uri():
    assert _offset_sent(context_uri="spotify:playlist:p", offset=3) == {"position": 3}


def test_track_list_keeps_its_position():
    assert _offset_sent(uris=["spotify:track:x", "spotify:track:y"], offset=1,
                        expected_uri="spotify:track:y") == {"position": 1}
