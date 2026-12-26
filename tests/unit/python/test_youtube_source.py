"""The YouTube source: following VacuumTube, and being stopped by others."""

from __future__ import annotations

import asyncio
import json
import sys
from unittest.mock import AsyncMock, MagicMock

import pytest

from sources.youtube import service as mod
from sources.youtube import youtube_app
from sources.youtube import youtube_thumbnail as th


def video(name="A", status="Playing", **over):
    return {"status": status, "track": f"/t/{name}", "title": name, "channel": "C",
            "art_file": "", "position_ms": 1000, "duration_ms": 200_000,
            "can_seek": True, **over}


class FakeApp:
    def __init__(self, now):
        self.now, self.sent, self.changed, self.obeys = now, [], asyncio.Event(), True
        self.tv = None      # None: no such screen; else whether the picture is there

    async def ask(self, cmd, **more):
        if self.tv is None:
            return {"ok": False, "on_tv": False}
        if cmd == "SendTo":
            self.tv = True
        return {"ok": True, "on_tv": self.tv}

    async def state(self):
        return dict(self.now) if self.now else None

    async def command(self, cmd, **more):
        self.sent.append((cmd, more) if more else cmd)
        if self.obeys and self.now and cmd in ("Play", "Pause"):
            self.now["status"] = "Playing" if cmd == "Play" else "Paused"
        if cmd == "BringBack":
            self.tv = False
        return self.now is not None


@pytest.fixture
def svc(monkeypatch):
    monkeypatch.setattr(mod, "cfg", lambda *a, default=None: default)   # not this PC's own
    monkeypatch.setattr(mod, "PAUSE_DEBOUNCE", 0)
    monkeypatch.setattr(mod.thumbnail, "video_id", AsyncMock(return_value=None))
    s = mod.YouTubeService()
    s.registered, s.shown = [], []

    async def register(state, navigate=False, auto_power=False):
        s.registered.append((state, navigate, auto_power))

    async def post(**kw):
        s.shown.append((kw["title"], kw["artist"], kw["state"], kw["reason"]))
    s.register, s.post_media_update = register, post
    return s


def run(svc, app, *steps):
    async def go():
        svc.app = app
        for step in steps:
            r = step()
            if asyncio.iscoroutine(r):
                await r
            await svc._follow()
            await asyncio.sleep(0)
    asyncio.run(go())


def test_waits_for_a_phone(svc):
    app = FakeApp(video(status="Stopped", title=""))
    run(svc, app, lambda: None, lambda: None)
    assert svc.registered == [("available", False, False)]
    assert svc.shown == []


def test_a_cast_takes_over(svc):
    app = FakeApp(video(status="Stopped"))
    run(svc, app, lambda: None, lambda: app.now.update(status="Playing"), lambda: None)
    assert svc.registered[1:] == [("playing", True, True)]   # PLAYING, speakers on, once
    assert svc.shown == [("A", "C", "playing", "track_change")]
    assert svc._action_ts > 0    # newer than any button pressed before


def test_next_video_is_shown_once(svc):
    app = FakeApp(video())
    run(svc, app, lambda: None, lambda: app.now.update(video("B")), lambda: None)
    assert [s[0] for s in svc.shown] == ["A", "B"]
    assert len(svc.registered) == 1


def test_pause_and_resume_stay_the_same_video(svc):
    app = FakeApp(video())
    run(svc, app, lambda: None, lambda: svc.handle_command("toggle", {}),
        lambda: svc.handle_command("toggle", {}))
    assert [r[0] for r in svc.registered] == ["playing", "paused", "playing"]
    assert [s[2:] for s in svc.shown] == [
        ("playing", "track_change"), ("paused", "update"), ("playing", "update")]
    assert svc.registered[-1] == ("playing", False, True)


def test_another_source_stops_it_for_good(svc):
    app = FakeApp(video())
    run(svc, app, lambda: None, lambda: svc.handle_command("stop", {}), lambda: None, lambda: None)
    assert app.sent == ["Pause"]
    assert [r[0] for r in svc.registered] == ["playing", "available"]
    assert svc.shown[-1][2] == "playing"     # it says nothing over the other source


def test_after_that_a_phone_can_start_it_again(svc):
    app = FakeApp(video())
    run(svc, app, lambda: None, lambda: svc.handle_command("stop", {}),
        lambda: app.now.update(status="Playing"))
    assert [r[0] for r in svc.registered] == ["playing", "available", "playing"]


