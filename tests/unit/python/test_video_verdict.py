"""POST /router/video and what /router/status says about the music video."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock

import pytest

import router as router_module


def _post(monkeypatch, body):
    fake = MagicMock(video_verdict={})
    monkeypatch.setattr(router_module, "router_instance", fake)

    async def read():
        if isinstance(body, Exception):
            raise body
        return body
    r = asyncio.run(router_module.handle_video_verdict(MagicMock(json=read)))
    return r.status, fake.video_verdict


def test_kept(monkeypatch):
    assert _post(monkeypatch, {"track": "abc", "exact": True, "x": 1}) == (
        200, {"track": "abc", "exact": True})


@pytest.mark.parametrize("body", [
    {}, [], None, ValueError(), {"track": "abc"}, {"track": 1, "exact": True},
    {"track": "abc", "exact": "yes"}])
def test_nonsense(monkeypatch, body):
    assert _post(monkeypatch, body) == (400, {})


def test_status():
    r = router_module.EventRouter()
    assert r.music_video_status() == {"url": False, "pending": False}
    r.media._state = {"artist": "A ", "title": "T", "music_video_url": ""}
    r._music_video_pending_key = "A||T"
    assert r.music_video_status()["pending"]
    r._music_video_pending_key = "B||U"          # an earlier song's
    assert not r.music_video_status()["pending"]
    r.media._state["music_video_url"] = "http://v"
    r.video_verdict = {"track": "abc", "exact": False}
    assert r.music_video_status() == {
        "url": True, "pending": False, "track": "abc", "exact": False}


@pytest.mark.parametrize("body,status,room", [
    ({"room": True}, 200, True), ({"room": False}, 200, False),
    ({"room": "yes"}, 200, False), ({}, 400, False), (ValueError(), 400, False)])
def test_room_for_a_picture(monkeypatch, body, status, room):
    fake = MagicMock(_picture_room_at=float("-inf"))
    monkeypatch.setattr(router_module, "router_instance", fake)

    async def read():
        if isinstance(body, Exception):
            raise body
        return body
    r = asyncio.run(router_module.handle_picture_room(MagicMock(json=read)))
    assert r.status == status and (fake._picture_room_at > 0) is room


def test_room_is_forgotten(monkeypatch):
    r = router_module.EventRouter()
    clock = [1000.0]
    monkeypatch.setattr(router_module.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(router_module, "router_instance", r)
    said = lambda: __import__("json").loads(
        asyncio.run(router_module.handle_status(None)).text)["picture_room"]
    assert said() is False
    r._picture_room_at = 1000.0
    assert said() is True
    clock[0] += router_module.PICTURE_ROOM_S + 1
    assert said() is False
