"""The song page (song_page.py): works, recordings, keep and play."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from sources.spotify.service import SpotifyService   # first: it sets up imports
from sources.spotify.mots import TasteStore
from sources.spotify.song_page import parts_of, part_name, recordings, work_of


def run(coro):
    return asyncio.run(coro)


# ── Works in track titles ──

@pytest.mark.parametrize("title, want", [
    ("Symphony No. 5 in C Minor, Op. 67: I. Allegro con brio",
     "Symphony No. 5 in C Minor, Op. 67"),
    ("Stella Natalis: IV. Only Heavenly Music", "Stella Natalis"),
    ("Messiah, HWV 56: Part I: No. 1 Sinfonia", "Messiah, HWV 56"),
    ("Junior B", None),
    ("Song - Remastered 2011", None),
    ("Re: Stacks", None),          # too short to be a work
    ("", None),
    (None, None),
])
def test_work_of(title, want):
    assert work_of(title) == want


ALBUM = [
    {"uri": "spotify:track:a1aaaaaaaaaaaaaaaaaaaa", "title": "Stella Natalis: I. Stella Natalis"},
    {"uri": "spotify:track:a2a2a2a2a2a2a2a2a2a2", "title": "Stella Natalis: II. Lullay"},
    {"uri": "spotify:track:b1bbbbbbbbbbbbbbbbbbbb", "title": "Joy to the World"},
    {"uri": "spotify:track:a3aaaaaaaaaaaaaaaaaaaa", "title": "stella natalis: III. Wintertide"},
]


def test_parts_of_keeps_album_order_and_ignores_case():
    assert [p["uri"] for p in parts_of("Stella Natalis", ALBUM)] == [
        "spotify:track:a1aaaaaaaaaaaaaaaaaaaa", "spotify:track:a2a2a2a2a2a2a2a2a2a2", "spotify:track:a3aaaaaaaaaaaaaaaaaaaa"]
    assert parts_of(None, ALBUM) == []
    assert parts_of("Joy", ALBUM) == []   # "Joy to the World" has no colon


def test_part_name():
    assert part_name("Stella Natalis: II. Lullay", "Stella Natalis") == "II. Lullay"
    assert part_name("Joy to the World", "Stella Natalis") == "Joy to the World"


def _hit(name, album_id, year="1995", artists=("Ludwig van Beethoven", "Carlos Kleiber")):
    return {"name": name,
            "album": {"id": album_id, "name": f"Album {album_id}",
                      "release_date": f"{year}-01-01"},
            "artists": [{"name": a} for a in artists]}


def test_recordings_one_per_album_complete_first():
    work = "Symphony No. 5 in C Minor, Op. 67"
    hits = [_hit(f"{work}: I. Allegro", "X", "2005"),
            _hit(f"{work}: I. Allegro", "K"),
            _hit(f"{work}: II. Andante", "K"),
            _hit(f"{work}: III. Scherzo", "K"),
            _hit("Symphony No. 7: I. Poco sostenuto", "K"),   # another work
            _hit(f"{work}: IV. Allegro", "T", "2020"),
            None]
    recs = recordings(work, "Ludwig van Beethoven", hits, this_album_id="T")
    assert [r["album_id"] for r in recs] == ["T", "K", "X"]   # this one, then most parts
    assert recs[1]["parts"] == 3
    assert recs[1]["performers"] == ["Carlos Kleiber"]
    assert recs[0]["this"] and not recs[1]["this"]


# ── The service's part ──

@pytest.fixture
def svc(tmp_path, monkeypatch):
    monkeypatch.setenv("BS5C_CONFIG_DIR", str(tmp_path))
    s = SpotifyService.__new__(SpotifyService)
    s._mots_init()
    s._mots_ids = {"keepers_playlist": "K"}
    s._connect_mode = True
    s._connect_queue = ()
    s.state = "stopped"
    s._connect = MagicMock(blocked=False, add_items=AsyncMock(return_value=True),
                           play=AsyncMock(return_value=True))
    s.register = AsyncMock()
    s._start_polling = MagicMock()
    s._mots_leave = AsyncMock()
    s._artist_run = None
    return s


def _api(routes):
    async def req(method, path, params=None, body=None):
        return (200, routes[path]) if path in routes else (404, None)
    return AsyncMock(side_effect=req)


def test_song_info_finds_the_work_on_the_album(svc):
    track = {"uri": "spotify:track:a2a2a2a2a2a2a2a2a2a2", "name": "Stella Natalis: II. Lullay",
             "album": {"id": "ALB"}, "artists": [{"id": "KJ", "name": "Karl Jenkins"}]}
    items = [{"uri": t["uri"], "name": t["title"], "track_number": i + 1}
             for i, t in enumerate(ALBUM)]
    svc._connect._req = _api({
        "/tracks/a2a2a2a2a2a2a2a2a2a2": track,
        "/albums/ALBALBALBALBALB": {"id": "ALBALBALBALBALB", "name": "Stella Natalis",
                                   "release_date": "2024-11-01", "total_tracks": 4,
                                   "tracks": {"items": items, "next": None}},
    })
    track["album"]["id"] = "ALBALBALBALBALB"
    info = run(svc._song_command("song_info", {"uri": "spotify:track:a2a2a2a2a2a2a2a2a2a2"}))
    assert info["album"]["name"] == "Stella Natalis" and info["album"]["year"] == "2024"
    assert info["work"]["name"] == "Stella Natalis"
    assert [p["part"] for p in info["work"]["parts"]] == [
        "I. Stella Natalis", "II. Lullay", "III. Wintertide"]
    assert info["artists"] == [{"id": "KJ", "name": "Karl Jenkins"}]
    assert info["kept"] is False


def test_song_info_without_a_work(svc):
    track = {"uri": "spotify:track:j", "name": "Junior B",
             "album": {"id": "ALBALBALBALBALB"}, "artists": []}
    svc._connect._req = _api({
        "/tracks/jjjjjjjjjjjjjjjjjjjj": track,
        "/albums/ALBALBALBALBALB": {"name": "Junior B", "tracks": {"items": [], "next": None}},
    })
    info = run(svc._song_command("song_info", {"uri": "spotify:track:jjjjjjjjjjjjjjjjjjjj"}))
    assert info["work"] is None


def test_keep_adds_to_keepers_and_remembers(svc):
    uris = ["spotify:track:aaaaaaaaaaaaaaaaaaaa", "spotify:track:bbbbbbbbbbbbbbbbbbbb",
            "not a track"]
    assert run(svc._song_command("song_keep", {"uris": uris})) == {"kept": 2}
    svc._connect.add_items.assert_awaited_once_with("K", uris[:2])
    assert svc._taste.get(uris[0])["kept"] == 1


def test_keeping_by_hand_forgives_a_ban(tmp_path):
    store = TasteStore(str(tmp_path / "t.db"))
    store.vote("spotify:track:x", "early_skip", learning=True)
    store._db.execute("UPDATE tracks SET banned = 1")
    store.mark_kept("spotify:track:x")
    assert not store.blocked("spotify:track:x")
    assert store.get("spotify:track:x")["kept"] == 1


def test_play_album_from_a_track_leaves_mots(svc):
    out = run(svc._song_command("song_play", {
        "context_uri": "spotify:album:ALB", "uri": "spotify:track:aaaaaaaaaaaaaaaaaaaa"}))
    assert out == {"played": True}
    svc._mots_leave.assert_awaited_once()
    svc._connect.play.assert_awaited_once_with(
        context_uri="spotify:album:ALB", uris=None,
        expected_uri="spotify:track:aaaaaaaaaaaaaaaaaaaa")


def test_play_work_plays_its_parts_in_order(svc):
    svc._song_albums = {"ALBALBALBALBALB": ({"name": "x"}, ALBUM)}
    run(svc._song_command("song_play_work", {"album_id": "ALBALBALBALBALB",
                                             "work": "Stella Natalis"}))
    assert svc._connect.play.await_args.kwargs["uris"] == [
        "spotify:track:a1aaaaaaaaaaaaaaaaaaaa", "spotify:track:a2a2a2a2a2a2a2a2a2a2", "spotify:track:a3aaaaaaaaaaaaaaaaaaaa"]


def test_unknown_song_command(svc):
    assert run(svc._song_command("song_nope", {})) is None
