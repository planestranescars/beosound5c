"""Decisions of the Ubuntu PC Spotify video overlay (tools/pc/spotify-overlay.py)."""

import importlib.util
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[3] / "tools" / "pc" / "spotify-overlay.py"
_spec = importlib.util.spec_from_file_location("spotify_overlay", _PATH)
ov = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ov)

ON = {"active_source": "spotify", "active_view": "menu/playing"}


def test_wanted_on_playing_with_video():
    assert ov.wanted(ON, "Playing", True)


@pytest.mark.parametrize("router,playback,video", [
    (None, "Playing", True),
    ({**ON, "active_view": "menu/scenes"}, "Playing", True),
    ({**ON, "active_source": "radio"}, "Playing", True),
    (ON, "Paused", True),
    (ON, None, True),
    (ON, "Playing", False),
])
def test_not_wanted(router, playback, video):
    assert not ov.wanted(router, playback, video)


@pytest.mark.parametrize("want,fullscreen,can_press,expected", [
    (False, True, True, "hide"),
    (True, True, False, "show"),
    (True, False, True, "press"),
    (True, False, False, "wait"),
])
def test_action(want, fullscreen, can_press, expected):
    assert ov.action(want, fullscreen, can_press) == expected


def test_presses_are_spaced_and_limited():
    p, now = ov.Presses(), 0.0
    for _ in range(ov.MAX_PRESSES):
        assert p.allowed(now)
        p.pressed(now)
        assert not p.allowed(now + 1)
        now += ov.PRESS_COOLDOWN_S
    assert not p.allowed(now)
    p.reset()
    assert p.allowed(now)


def test_scans_soon_after_a_change_then_rarely():
    t = ov.ScanTimer(0)
    times = [n / 4 for n in range(0, 100) if t.ready(n / 4)]
    assert times[:4] == [0.75, 1.5, 3.0, 6.0]
    assert times[4] == 6.0 + ov.RESCAN_S


class _Node:
    def __init__(self, role, name="", kids=()):
        self.role, self.name, self.kids = role, name, list(kids)
    def get_role_name(self): return self.role
    def get_name(self): return self.name
    def get_child_count(self): return len(self.kids)
    def get_child_at_index(self, i): return self.kids[i]
    def do_action(self, _i): self.pressed = True; return True


class _Atspi:
    def __init__(self, *apps): self.desk = _Node("desktop", kids=apps)
    def set_timeout(self, *_): pass
    def get_desktop(self, _i): return self.desk


def test_video_song_offers_full_screen():
    enter = _Node("toggle button", ov.ENTER_FULLSCREEN)
    b = ov.Buttons(_Atspi(_Node("application", "code"), _Node("application", "Chromium", [
        _Node("frame", kids=[_Node("button", ov.SWITCH_TO_AUDIO), enter])])))
    assert b.scan() == (True, False)
    assert b.press_enter() and enter.pressed


def test_audio_song_is_never_pressed():
    b = ov.Buttons(_Atspi(_Node("application", "Chromium",
                                [_Node("toggle button", ov.ENTER_FULLSCREEN)])))
    assert b.scan() == (False, False)
    assert not b.press_enter()


def test_spotify_not_readable():
    assert ov.Buttons(_Atspi(_Node("application", "code"))).scan() is None
