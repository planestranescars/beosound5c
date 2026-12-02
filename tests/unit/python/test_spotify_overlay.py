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


class _FakeOverlay(ov.Overlay):
    """Overlay.tick() with the outside world replaced."""

    def __init__(self, monkeypatch, looks):
        self.now, self.calls, self.looks = 100.0, [], list(looks)
        self.parts, self.place = [], (8, 44, 1008, 567)
        self._picture = self._reading = None
        self._buttons = type("B", (), {"place": lambda _s: self.place, "shape": ov.WIDE})()
        self._shapes, self._shown_at = [], None
        self.snapshots = []
        self._videos = ov.Videos("/nonexistent/videos.json")
        self.playback = "Playing"
        monkeypatch.setattr(ov.time, "monotonic", lambda: self.now)
        self._glib = self
        self._scan_timer, self._presses = ov.ScanTimer(self.now), ov.Presses()
        self._track = self._last = self._placed_at = self._video_track = None
        self._wanted_at = None
        self.track = "t"
        self._announced, self._announced_at = "", 0.0
        self._video = self._fullscreen = False

    def timeout_add(self, _ms, _fn):
        self.calls.append("press")

    def _mpris(self):
        return self.playback, self.track

    def _router(self):
        return ON

    def _kiosk(self, method, part=None):
        self.calls.append(method)
        self.parts.append(part)
        return True

    def _snapshot_shape(self):
        return self.snapshots.pop(0) if self.snapshots else None

    def _look(self):
        self._video, self._fullscreen = (
            self.looks.pop(0) if len(self.looks) > 1 else self.looks[0])
        self._video_track = self.track if self._video else None

    def run(self, seconds):
        for _ in range(int(seconds / 0.25)):
            self.now += 0.25
            self.tick()
        return [c for c in self.calls if c != "Hide"]


def test_already_full_screen_is_placed_before_showing(monkeypatch):
    assert _FakeOverlay(monkeypatch, [(True, True)]).run(5) == ["Prepare", "Show"]


def test_full_screen_lost_by_moving_is_pressed_again(monkeypatch):
    o = _FakeOverlay(monkeypatch, [(True, True), (True, False), (True, True)])
    assert o.run(8) == ["Prepare", "Prepare", "press", "Show"]


def test_hidden_while_placing_is_hidden_again(monkeypatch):
    o = _FakeOverlay(monkeypatch, [(True, True)])
    for _ in range(20):
        if "Prepare" in o.calls:
            break
        o.run(0.25)
    o.calls.clear()
    o.playback = "Paused"
    o.run(1)
    assert o.calls == ["Hide"]
    o.playback = "Playing"
    o.calls.clear()
    assert o.run(5) == ["Prepare", "Show"]


def test_tells_the_playing_view_which_track_has_spotifys_video(monkeypatch):
    sent = []

    class Reply:
        def close(self): pass
    monkeypatch.setattr(ov.urllib.request, "urlopen",
                        lambda r, timeout: sent.append(ov.json.loads(r.data)["data"]["track"]) or Reply())
    o = ov.Overlay.__new__(ov.Overlay)
    o._announced, o._announced_at, o._video_track = "", 0.0, None
    o._announce(1.0)
    assert sent == []
    o._video_track = "/com/spotify/track/abc"
    o._announce(2.0)
    o._announce(3.0)
    o._announce(2.0 + ov.ANNOUNCE_S)     # for a kiosk that has just started
    o._video_track = None
    o._announce(20.0)
    assert sent == ["abc", "abc", ""]


def _found(view="cinema"):
    return {**ON, "display": {"playing_view": view}}


def _cinema(room):
    return {**_found(), "picture_room": room}


def test_framed_in_cinema_while_there_is_room(monkeypatch):
    o = _FakeOverlay(monkeypatch, [(True, True)])
    o._router = lambda: router
    router = _cinema(False)
    assert o.run(5) == []
    router = _cinema(True)
    assert o.run(5) == ["Prepare", "ShowPart"]
    router = _cinema(False)                  # the menu
    o.calls.clear()
    o.run(0.5)
    assert o.calls == ["Hide"]
    router = _cinema(True)
    assert o.run(5)[-1] == "ShowPart"


def test_looks_for_a_video_before_there_is_room(monkeypatch):
    """So that YouTube's isn't shown first."""
    o = _FakeOverlay(monkeypatch, [(True, True)])
    o._router = lambda: _cinema(False)
    o.run(3)
    assert o._video


def test_other_layouts_have_the_whole_window(monkeypatch):
    o = _FakeOverlay(monkeypatch, [(True, True)])
    o._router = lambda: router
    router = {**_found(view="edge"), "picture_room": False}
    assert o.run(5) == ["Prepare", "Show"]
    router = _cinema(True)                   # chosen meanwhile
    o.calls.clear()
    assert o.run(1) == ["ShowPart"]
    o.calls.clear()
    assert o.run(5) == []                    # and no more


