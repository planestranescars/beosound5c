"""Auto-standby respects active playback and fires at the configured timeout."""

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

SERVICES_DIR = Path(__file__).resolve().parents[3] / "services"
sys.path.insert(0, str(SERVICES_DIR))

import router as router_mod  # noqa: E402
from lib.source_registry import Source  # noqa: E402
from test_router import make_router  # noqa: E402


async def run_loop_once(source_state=None, source_player="local", player_active=False):
    """Run one idle check; return the router with its actions mocked."""
    router = make_router()
    if source_state:
        source = Source("spotify", set())
        source._state = source_state
        source.player = source_player
        router.registry._sources["spotify"] = source
        router.registry._active_id = "spotify"
    router._is_player_active = AsyncMock(return_value=player_active)
    router._player_stop = AsyncMock()
    router._screen_off = AsyncMock()
    router._volume = AsyncMock()
    router._last_activity = router_mod.time.monotonic() - 34 * 60

    real_sleep = asyncio.sleep
    with patch.object(router_mod, "cfg", return_value=30), \
            patch.object(router_mod.asyncio, "sleep",
                         AsyncMock(side_effect=[None, asyncio.CancelledError])):
        with pytest.raises(asyncio.CancelledError):
            await router._auto_standby_loop()
    await real_sleep(0.01)
    return router


@pytest.mark.parametrize("state,player,player_active,expect_off", [
    ("playing", "local", False, False),
    ("paused", "local", False, True),
    ("available", "local", False, True),
    (None, "local", False, True),
    (None, "local", True, False),
    ("playing", "remote", False, True),
    ("playing", "remote", True, False),
])
def test_auto_standby_respects_playback(state, player, player_active, expect_off):
    router = asyncio.run(run_loop_once(state, player, player_active))
    expected_calls = int(expect_off)
    assert router._volume.power_off.await_count == expected_calls
    assert router._screen_off.await_count == expected_calls
    assert router._player_stop.await_count == expected_calls
    assert router._standby_dispatched is expect_off
    if expect_off:
        # Auto-standby never suspends the computer: only a standby asked for
        router._screen_off.assert_awaited_once_with()


def test_source_that_is_not_active_does_not_count():
    router = make_router()
    source = Source("spotify", set())
    source._state = "playing"
    router.registry._sources["spotify"] = source
    assert router._is_local_source_playing() is False


def test_wait_is_time_left_until_timeout():
    router = make_router()
    assert router._standby_wait(1800, 0) == router.STANDBY_RECHECK_S
    assert router._standby_wait(1800, 1790) == 10


def test_wait_is_the_recheck_interval_once_expired():
    router = make_router()
    assert router._standby_wait(1800, 1800) == router.STANDBY_RECHECK_S
    assert router._standby_wait(1800, 5000) == router.STANDBY_RECHECK_S


def _run_loop(router, *, playing, sleeps_before_stop):
    """Run auto-standby against a fake clock; return the standby time."""
    clock = [1000.0]
    router._last_activity = clock[0]
    fired = []
    calls = [0]

    async def fake_sleep(seconds):
        calls[0] += 1
        if calls[0] > sleeps_before_stop:
            raise asyncio.CancelledError
        clock[0] += seconds

    def fake_spawn(coro, name=None):
        if name == "auto_standby_screen_off":
            fired.append(clock[0] - 1000.0)
        coro.close()

    router._is_player_active = AsyncMock(side_effect=playing)
    router._spawn = fake_spawn
    router._volume = None

    with patch.object(router_mod, "cfg", side_effect=lambda *k, default=None: 30), \
            patch.object(router_mod.time, "monotonic", side_effect=lambda: clock[0]), \
            patch.object(router_mod.asyncio, "sleep", fake_sleep):
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(router._auto_standby_loop())
    return fired


def test_standby_fires_exactly_at_timeout():
    router = make_router()
    fired = _run_loop(router, playing=[False] * 30, sleeps_before_stop=30)
    assert fired == [1800]


def test_timeout_runs_from_when_playback_stops():
    router = make_router()
    # 40 minutes of music, nothing touched, then silence
    fired = _run_loop(router, playing=[True] * 40 + [False] * 35, sleeps_before_stop=75)
    assert fired == [40 * 60 + 1800]
