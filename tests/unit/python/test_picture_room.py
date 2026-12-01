"""POST /router/picture: the PLAYING view has room for another program's picture."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock

import pytest

import router as router_module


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
