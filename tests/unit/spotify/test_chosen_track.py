"""The song chosen on the screen plays, though the service's list has moved on."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from sources.spotify.service import SpotifyService


def _service(*uris):
    s = SpotifyService.__new__(SpotifyService)
    s.playlists = [{"id": "liked-songs", "tracks": [{"uri": u} for u in uris]}]
    s.state = "playing"
    s._last_playlist_id = None
    s._play_playlist = AsyncMock()
    s._play_artist = AsyncMock()
    s._play_track = AsyncMock()
    return s


def _send(s, cmd="play_playlist", **data):
    asyncio.run(s.handle_command(cmd, {"playlist_id": "liked-songs", **data}))


@pytest.mark.parametrize("uris,index,expected", [
    (["a", "b", "c"], 1, 1),
    (["new1", "new2", "a", "b", "c"], 1, 3),     # two songs liked since
    (["b", "x", "a", "b", "c"], 2, 3),           # twice in it: the nearest
])
def test_plays_the_chosen_song(uris, index, expected):
    s = _service(*uris)
    _send(s, track_index=index, track_uri="b")
    assert s._play_playlist.await_args.args == ("liked-songs", expected)


def test_artist_run_starts_at_the_chosen_song():
    s = _service("new", "a", "b")
    _send(s, "play_artist", track_index=1, track_uri="b", artist_id="x")
    assert s._play_artist.await_args.args == ("liked-songs", "x", "", 2)


@pytest.mark.parametrize("cmd", ["play_playlist", "play_artist"])
def test_a_song_gone_from_the_list_plays_alone(cmd):
    s = _service("a", "c")
    _send(s, cmd, track_index=1, track_uri="b")
    assert s._play_track.await_args.args == ("b",)
    s._play_playlist.assert_not_awaited()
    s._play_artist.assert_not_awaited()


@pytest.mark.parametrize("index", [1, None])
def test_position_alone_still_works(index):
    s = _service("a", "b")
    _send(s, track_index=index)
    assert s._play_playlist.await_args.args == ("liked-songs", index)