def test_does_not_fight_when_the_app_ignores_a_stop(svc):
    app = FakeApp(video())
    app.obeys = False
    run(svc, app, lambda: None, lambda: svc.handle_command("stop", {}), lambda: None, lambda: None)
    assert [r[0] for r in svc.registered] == ["playing"]


def test_a_video_paused_before_we_came_is_left_alone(svc):
    run(svc, FakeApp(video(status="Paused")), lambda: None, lambda: None)
    assert svc.registered == [("available", False, False)] and svc.shown == []


def test_app_closed_and_back(svc):
    app = FakeApp(video())

    def close():
        app.now = None

    def back():
        app.now = video(status="Stopped")
    run(svc, app, lambda: None, close, lambda: None, back)
    assert [r[0] for r in svc.registered] == ["playing", "gone", "available"]


def test_source_button_plays_what_it_has_or_nothing(svc):
    app = FakeApp(video(status="Paused"))
    run(svc, app, lambda: svc.handle_activate({}))
    assert app.sent == ["Play"] and svc.registered[-1][0] == "playing"
    empty = FakeApp(video(status="Stopped", title=""))
    svc.app = empty
    asyncio.run(svc.handle_activate({}))
    assert empty.sent == []


def test_seek(svc):
    app = FakeApp(video())
    svc.app = app
    ask = lambda ms: asyncio.run(svc.handle_command("seek", {"position_ms": ms}))["seeked"]
    assert ask(90_000) and app.sent[-1] == ("SetPosition", {"track": "/t/A", "position_us": 90_000_000})
    assert ask(999_000) and app.sent[-1][1]["position_us"] == 200_000_000
    assert not ask("5") and not ask(True) and not ask(None)
    app.now["can_seek"] = False
    assert not ask(5)
    svc.app = FakeApp(None)
    assert not ask(5)


def test_position_is_the_apps_own(svc):
    svc.app, svc.state = FakeApp(video(position_ms=61_000)), "playing"
    body = lambda: json.loads(asyncio.run(svc._handle_position(None)).text)
    assert body() == {"supported": True, "position_ms": 61_000, "duration_ms": 200_000,
                      "state": "playing", "seekable": True}
    svc.app.now["duration_ms"] = None       # live
    assert body() == {"supported": False}
    svc.app, svc.state = FakeApp(video()), "available"
    assert body() == {"supported": False}


def test_better_thumbnail_arrives_later(svc, monkeypatch):
    monkeypatch.setattr(mod.thumbnail, "video_id", AsyncMock(return_value="abcdefghijk"))
    monkeypatch.setattr(mod.thumbnail, "picture", AsyncMock(return_value=(b"jpg", "image/jpeg")))
    app = FakeApp(video())

    async def go():
        svc.app = app
        await svc._follow()
        await asyncio.sleep(0.01)
    asyncio.run(go())
    assert [s[3] for s in svc.shown] == ["track_change", "update"]
    assert asyncio.run(svc._handle_artwork(None)).body == b"jpg"


@pytest.mark.parametrize("lines,expected", [
    ("abcdefghijk|200.0|A b!", "abcdefghijk"),
    ("xxxxxxxxxxx|150|A b\nabcdefghijk|201|a  B", "abcdefghijk"),
    ("abcdefghijk|200|Another", None),
    ("abcdefghijk|NA|A b", None),
    ("../../../etc|200|A b", None),
    ("", None)])
def test_thumbnail_needs_title_and_length(lines, expected):
    assert th.match(lines, "A b", 200) == expected


def test_app_picture_only_from_where_apps_keep_theirs(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "a.png").write_bytes(b"\x89PNGx")
    (tmp_path / "secret.png").write_bytes(b"\x89PNGx")
    (tmp_path / "app" / "text").write_bytes(b"hello")
    (tmp_path / "app" / "link.png").symlink_to(tmp_path / "secret.png")
    get = lambda p: th.app_picture(f"file://{tmp_path}/{p}")
    assert get("app/a.png") == (b"\x89PNGx", "image/png")
    assert get("secret.png") is None and get("app/../secret.png") is None
    assert get("app/link.png") is None and get("app/text") is None
    assert th.app_picture("http://x/app/a.png") is None and th.app_picture("") is None


