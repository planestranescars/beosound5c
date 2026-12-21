"""screen_off with ``suspend`` (a remote's standby, from the router)
suspends the computer as the BS5 power button does; plain screen_off
(auto-standby, Home Assistant) doesn't."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "services"))

# `hid` only exists on the device; stub it so input.py imports anywhere.
sys.modules.setdefault("hid", type(sys)("hid"))

import input as beo_input  # noqa: E402  (services/input.py)


def _screen_off(lit=True, **extra):
    session = MagicMock()
    session.post = AsyncMock()
    with patch.object(beo_input, "set_backlight") as backlight, \
         patch.object(beo_input, "is_backlight_on", return_value=lit), \
         patch.object(beo_input, "get_http_session", AsyncMock(return_value=session)), \
         patch.object(beo_input, "_suspend_after_standby") as suspend:
        result = asyncio.run(beo_input.process_command({"command": "screen_off", **extra}))
    backlight.assert_called_once_with(False)
    assert result["screen"] == "off"
    return suspend


def test_standby_from_a_remote_suspends():
    assert _screen_off(suspend=True).call_count == 1


def test_plain_screen_off_does_not():
    assert _screen_off().call_count == 0


def test_standby_with_the_screen_lit_waits_as_usual():
    suspend = _screen_off(suspend=True, lit=True)
    assert suspend.call_args.args[1] == beo_input.SUSPEND_DELAY


def test_standby_with_the_screen_already_dark_suspends_sooner():
    # Nothing on screen changes, so a long wait just looks like a dead remote.
    suspend = _screen_off(suspend=True, lit=False)
    assert suspend.call_args.args[1] == beo_input.SUSPEND_DELAY_DARK
