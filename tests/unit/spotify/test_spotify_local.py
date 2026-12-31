"""Controlling the Spotify app on this computer (spotify_local.py)."""

import asyncio
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sources.spotify import spotify_local as mod

# Stands in for mpris_helper.py: same protocol, no D-Bus.
HELPER = """
import json, sys
print(json.dumps({"event": "changed"}), flush=True)
for line in sys.stdin:
    r = json.loads(line)
    if r["cmd"] == "state":
        out = {"ok": True, "props": PROPS}
    else:
        out = {"ok": r["cmd"] != "Previous"}
    print(json.dumps({"id": r["id"], **out}), flush=True)
"""
PLAYING = {"PlaybackStatus": "Playing", "Position": 61_500_000, "Metadata": {
    "mpris:trackid": "/com/spotify/track/abc", "mpris:length": 534_400_000,
    "xesam:title": "Blade Runner Blues", "xesam:artist": ["Vangelis", "X"],
    "xesam:album": "Blade Runner", "mpris:artUrl": "https://i/x"},
    "uri": "spotify:track:abc"}


@pytest.fixture
def local(monkeypatch):
    def make(props=PLAYING, helper=HELPER):
        monkeypatch.setattr(mod, "HELPER", [sys.executable, "-c",
                                            helper.replace("PROPS", repr(props))])
        c = mod.SpotifyLocal(None)
        c._req = AsyncMock(return_value=(429, None))   # Spotify refuses everything
        return c
    return make


def run(c, *calls):
    async def go():
        try:
            return [await getattr(c, name)() for name in calls]
        finally:
            await c.close()
    return asyncio.run(go())


def test_reads_the_app_without_the_web_api(local):
    c = local()
    np, = run(c, "currently_playing")
    assert (np["uri"], np["title"], np["artist"]) == (
        "spotify:track:abc", "Blade Runner Blues", "Vangelis, X")
    assert (np["is_playing"], np["position_ms"], np["duration_ms"]) == (True, 61_500, 534_400)
    c._req.assert_not_awaited()


def test_commands_go_to_the_app(local):
    c = local()
    assert run(c, "next", "pause", "resume", "previous") == [True, True, True, False]
    c._req.assert_not_awaited()


def _play_test_client(local, track, monkeypatch, *, timeout=mod.PLAY_CONFIRM_TIMEOUT):
    c = local()
    c._proc = SimpleNamespace(returncode=None, kill=lambda: None)
    c.resolve_device_id = AsyncMock(return_value="device")
    c._req = AsyncMock(return_value=(204, None))
    c.currently_playing = AsyncMock(return_value=track)
    c.resume = AsyncMock(return_value=True)
    monkeypatch.setattr(mod, "PLAY_CONFIRM_TIMEOUT", timeout)
    return c


def test_play_resumes_requested_track_if_connect_leaves_it_paused(local, monkeypatch):
    paused = {**PLAYING, "is_playing": False}
    c = _play_test_client(local, paused, monkeypatch)

    async def go():
        return await c.play(uris=["spotify:track:abc"],
                            expected_uri="spotify:track:abc")
    assert asyncio.run(go())
    c.resume.assert_awaited_once()


def test_play_does_not_resume_a_different_paused_track(local, monkeypatch):
    paused = {**PLAYING, "uri": "spotify:track:old", "is_playing": False}
    c = _play_test_client(local, paused, monkeypatch, timeout=0.01)

    async def go():
        return await c.play(uris=["spotify:track:abc"],
                            expected_uri="spotify:track:abc")
    assert asyncio.run(go())
    c.resume.assert_not_awaited()


def test_play_does_not_resume_requested_track_if_already_playing(local, monkeypatch):
    c = _play_test_client(local, {**PLAYING, "is_playing": True}, monkeypatch)

    async def go():
        return await c.play(uris=["spotify:track:abc"],
                            expected_uri="spotify:track:abc")
    assert asyncio.run(go())
    c.resume.assert_not_awaited()


@pytest.mark.parametrize("props", [
    None, {"PlaybackStatus": "Stopped", "Metadata": PLAYING["Metadata"]},
    {"PlaybackStatus": "Playing", "Metadata": {}}])
def test_app_closed_or_empty_is_nothing_playing(local, props):
    assert run(local(props), "currently_playing") == [None]


def test_changes_are_announced(local):
    c = local()

    async def go():
        await c.start()
        await asyncio.wait_for(c.changed.wait(), 2)
        await c.close()
    asyncio.run(go())


def test_without_a_working_helper_the_web_api_is_used(local):
    c = local(helper="raise SystemExit(1)")
    c.resolve_device_id = AsyncMock(return_value="dev")
    c._req.return_value = (204, None)
    assert run(c, "currently_playing", "next") == [None, True]
    assert c._req.await_count == 2 and not c.is_local


def test_silent_helper_does_not_hang(local, monkeypatch):
    monkeypatch.setattr(mod, "REPLY_TIMEOUT", 0.1)
    c = local(helper="import time; time.sleep(60)")
    c._req.return_value = (204, None)
    assert run(c, "currently_playing") == [None]


def test_is_this_computer(monkeypatch):
    monkeypatch.setattr(mod.socket, "gethostname", lambda: "Study PC")
    assert mod.is_this_computer("study pc ")
    assert not mod.is_this_computer("Kitchen") and not mod.is_this_computer("")


def test_track_uri():
    assert mod.track_uri("/com/spotify/track/x") == "spotify:track:x"
    assert mod.track_uri("spotify:track:x") == "spotify:track:x"


def test_seek_names_the_track_it_is_meant_for(local):
    c = local(helper="""
import json, sys
for line in sys.stdin:
    r = json.loads(line)
    ok = r["cmd"] == "state" or (r["cmd"], r["track"], r["position_us"]) == ("SetPosition", "abc", 90000000)
    print(json.dumps({"id": r["id"], "ok": ok, "props": PROPS}), flush=True)
""")

    async def go():
        try:
            return [await c.seek(90_000, "spotify:track:abc"), await c.seek(90_000, "spotify:track:x")]
        finally:
            await c.close()
    assert asyncio.run(go()) == [True, False]
    c._req.assert_not_awaited()


def test_seek_without_the_app_asks_the_web_api(local):
    c = local(helper="raise SystemExit(1)")
    c.resolve_device_id = AsyncMock(return_value="dev")
    c._req.return_value = (204, None)

    async def go():
        try:
            return await c.seek(90_000, "spotify:track:abc")
        finally:
            await c.close()
    assert asyncio.run(go())
    c._req.assert_awaited_once_with("PUT", "/me/player/seek",
                                    params={"position_ms": "90000", "device_id": "dev"})