HELPER = """
import json, sys
for line in sys.stdin:
    r = json.loads(line)
    props = {"PlaybackStatus": "Playing", "Position": 61500000, "CanSeek": True, "Metadata": {
        "mpris:trackid": "/t", "mpris:length": 200000000, "xesam:title": "T", "xesam:artist": ["C"]}}
    print(json.dumps({"event": "changed"}), flush=True)
    print(json.dumps({"id": r["id"], "ok": r["cmd"] != "Next", "props": props if r["cmd"] == "state" else None}), flush=True)
"""


def test_app_over_the_helper(monkeypatch):
    monkeypatch.setattr(youtube_app, "HELPER", [sys.executable, "-c", HELPER])

    async def go():
        a = youtube_app.App()
        try:
            return await a.state(), await a.command("Play"), await a.command("Next"), a.changed.is_set()
        finally:
            await a.close()
    now, play, nxt, changed = asyncio.run(go())
    assert (now["title"], now["channel"], now["position_ms"], now["duration_ms"]) == ("T", "C", 61_500, 200_000)
    assert (play, nxt, changed) == (True, False, True)


def test_no_helper_means_not_running(monkeypatch):
    monkeypatch.setattr(youtube_app, "HELPER", [sys.executable, "-c", "raise SystemExit(1)"])

    async def go():
        a = youtube_app.App()
        try:
            return await a.state()
        finally:
            await a.close()
    assert asyncio.run(go()) is None


def test_whole_picture_is_read_and_a_huge_one_is_not(monkeypatch):
    from aiohttp import ClientSession, web

    async def go(size):
        async def serve(request):
            resp = web.StreamResponse(headers={"Content-Type": "image/jpeg"})
            await resp.prepare(request)
            for _ in range(size // 1000):
                await resp.write(b"x" * 1000)
                await asyncio.sleep(0)
            return resp
        app = web.Application()
        app.router.add_get("/{tail:.*}", serve)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]

        class Local:
            def __init__(self, s):
                self.s = s

            def get(self, url, **kw):
                return self.s.get(f"http://127.0.0.1:{port}/", **kw)
        try:
            async with ClientSession() as s:
                return await th.picture(Local(s), "abcdefghijk")
        finally:
            await runner.cleanup()
    assert len(asyncio.run(go(200_000))[0]) == 200_000
    monkeypatch.setattr(th, "MAX_BYTES", 100_000)
    assert asyncio.run(go(200_000)) is None


def _window(svc, show):
    async def read():
        return {"show": show}
    return json.loads(asyncio.run(svc._handle_window(MagicMock(json=read))).text)["shown"]


def test_window_only_while_it_has_something_to_show(svc):
    svc.app, svc.state = FakeApp(video()), "available"
    assert not _window(svc, True) and svc.app.sent == []
    svc.state = "playing"
    assert _window(svc, True) and svc.app.sent == ["Show"]
    svc.state = "paused"
    assert _window(svc, True)
    assert not _window(svc, False) and svc.app.sent[-1] == "Hide"
    assert not _window(svc, False) and svc.app.sent.count("Hide") == 1


def test_window_goes_when_nobody_asks_any_more(svc, monkeypatch):
    monkeypatch.setattr(mod, "POLL", 0.01)
    monkeypatch.setattr(mod, "WINDOW_S", 0.05)
    app = FakeApp(video())

    async def go():
        svc.app, svc.state, svc._window = app, "playing", True
        svc._shown = svc._key(video())
        svc._window_asked = mod.time.monotonic()
        task = asyncio.create_task(svc._watch())
        await asyncio.sleep(0.02)
        early = "Hide" in app.sent
        await asyncio.sleep(0.15)
        task.cancel()
        return early
    assert asyncio.run(go()) is False
    assert app.sent == ["Hide"]


@pytest.fixture
def tv(svc, monkeypatch):
    svc._tv, svc.delays = "BeoVision", []

    async def delay(what):
        svc.delays.append(what)
    monkeypatch.setattr(svc._sound, "_run", delay)
    return svc


def test_picture_on_the_tv_and_the_sound_waits_for_it(tv):
    app = FakeApp(video())
    app.tv = False
    answers = []

    async def say(on):
        answers.append(await tv.handle_command("tv", {"on": on}))
    run(tv, app, lambda: None, tv._follow_tv, lambda: say(True), tv._follow_tv, tv._follow_tv)
    assert answers == [{"on_tv": True}]
    assert tv.delays == ["100"]                 # once, not at every look
    run(tv, app, lambda: app.now.update(video("B")), tv._follow_tv)
    assert tv.delays == ["100", "100"]          # a new video may be a new stream
    run(tv, app, lambda: say(False), tv._follow_tv, tv._follow_tv)
    assert tv.delays[2:] == ["off"]


