"""Power button standby can suspend the computer, and waking it wakes the BS5c."""

import asyncio
import sys
from unittest.mock import AsyncMock, MagicMock

import pytest

try:
    import hid  # noqa: F401
except ImportError:
    sys.modules["hid"] = MagicMock()

import input as beo_input


@pytest.fixture
def pc(monkeypatch):
    """A pretend computer: asleep[0] is the time it has spent suspended."""
    state = MagicMock(asleep=0.0, lit=False, sleeps=True, returncode=0)

    async def suspend(*args, **kwargs):
        assert args == ("systemctl", "suspend")
        state.suspended = True
        if state.sleeps and state.returncode == 0:
            state.asleep += 3600
        return MagicMock(returncode=state.returncode,
                         communicate=AsyncMock(return_value=(b"", b"refused")))
    state.suspended = False
    real_sleep = asyncio.sleep
    monkeypatch.setattr(beo_input.asyncio, "create_subprocess_exec", suspend)
    state.slept = []

    def sleep(seconds):
        state.slept.append(seconds)
        return real_sleep(0)
    monkeypatch.setattr(beo_input.asyncio, "sleep", sleep)
    monkeypatch.setattr(beo_input, "dev", MagicMock())
    state.sent = []
    monkeypatch.setattr(beo_input, "bs5_send",
                        lambda data: state.sent.append((data[0], sum(state.slept))))
    monkeypatch.setattr(beo_input, "state_byte1", 0x00)
    monkeypatch.setattr(beo_input._xrandr_pool, "submit", MagicMock())
    state.touch = AsyncMock()
    monkeypatch.setattr(beo_input, "_output_power", state.touch)
    monkeypatch.setattr(beo_input, "SUSPEND_DELAY", 0.02)
    monkeypatch.setattr(beo_input, "_time_asleep", lambda: state.asleep)
    monkeypatch.setattr(beo_input, "is_backlight_on", lambda: state.lit)
    monkeypatch.setattr(beo_input, "last_power_press_time", 0)
    return state


def test_suspends_then_switches_the_light_once(pc):
    asyncio.run(beo_input._suspend_computer())
    assert pc.suspended and not beo_input._resuming
    # A stuck screen needs the "off"; nothing before it is ready, and no click.
    assert [command for command, _ in pc.sent] == [0x00, 0x40]
    assert pc.sent[0][1] >= beo_input.RESUME_SCREEN_DELAY
    pc.touch.assert_awaited_once_with(beo_input.ROUTER_TOUCH)


def test_nothing_lights_the_screen_before_it_is_ready(monkeypatch):
    sent = []
    monkeypatch.setattr(beo_input, "bs5_send", sent.append)
    monkeypatch.setattr(beo_input, "_resuming", True)
    beo_input.bs5_send_cmd(0x41)
    assert sent == []
    monkeypatch.setattr(beo_input, "_resuming", False)
    beo_input.bs5_send_cmd(0x41)
    assert sent[-1] == bytes([0x41, 0x00])


def test_the_press_that_woke_the_computer_is_ignored(monkeypatch):
    toggle = MagicMock()
    monkeypatch.setattr(beo_input, "toggle_backlight", toggle)
    monkeypatch.setattr(beo_input, "_resuming", True)
    monkeypatch.setattr(beo_input, "power_button_state", 0)
    monkeypatch.setattr(beo_input, "last_power_press_time", 0)
    beo_input.parse_report([0, 0, 50, 0x80])
    beo_input.parse_report([0, 0, 50, 0])
    toggle.assert_not_called()


def test_waking_during_the_delay_calls_it_off(pc):
    pc.lit = True
    asyncio.run(beo_input._suspend_computer())
    assert not pc.suspended


@pytest.mark.parametrize("change", [{"returncode": 1}, {"sleeps": False}])
def test_no_wake_if_it_did_not_suspend(pc, change):
    for k, v in change.items():
        setattr(pc, k, v)
    asyncio.run(beo_input._suspend_computer())
    assert all(command == 0x00 for command, _ in pc.sent)
    assert not beo_input._resuming


@pytest.mark.parametrize("config,expected", [
    ({}, 0), ({"auto_standby": {"suspend_computer": True}}, 1)])
def test_only_when_configured(mock_config, config, expected):
    mock_config(config)
    loop = MagicMock()
    beo_input._suspend_after_standby(loop)
    assert loop.call_soon_threadsafe.call_count == expected
