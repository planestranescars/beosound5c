"""Artist mode: playback kept to one artist, with random top-ups after their
songs in the playlist run out. Connect calls are faked; nothing is played."""

import asyncio
import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SPOTIFY_DIR = ROOT / "services" / "sources" / "spotify"
for p in (str(ROOT / "services"), str(SPOTIFY_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

service = importlib.import_module("service")
SpotifyService = service.SpotifyService
_is_by_artist = service._is_by_artist


def track(uri, name, artist_id, artist_name, pid=None):
    return {"uri": uri, "name": name, "artist": artist_name,
            "artists": [{"id": artist_id, "name": artist_name}] if artist_id else [{"id": None, "name": artist_name}]}


class FakeConnect:
    is_local = False

    def __init__(self, queued=(), catalogue=()):
        self._queued = list(queued)
        self._catalogue = list(catalogue)
        self.added = []
        self.played = []

    async def queue(self):
        return ("spotify:track:now", list(self._queued))

    async def search_tracks(self, query, limit=10, offset=0):
        page = self._catalogue[offset:offset + limit]
        return [{"uri": u, "artist_ids": aid} for u, aid in page]

    async def add_to_queue(self, uri):
        self.added.append(uri)
        return True

    async def play(self, context_uri=None, uris=None, offset=None,
                   expected_uri=None):
        self.played.append({"context_uri": context_uri, "uris": uris, "offset": offset})
        return True


@pytest.fixture(autouse=True)
def no_side_effects(monkeypatch):
    """Playing would write the real last-played file, broadcast to the UI and
    start polling. None of that matters to these tests, so stub it out."""
    async def noop(self, *a, **k):
        return None
    monkeypatch.setattr(SpotifyService, "_save_last_played", lambda self: None)
    monkeypatch.setattr(SpotifyService, "register", noop)
    monkeypatch.setattr(SpotifyService, "post_media_update", noop)
    monkeypatch.setattr(SpotifyService, "_start_polling", lambda self: None)


def make_service(connect=None, playlists=None):
    svc = SpotifyService.__new__(SpotifyService)
    svc._connect = connect
    svc._connect_mode = connect is not None
    svc.playlists = playlists or []
    svc.state = "stopped"
    svc.now_playing = None
    svc._last_play_time = 0
    svc._last_playlist_id = None
    svc._last_track_uri = None
    svc._track_gen = 0
    svc._connect_track_uri = None
    svc._connect_queue = ()
    svc._connect_skip_gen = 0
    svc._canvas = type("NoCanvas", (), {"get_cached": lambda self, u: None,
                                        "configured": False})()
    return svc


PLAYLIST = {"id": "pl1", "tracks": [
    track("spotify:track:a1", "A one", "ART_A", "Alpha"),
    track("spotify:track:b1", "B one", "ART_B", "Beta"),
    track("spotify:track:a2", "A two", "ART_A", "Alpha"),
    track("spotify:track:a3", "A three", "ART_A", "Alpha"),
]}


def test_matches_by_artist_id_then_name():
    t = track("u", "x", "ART_A", "Alpha")
    assert _is_by_artist(t, "ART_A", "Alpha")
    assert not _is_by_artist(t, "ART_B", "Beta")
    # No id on the card: fall back to the first-named artist's name
    assert _is_by_artist(t, None, "Alpha")
    assert not _is_by_artist(t, None, "Beta")


def test_play_artist_sends_only_their_songs_from_the_chosen_one():
    connect = FakeConnect()
    svc = make_service(connect, [PLAYLIST])
    asyncio.run(svc._play_artist("pl1", "ART_A", "Alpha", track_index=2))
    assert connect.played == [{"context_uri": None,
                               "uris": ["spotify:track:a1", "spotify:track:a2", "spotify:track:a3"],
                               "offset": 1}]
    assert svc._artist_run["artist_id"] == "ART_A"


def test_playing_a_single_track_ends_the_artist_run(monkeypatch):
    connect = FakeConnect()
    svc = make_service(connect, [PLAYLIST])
    asyncio.run(svc._play_artist("pl1", "ART_A", "Alpha", track_index=0))
    assert svc._artist_run is not None

    async def noop(*a, **k):
        return None
    monkeypatch.setattr(svc, "register", noop)
    monkeypatch.setattr(svc, "_start_polling", lambda: None)
    asyncio.run(svc._play_track("spotify:track:b1"))
    assert svc._artist_run is None


def test_outside_connect_mode_plays_the_playlist_as_before(monkeypatch):
    svc = make_service(None, [PLAYLIST])
    calls = []

    async def fake_play_playlist(playlist_id, track_index=None, action_ts=None, artist=None):
        calls.append((playlist_id, track_index, artist))
    monkeypatch.setattr(svc, "_play_playlist", fake_play_playlist)
    asyncio.run(svc._play_artist("pl1", "ART_A", "Alpha", track_index=2))
    assert calls == [("pl1", 2, None)]


def test_song_not_by_the_artist_falls_back(monkeypatch):
    connect = FakeConnect()
    svc = make_service(connect, [PLAYLIST])
    calls = []

    async def fake_play_playlist(playlist_id, track_index=None, action_ts=None, artist=None):
        calls.append((track_index, artist))
    monkeypatch.setattr(svc, "_play_playlist", fake_play_playlist)
    asyncio.run(svc._play_artist("pl1", "ART_A", "Alpha", track_index=1))  # B one
    assert calls == [(1, None)]
    assert connect.played == []


def test_top_up_adds_a_random_unplayed_track_when_queue_is_empty(monkeypatch):
    catalogue = [("spotify:track:x1", ["ART_A"]), ("spotify:track:x2", ["ART_A"]),
                 ("spotify:track:other", ["ART_B"])]
    connect = FakeConnect(queued=[], catalogue=catalogue)
    svc = make_service(connect, [PLAYLIST])
    asyncio.run(svc._play_artist("pl1", "ART_A", "Alpha", track_index=0))
    svc._artist_run["played"].add("spotify:track:x1")
    picks = []
    monkeypatch.setattr(service.random, "choice", lambda seq: (picks.append(list(seq)), seq[0])[1])
    asyncio.run(svc._artist_top_up("spotify:track:a3"))
    assert connect.added == ["spotify:track:x2"]          # x1 already played
    assert picks[0] == ["spotify:track:x2"]               # other artist excluded
    assert "spotify:track:a3" in svc._artist_run["played"]


def test_top_up_does_nothing_while_spotify_has_tracks_lined_up():
    connect = FakeConnect(queued=[{"uri": "spotify:track:a2"}],
                          catalogue=[("spotify:track:x1", ["ART_A"])])
    svc = make_service(connect, [PLAYLIST])
    asyncio.run(svc._play_artist("pl1", "ART_A", "Alpha", track_index=0))
    asyncio.run(svc._artist_top_up("spotify:track:a1"))
    assert connect.added == []


def test_top_up_is_inert_without_a_run():
    connect = FakeConnect(queued=[], catalogue=[("spotify:track:x1", ["ART_A"])])
    svc = make_service(connect, [PLAYLIST])
    asyncio.run(svc._artist_top_up("spotify:track:a1"))
    assert connect.added == []


def test_catalogue_keeps_only_the_artist_and_is_cached():
    connect = FakeConnect(catalogue=[("spotify:track:x1", ["ART_A"]),
                                     ("spotify:track:y1", ["ART_B"])])
    svc = make_service(connect, [PLAYLIST])
    run = {"artist_id": "ART_A", "artist_name": "Alpha", "played": set(), "catalogue": None}
    got = asyncio.run(svc._artist_catalogue(run))
    assert got == ["spotify:track:x1"]
    connect._catalogue = []          # a second call must not search again
    assert asyncio.run(svc._artist_catalogue(run)) == ["spotify:track:x1"]