def test_older_extension_or_router(monkeypatch):
    o = _FakeOverlay(monkeypatch, [(True, True)])
    o._router = lambda: _found()     # says nothing of room
    real = o._kiosk
    o._kiosk = lambda method, part=None: real(method, part) and method != "ShowPart"
    assert o.run(8) == ["Prepare", "ShowPart", "Show"]


def test_the_pictures_own_place_is_framed(monkeypatch):
    o = _FakeOverlay(monkeypatch, [(True, True)])
    o._router = lambda: _cinema(True)
    o.run(8)
    assert (o.calls[-1], o.parts[-1]) == ("ShowPart", (8, 44, 1008, 567))
    o.place = (10, 8, 1004, 672)             # another shape of video
    o.run(16)
    assert (o.calls[-1], o.parts[-1]) == ("ShowPart", (10, 8, 1004, 672))
    n = len(o.calls)
    o.run(60)
    assert len(o.calls) == n


def test_waits_for_the_place_but_not_for_ever(monkeypatch):
    o = _FakeOverlay(monkeypatch, [(True, True)])
    o._router = lambda: _cinema(True)
    o.place = None
    assert o.run(8) == []
    assert o.run(6) == ["Prepare", "Show"]


@pytest.mark.parametrize("extents,expected", [
    # 4:3, as read from Spotify on 1024 x 768: it is larger than its box
    ([(10, -48, 1004, 752), (10, -48, 1004, 752), (8, 8, 1008, 672), (0, 0, 1024, 768)], (10, 8, 1004, 672)),
    ([(8, 44, 1008, 567), (8, 8, 1008, 672), (0, 0, 1024, 768)], (8, 44, 1008, 567)),
    ([(8, 8, 100, 60), (0, 0, 1024, 768)], None),
    ([(8, 800, 1008, 567), (0, 0, 1024, 768)], None)])
def test_visible(extents, expected):
    assert ov.visible(extents) == expected


def test_finds_the_video_on_show_among_others():
    class Node(_Node):
        def __init__(self, role, rect, kids=(), name=""):
            super().__init__(role, name, kids)
            self.rect, self.up = rect, None
            for k in self.kids:
                k.up = self
        def get_component_iface(self): return self
        def get_extents(self, _t):
            return type("E", (), dict(zip(("x", "y", "width", "height"), self.rect)))
        def get_parent(self): return self.up
    small = Node("video", (700, 600, 200, 120))
    big = Node("video", (10, -48, 1004, 752))
    box = Node("section", (8, 8, 1008, 672), [big])
    app = Node("application", (0, 0, 0, 0), [Node("frame", (0, 0, 1024, 768), [
        small, box, Node("button", (0, 0, 9, 9), name=ov.SWITCH_TO_AUDIO)])], "Chromium")
    atspi = _Atspi(app)
    atspi.CoordType = type("C", (), {"WINDOW": 1})
    b = ov.Buttons(atspi)
    assert b.scan() == (True, False) and b.place() == (10, 8, 1004, 672)
    big.rect, box.rect = (8, 8, 1008, 752), (8, 8, 1008, 752)     # a wide one, at rest
    assert b.place() == (8, 100, 1008, 567)


# All as read from Spotify, in a window of 1024 x 768 and of 1920 x 1080
@pytest.mark.parametrize("video,width,expected", [
    ((8, 8, 1008, 752), 1024, (8, 100, 1008, 567)),        # wide, resting
    ((8, -48, 1008, 752), 1024, (8, 44, 1008, 567)),       # wide, with the controls
    ((10, 8, 1004, 752), 1024, (10, 8, 1004, 752)),        # 4:3
    ((14, 8, 1892, 1064), 1920, (14, 8, 1892, 1064)),      # wide, in a wide window
])
def test_picture_within_the_video(video, width, expected):
    assert ov.picture(video, width) == expected


def test_not_measured_while_it_slides(monkeypatch):
    o = _FakeOverlay(monkeypatch, [(True, True)])
    o._router = lambda: _cinema(True)
    slide = iter([(8, 44 + 4 * n, 1008, 567) for n in range(14)] + [(8, 100, 1008, 567)] * 9999)
    o._buttons = type("B", (), {"place": lambda _s: next(slide)})()
    o.run(12)
    assert [p for p in o.parts if p] == [(8, 100, 1008, 567)]


def test_follows_when_the_controls_come_and_go(monkeypatch):
    o = _FakeOverlay(monkeypatch, [(True, True)])
    o._router = lambda: _cinema(True)
    o.place = (8, 100, 1008, 567)
    o.run(8)
    o.place = (8, 44, 1008, 567)
    o.run(0.75)
    o.place = (8, 100, 1008, 567)
    o.run(0.75)
    assert [p[1] for p in o.parts if p] == [100, 44, 100]


def test_spotifys_video_comes_without_waiting_for_youtube(monkeypatch):
    o = _FakeOverlay(monkeypatch, [(True, True)])
    o._router = lambda: _cinema(True)
    assert o.run(3) == ["Prepare", "ShowPart"]


