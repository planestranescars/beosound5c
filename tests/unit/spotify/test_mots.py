"""More of the same: votes, the sin bin, modes (mots.py) and the service's
part (mots_mixin.py)."""

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock

import pytest

from sources.spotify import mots
from sources.spotify.mots import TasteStore, classify, outcome, score
from sources.spotify.service import SpotifyService

DAY = mots.DAY


# ── How a track ended ──

@pytest.mark.parametrize("pos, dur, want", [
    (200_000, 200_000, "played"),
    (186_000, 200_000, "played"),        # within the last 15 s
    (540_000, 600_000, "played"),        # 90 % of a long one
    (100_000, 200_000, "skip"),
    (20_000, 200_000, "early_skip"),
    (500, 200_000, None),                # a flick, not a vote
    (None, 200_000, None),
    (100_000, None, None),
])
def test_outcome(pos, dur, want):
    assert outcome(pos, dur) == want


def test_score_starts_undecided_and_moves_with_votes():
    assert score(0, 0) == 0.5
    assert score(3, 0) > 0.75
    assert score(0, 2) < mots.BENCH_SCORE
    assert score(1, 1) == 0.5


# ── Modes ──

PLAYLISTS = [
    {"id": "liked-songs", "uri": "spotify:collection:tracks",
     "tracks": [{"uri": "spotify:track:L"}]},
    {"id": "P1", "uri": "spotify:playlist:P1", "tracks": [{"uri": "spotify:track:A"}]},
    {"id": "P2", "uri": "spotify:playlist:P2", "tracks": []},
]
MOTS_URI = "spotify:playlist:M"


def _classify(context, track, seed="spotify:track:S"):
    return classify(context, track, mots_uri=MOTS_URI, seed_uri=seed,
                    playlists=PLAYLISTS, user_id="me")


def test_the_seed_is_the_users_own_choice():
    assert _classify(MOTS_URI, "spotify:track:S") == mots.SEED


def test_after_the_seed_is_mots():
    assert _classify(MOTS_URI, "spotify:track:X") == mots.MOTS


def test_a_playlists_own_song_and_autoplay_after_it():
    assert _classify("spotify:playlist:P1", "spotify:track:A") == mots.OWN
    assert _classify("spotify:playlist:P1", "spotify:track:X") == mots.AUTOPLAY


def test_liked_songs_by_its_user_context():
    assert _classify("spotify:user:me:collection", "spotify:track:L") == mots.OWN
    assert _classify("spotify:user:me:collection", "spotify:track:X") == mots.AUTOPLAY


def test_what_we_cant_place_is_other():
    assert _classify("spotify:album:Z", "spotify:track:X") == mots.OTHER
    assert _classify(None, "spotify:track:X") == mots.OTHER
    # A playlist we don't know the songs of: can't tell autoplay from its own
    assert _classify("spotify:playlist:P2", "spotify:track:X") == mots.OTHER


# ── The taste store ──

class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def store(tmp_path):
    clock = Clock()
    s = TasteStore(str(tmp_path / "taste.db"), clock=clock)
    s.clock = clock
    yield s
    s.close()


def test_played_through_in_mots_goes_into_keepers_once(store):
    assert store.vote("u", "played", learning=True)["keep"]
    assert not store.vote("u", "played", learning=True)["keep"]
    assert store.get("u")["plays"] == 2


def test_own_music_counts_but_never_keeps_or_benches(store):
    assert not store.vote("u", "played", learning=False)["keep"]
    for _ in range(4):
        assert not store.vote("u", "early_skip", learning=False)["benched"]
    assert store.get("u")["skips"] == 4 * mots.EARLY_SKIP_WEIGHT
    assert not store.blocked("u")


def test_one_skip_settles_nothing(store):
    assert not store.vote("u", "skip", learning=True)["benched"]
    assert not store.blocked("u")


def test_skipped_twice_is_benched_for_two_weeks_then_comes_back(store):
    store.vote("u", "skip", learning=True)
    assert store.vote("u", "skip", learning=True)["benched"]
    assert store.blocked("u")
    store.clock.now += 13 * DAY
    assert store.blocked("u")
    store.clock.now += 2 * DAY
    assert not store.blocked("u")


def test_skipped_again_after_its_return_benches_longer_then_bans(store):
    store.vote("u", "skip", learning=True)
    store.vote("u", "played", learning=True)      # in Keepers
    store.vote("u", "skip", learning=True)
    assert store.vote("u", "skip", learning=True)["benched"]   # 1 of 4
    assert store.get("u")["benched"] == 1

    store.clock.now += 15 * DAY
    assert store.vote("u", "skip", learning=True)["benched"]
    assert store.get("u")["benched"] == 2
    store.clock.now += 59 * DAY
    assert store.blocked("u")
    store.clock.now += 2 * DAY

    actions = store.vote("u", "skip", learning=True)
    assert actions["banned"] and actions["drop"]
    store.clock.now += 10_000 * DAY
    assert store.blocked("u")                    # for good
    assert not store.vote("u", "played", learning=True)["keep"]