def test_moved_by_hand_the_sound_follows_too(tv):
    app = FakeApp(video())
    app.tv = True
    run(tv, app, lambda: None, tv._follow_tv)
    app.tv = False
    run(tv, app, tv._follow_tv)
    assert tv.delays == ["100", "off"]


def test_no_tv(tv, svc):
    app = FakeApp(video())
    run(tv, app, lambda: None, tv._follow_tv)
    assert asyncio.run(tv.handle_command("tv", {"on": True}))["status"] == "error"
    assert tv.delays == []


@pytest.mark.parametrize("given, used", [(80, 80), (5000, 1000), (-5, 0), ("90", 0), (True, 0)])
def test_delay_is_a_sane_number(given, used):
    assert mod.TvSound(given).delay_ms == used


# ── Switching the TV on ──

@pytest.fixture
def waking(tv, monkeypatch):
    """A TV that was off: its screen goes and comes back while it wakes."""
    monkeypatch.setattr(mod, "TV_LOOK_S", 0.01)
    monkeypatch.setattr(mod, "TV_STEADY_S", 0.05)
    monkeypatch.setattr(mod, "TV_WAIT_S", 0.5)
    tv._tv_input.choose = AsyncMock(return_value=True)
    return tv


def test_the_picture_waits_for_the_tv_to_wake(waking):
    app, looks, sent_at = FakeApp(video()), [], []
    app.tv = False
    ask = app.ask

    async def flaky(cmd, **more):
        if cmd == "tv":
            looks.append(1)
            if 3 <= len(looks) <= 6:              # away for a moment
                return {"ok": False, "on_tv": False}
        if cmd == "SendTo":
            sent_at.append(len(looks))
        return await ask(cmd, **more)
    app.ask = flaky
    answers = []

    async def go():
        answers.append(await waking.handle_command("tv", {"on": True}))
    run(waking, app, go)
    assert answers == [{"on_tv": True}]
    assert len(sent_at) == 1 and sent_at[0] > 8


def test_a_screen_that_never_comes_back(waking):
    app = FakeApp(video())
    answers = []

    async def go():
        answers.append(await waking.handle_command("tv", {"on": True}))
    run(waking, app, go)
    assert answers[0]["status"] == "error" and not waking._tv_moving


@pytest.mark.parametrize("chosen", [False, None])   # there already; no answer
def test_nothing_to_wait_for(waking, chosen, monkeypatch):
    waking._tv_input.choose = AsyncMock(return_value=chosen)
    monkeypatch.setattr(waking, "_tv_steady", AsyncMock(side_effect=AssertionError))
    app = FakeApp(video())
    app.tv = False
    run(waking, app, lambda: waking._to_tv(True))
    assert app.tv is True


@pytest.mark.parametrize("primary, result, posts", [
    ("hdmi_6:tv@x", False, 0), ("hdmi_1:tv@x", True, 1), ("", True, 1)])
def test_choosing_the_input(primary, result, posts, monkeypatch):
    from aiohttp import ClientSession, web
    from sources.youtube.tv_input import TvInput
    got = []

    async def active(request):
        return web.json_response({"activeSources": {"primary": primary}})

    async def sources(request):
        return web.json_response({"sources": [["hdmi_1:tv@x", {}], ["hdmi_6:tv@x", {}]]})

    async def choose(request):
        got.append(await request.json())
        return web.Response()

    async def go():
        app = web.Application()
        app.router.add_get("/ActiveSources", active)
        app.router.add_post("/ActiveSources", choose)
        app.router.add_get("/Sources", sources)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        t = TvInput("127.0.0.1", "hdmi_6")
        t._url = f"http://127.0.0.1:{runner.addresses[0][1]}/"
        try:
            async with ClientSession() as session:
                answer = await t.choose(session)
                t._url = "http://127.0.0.1:1/"
                return answer, await t.choose(session)
        finally:
            await runner.cleanup()
    assert asyncio.run(go()) == (result, None)      # and no answer is None
    assert got == [{"activeSources": {"primary": "hdmi_6:tv@x"}}] * posts
