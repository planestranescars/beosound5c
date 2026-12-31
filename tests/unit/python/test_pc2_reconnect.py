"""The PC2 came back (after a suspend, say) with the speakers off."""
import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "services"))

import masterlink  # noqa: E402
from lib.volume_adapters.powerlink import PowerLinkVolume  # noqa: E402


@pytest.fixture
def pc2(monkeypatch):
    monkeypatch.setattr(masterlink.time, "sleep", lambda _s: None)
    dev = masterlink.PC2Device()
    dev._pl_data = None
    dev.running = True
    dev.send_message = lambda m: None
    dev.open = dev.init = dev.set_address_filter = lambda: None
    return dev


def test_speakers_count_as_off_after_a_reconnect(pc2):
    pc2.audio_on(30)
    assert pc2.mixer_state["speakers_on"] and pc2.mixer_state["local"]
    assert pc2._reconnect()
    assert not pc2.mixer_state["speakers_on"] and not pc2.mixer_state["local"]
    pc2.audio_on(30)
    assert pc2.mixer_state["speakers_on"] and not pc2.mixer_state["muted"]


@pytest.mark.parametrize("reply,on", [
    ({"speakers_on": False}, False), ({"speakers_on": True}, True), ({}, True)])
def test_volume_reply_tells_whether_the_speakers_are_on(reply, on):
    resp = MagicMock(status=200, json=AsyncMock(return_value=reply))
    cm = MagicMock(__aenter__=AsyncMock(return_value=resp),
                   __aexit__=AsyncMock(return_value=None))

    async def go():
        a = PowerLinkVolume("pc2", 70, 30, MagicMock(post=MagicMock(return_value=cm)))
        a._cached_on = True
        await a._apply_volume(40)
        return a.is_on_cached()
    assert asyncio.run(go()) is on