def test_patience_counts_from_when_it_is_wanted(monkeypatch):
    """Not from the start of a song that began long ago."""
    o = _FakeOverlay(monkeypatch, [(True, True)])
    o._router = lambda: router
    router = {**ON, "active_view": "menu/scenes", "display": {"playing_view": "cinema"}}
    o.run(60)
    router, o.place = _cinema(True), None
    o.calls.clear()
    assert o.run(8) == []
    o.place = (8, 100, 1008, 567)
    assert o.run(4) == ["Prepare", "ShowPart"]


@pytest.mark.parametrize("view", ["cinema", "edge"])
def test_a_skip_to_a_song_without_video_does_not_flash(monkeypatch, view):
    o = _FakeOverlay(monkeypatch, [(True, True)])
    o._router = lambda: {**_cinema(True), "display": {"playing_view": view}}
    o.run(8)
    o.calls.clear()
    o.place, o.looks, o.track = (0, 96, 1024, 576), [(False, False)], "u"
    o.run(5)
    assert o.calls == ["Hide"]


def test_nor_when_skipped_before_it_was_shown(monkeypatch):
    o = _FakeOverlay(monkeypatch, [(True, True)])
    o._router = lambda: router
    router = _cinema(False)
    o.run(5)
    o.calls.clear()
    router, o.looks, o.track = _cinema(True), [(False, False)], "u"
    assert o.run(5) == []


def _frame(bar_top, bar_bottom, text_rows=0, scene=180, width=1024, height=768):
    """A snapshot of the frame: bars, a picture, and the circle (transparent)."""
    rows = []
    for y in range(height):
        if y >= ov.FRAME_HEIGHT:
            px = (0, 0, 0, 0)
        elif y < text_rows:
            px = None
        elif y < bar_top or y >= ov.FRAME_HEIGHT - bar_bottom:
            px = (8 + y % 10, 8 + y % 10, 8 + y % 10, 255)
        else:
            px = (scene, scene - 10, scene - 20, 255)
        row = bytearray()
        for x in range(width):
            p = px or ((245, 245, 245, 255) if x % 40 < 6 else (8, 8, 8, 255))
            row += bytes(p)
        rows.append(bytes(row))
    return b"".join(rows), width, height, width * 4, 4


def test_the_shape_seen_in_a_snapshot():
    # As seen: A Thousand Kisses Deep, its title over the top bar
    assert ov.shape_seen(*_frame(73, 72, text_rows=11)) == 2.39
    assert ov.shape_seen(*_frame(73, 0)) == 2.39       # the controls over the bottom
    assert ov.shape_seen(*_frame(36, 36)) == 2.0
    assert ov.shape_seen(*_frame(0, 0)) is None         # no bars
    assert ov.shape_seen(*_frame(73, 72, scene=30)) is None    # a dark scene
    assert ov.shape_seen(*_frame(20, 20)) is None       # no film's shape


@pytest.mark.parametrize("video,expected", [
    ((8, 8, 1008, 752), (8, 173, 1008, 422)),
    ((8, -48, 1008, 752), (8, 117, 1008, 422)),       # with the controls
])
def test_a_films_picture_within_the_video(video, expected):
    assert ov.picture(video, 1024, 2.39) == expected


def test_two_snapshots_alike_settle_the_shape(monkeypatch):
    o = _FakeOverlay(monkeypatch, [(True, True)])
    o._router = lambda: _cinema(True)
    o.snapshots = [None, 2.39, 2.0, 2.39]
    o.run(20)
    assert o._buttons.shape == 2.39 and o._shapes == [None, 2.39, 2.0, 2.39]
    o.track = "u"
    o.run(1)
    assert o._buttons.shape == ov.WIDE


def test_a_small_video_is_not_framed():
    class B(ov.Buttons):
        def __init__(self, extents):
            self.shape, self._videos, self._e = ov.WIDE, [0, 1], extents
        def _extents(self, node):
            return self._e[node]
    assert B([(362, 29, 300, 672), (0, 0, 1024, 768)]).place() is None
    assert B([(8, 8, 1008, 752), (0, 0, 1024, 768)]).place() == (8, 100, 1008, 567)


def test_songs_with_a_video_are_kept(tmp_path):
    path = str(tmp_path / "videos.json")
    v = ov.Videos(path)
    v.add("/com/spotify/track/abc")
    v.add("/com/spotify/track/abc")
    v.add("/com/spotify/ad/xyz")              # not a song
    v.add(None)
    assert "abc" in ov.Videos(path) and "xyz" not in ov.Videos(path)
    import json
    assert json.load(open(path)) == {"tracks": ["abc"]}


def test_a_song_is_learnt_when_its_video_is_seen(monkeypatch, tmp_path):
    o = _FakeOverlay(monkeypatch, [(True, True)])
    o._videos = ov.Videos(str(tmp_path / "v.json"))
    o.track = "/com/spotify/track/t1"
    o.run(3)
    assert "t1" in o._videos
