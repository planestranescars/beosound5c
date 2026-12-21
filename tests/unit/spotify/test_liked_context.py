"""Connect context URIs (service.py). Spotify answers 204 to
spotify:collection:tracks and then ignores it, so Liked Songs needs the
spotify:user:<id>:collection form."""

from sources.spotify.service import SpotifyService

uri = SpotifyService._playlist_context_uri


def test_liked_songs_uses_the_users_collection():
    assert uri("liked-songs", "119106774") == "spotify:user:119106774:collection"


def test_playlist_unchanged():
    assert uri("37i9dQZF1F5p3rmiWPIYgZ", "u") == "spotify:playlist:37i9dQZF1F5p3rmiWPIYgZ"


def test_no_playlist():
    assert uri(None, "u") is None