def test_played_through_after_its_return_earns_its_way_back(store):
    store.vote("u", "skip", learning=True)
    store.vote("u", "skip", learning=True)       # benched
    store.clock.now += 15 * DAY
    for _ in range(3):
        store.vote("u", "played", learning=True)
    assert not store.vote("u", "skip", learning=True)["benched"]   # 3 of 6


def test_no_second_bench_while_benched(store):
    store.vote("u", "skip", learning=True)
    store.vote("u", "skip", learning=True)
    assert not store.vote("u", "skip", learning=True)["benched"]
    assert store.get("u")["benched"] == 1


def test_it_remembers_across_restarts(tmp_path):
    path = str(tmp_path / "taste.db")
    s = TasteStore(path)
    s.vote("u", "played", learning=True, title="Junior B", artist="Yello")
    s.close()
    s = TasteStore(path)
    assert s.get("u")["title"] == "Junior B" and s.get("u")["kept"] == 1
    s.close()


# ── The service ──

def _np(uri, pos, dur=200_000, playing=True, **more):
    return {"uri": uri, "title": uri[-1], "artist": "", "album": "", "artwork": "",
            "position_ms": pos, "duration_ms": dur, "is_playing": playing,
            "read_at": time.monotonic(), **more}


@pytest.fixture
def svc(tmp_path, monkeypatch):
    monkeypatch.setenv("BS5C_CONFIG_DIR", str(tmp_path))
    s = SpotifyService.__new__(SpotifyService)
    s._mots_init()
    s._mots_ids = {"mots_playlist": "M", "keepers_playlist": "K", "seed": "spotify:track:S"}
    s.playlists = PLAYLISTS
    s._user_id = "me"
    s._connect_mode = True
    s._connect_track_uri = None
    s._connect_reading = None
    s.state = "playing"
    s._connect = MagicMock(
        blocked=False,
        player_context=AsyncMock(return_value={"context_uri": MOTS_URI}),
        add_items=AsyncMock(return_value=True),
        remove_items=AsyncMock(return_value=True),
        replace_items=AsyncMock(return_value=True),
        play_from=AsyncMock(return_value=True),
        set_repeat=AsyncMock(return_value=True),
    )
    s._next = AsyncMock()
    s.register = AsyncMock()
    s._start_polling = MagicMock()
    s._connect_post = AsyncMock()
    s._artist_run = None
    s.tasks = []
    s._spawn = lambda coro, name=None: s.tasks.append(asyncio.ensure_future(coro))
    return s


async def _settle(s):
    while s.tasks:
        await s.tasks.pop(0)


async def _change(s, before, new):
    """Spotify reported ``before``, then moved on to ``new``."""
    if before:
        s._connect_track_uri = before["uri"]
        s._mots_note(before)
    s._connect_track_uri = new["uri"]
    await s._mots_track_changed(new)
    await _settle(s)


def test_a_mots_track_played_through_goes_into_keepers(svc):
    async def go():
        await _change(svc, None, _np("spotify:track:X", 0))
        assert svc._mots_label("spotify:track:X") == "mots"
        await _change(svc, _np("spotify:track:X", 199_000), _np("spotify:track:Y", 0))
    asyncio.run(go())
    svc._connect.add_items.assert_awaited_once_with("K", ["spotify:track:X"])
    assert svc._taste.get("spotify:track:X")["plays"] == 1


def test_the_seed_is_not_voted_on(svc):
    async def go():
        await _change(svc, None, _np("spotify:track:S", 0))
        await _change(svc, _np("spotify:track:S", 10_000), _np("spotify:track:X", 0))
    asyncio.run(go())
    assert svc._taste.get("spotify:track:S") is None


def test_previous_is_not_a_skip(svc):
    async def go():
        await _change(svc, None, _np("spotify:track:X", 0))
        svc._connect_track_uri = "spotify:track:X"
        svc._mots_no_vote_for("spotify:track:X")
        await _change(svc, _np("spotify:track:X", 60_000), _np("spotify:track:S", 0))
    asyncio.run(go())
    assert svc._taste.get("spotify:track:X") is None


def test_a_benched_track_is_skipped_in_mots(svc):
    svc._taste.vote("spotify:track:B", "skip", learning=True)
    svc._taste.vote("spotify:track:B", "skip", learning=True)

    async def go():
        await _change(svc, None, _np("spotify:track:B", 0))
    asyncio.run(go())
    svc._next.assert_awaited_once()


def test_a_benched_track_plays_from_the_users_own_playlist(svc):
    svc._taste.vote("spotify:track:A", "skip", learning=True)
    svc._taste.vote("spotify:track:A", "skip", learning=True)
    svc._connect.player_context.return_value = {"context_uri": "spotify:playlist:P1"}

    async def go():
        await _change(svc, None, _np("spotify:track:A", 0))
    asyncio.run(go())
    svc._next.assert_not_awaited()


def test_start_plays_on_from_where_the_song_is_with_repeat_off(svc):
    svc._connect.player_context.return_value = {"context_uri": "spotify:playlist:P1",
                                                "repeat_state": "context"}
    svc._connect_track_uri = "spotify:track:A"
    svc._connect_reading = _np("spotify:track:A", 42_000, playing=False)

    assert asyncio.run(svc._start_mots())
    svc._connect.replace_items.assert_awaited_once_with("M", ["spotify:track:A"])
    svc._connect.play_from.assert_awaited_once_with(MOTS_URI, position_ms=42_000)
    svc._connect.set_repeat.assert_awaited_with("off")
    assert svc._mots == {"seed": "spotify:track:A", "restore": {"repeat": "context"}}


def test_started_from_pause_it_shows_playing_at_once(svc):
    svc._connect_track_uri = "spotify:track:A"
    svc._connect_reading = _np("spotify:track:A", 42_000, playing=False)
    asyncio.run(svc._start_mots())
    assert svc._connect_reading["is_playing"] is True
    posted = svc._connect_post.await_args.args[0]
    assert posted["is_playing"] is True and posted["uri"] == "spotify:track:A"


def test_a_dropped_connection_filling_the_new_playlist_is_tried_again(svc):
    svc.auth = MagicMock(granted_scope="playlist-modify-private playlist-modify-public")
    svc._connect.create_playlist = AsyncMock(return_value="N")
    svc._connect.delete_playlist = AsyncMock(return_value=True)
    svc._connect.add_items = AsyncMock(side_effect=[False, True])
    svc._connect_track_uri = "spotify:track:A"
    asyncio.run(svc._start_mots())
    svc._connect.play_from.assert_awaited_once_with("spotify:playlist:N", position_ms=0)


def test_with_the_scope_to_delete_each_start_gets_a_new_playlist(svc):
    svc.auth = MagicMock(granted_scope="playlist-modify-private playlist-modify-public")
    svc._connect.create_playlist = AsyncMock(return_value="N")
    svc._connect.delete_playlist = AsyncMock(return_value=True)
    svc._connect_track_uri = "spotify:track:A"

    async def go():
        assert await svc._start_mots()
        await _settle(svc)
    asyncio.run(go())
    svc._connect.add_items.assert_awaited_once_with("N", ["spotify:track:A"])
    svc._connect.delete_playlist.assert_awaited_once_with("M")
    svc._connect.replace_items.assert_not_awaited()
    svc._connect.play_from.assert_awaited_once_with("spotify:playlist:N", position_ms=0)
    assert svc._mots_uri == "spotify:playlist:N"


def test_without_it_the_one_playlist_is_reused(svc):
    svc.auth = MagicMock(granted_scope="playlist-modify-private")
    svc._connect.create_playlist = AsyncMock(return_value="N")
    svc._connect_track_uri = "spotify:track:A"
    asyncio.run(svc._start_mots())
    svc._connect.create_playlist.assert_not_awaited()
    svc._connect.replace_items.assert_awaited_once_with("M", ["spotify:track:A"])


def test_choosing_own_music_leaves_mots_and_puts_repeat_back(svc):
    svc._mots = {"seed": "spotify:track:S", "restore": {"repeat": "context"}}

    async def go():
        await svc._mots_leave()
        await _settle(svc)
    asyncio.run(go())
    assert svc._mots is None
    svc._connect.set_repeat.assert_awaited_with("context")


def test_music_started_elsewhere_ends_mots(svc):
    svc._mots = {"seed": "spotify:track:S", "restore": None}
    svc._connect.player_context.return_value = {"context_uri": "spotify:playlist:P1"}

    async def go():
        await _change(svc, None, _np("spotify:track:A", 0))
    asyncio.run(go())
    assert svc._mots is None
    assert svc._mots_label("spotify:track:A") == ""


def test_without_init_nothing_of_mots_happens():
    s = SpotifyService.__new__(SpotifyService)
    s._spawn = MagicMock()
    asyncio.run(s._mots_track_changed({"uri": "spotify:track:X"}))
    s._mots_note({"uri": "spotify:track:X"})
    s._spawn.assert_not_called()
    assert s._mots_label("spotify:track:X") == ""
