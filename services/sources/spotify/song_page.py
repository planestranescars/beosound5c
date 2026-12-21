"""The song page: what you can do with the song that plays.

On PLAYING, the laser past the top of the menu opens a page about the song
(web/js/song-page.js). It lists: more of the same, the album, the work (for
classical music), the artist, and keep. This module answers its questions
with the Spotify Web API and plays what it picks.

Pure helpers first (no network), then SongPageMixin for the service.
"""

import logging
import re

import mots

log = logging.getLogger("beo-source-spotify")

# A work's parts share the text before the first ": ".
# "Symphony No. 5 in C Minor, Op. 67: I. Allegro con brio"
# "Stella Natalis: IV. Only Heavenly Music"
_WORK_SEP = ": "
MIN_PARTS = 2              # one track with a colon isn't a work
ALBUM_PAGES = 10           # 50 tracks a page: box sets go up to 500
RECORDING_PAGES = 3        # search pages (10 results each) for other recordings
MAX_ARTIST_ALBUMS = 40     # Spotify gives 10 at a time (since 2026)


def work_of(title):
    """The work a track title names, or None. Only a candidate: the album
    must have MIN_PARTS tracks with the same start (``parts_of``)."""
    if not title or _WORK_SEP not in title:
        return None
    work = title.split(_WORK_SEP, 1)[0].strip()
    return work if len(work) >= 3 else None


def _starts_work(title, work):
    return (title or "").lower().startswith(work.lower() + _WORK_SEP.strip())


def parts_of(work, tracks):
    """The tracks of ``tracks`` (album order) that are parts of ``work``."""
    if not work:
        return []
    return [t for t in tracks if _starts_work(t.get("title"), work)]


def part_name(title, work):
    """'IV. Only Heavenly Music' from 'Stella Natalis: IV. Only Heavenly Music'."""
    if work and _starts_work(title, work):
        return title[len(work) + 1:].strip()
    return title


def year_of(album):
    return (album.get("release_date") or "")[:4]


def performers(artists, composer):
    """Everyone on a track but the composer: who plays it."""
    return [a.get("name", "") for a in artists or []
            if a.get("name") and a.get("name") != composer]


def recordings(work, composer, results, this_album_id=None):
    """Group track search results into recordings of ``work``: one per album,
    most parts first, so complete recordings come before excerpts."""
    found = {}
    for t in results:
        if not t or not _starts_work(t.get("name"), work):
            continue
        album = t.get("album") or {}
        aid = album.get("id")
        if not aid:
            continue
        images = album.get("images") or []
        rec = found.setdefault(aid, {
            "album_id": aid,
            "album": album.get("name", ""),
            "artwork": images[0]["url"] if images else "",
            "year": year_of(album),
            "performers": performers(t.get("artists"), composer)[:3],
            "parts": 0,
            "this": aid == this_album_id,
        })
        rec["parts"] += 1
    return sorted(found.values(), key=lambda r: (not r["this"], -r["parts"], r["year"]))


def _track(t, number=None):
    return {
        "uri": t.get("uri", ""),
        "title": t.get("name", ""),
        "number": number if number is not None else t.get("track_number"),
        "disc": t.get("disc_number", 1),
        "duration_ms": t.get("duration_ms"),
    }


def _album(a):
    images = a.get("images") or []
    return {
        "id": a.get("id", ""),
        "uri": a.get("uri", ""),
        "name": a.get("name", ""),
        "year": year_of(a),
        "total": a.get("total_tracks"),
        "artist": ", ".join(x.get("name", "") for x in a.get("artists") or []),
        "artwork": images[0]["url"] if images else "",
    }


_ID = re.compile(r"^[A-Za-z0-9]{10,40}$")


def _id(value, kind):
    """The id in ``spotify:<kind>:<id>`` or a bare id; None if it's neither."""
    value = (value or "").strip()
    prefix = f"spotify:{kind}:"
    if value.startswith(prefix):
        value = value[len(prefix):]
    return value if _ID.match(value) else None


class SongPageMixin:
    """Commands for the song page. Needs the Web API client (``_connect``)."""

    _song_albums = None   # album id -> (album, tracks), a small cache
    # Asked by the song menu on every new song: not user actions
    query_commands = frozenset({"song_info", "song_album", "song_artist", "song_recordings"})

    async def _song_get(self, path, **params):
        status, data = await self._connect._req("GET", path, params=params or None)
        if status != 200 or not data:
            log.info("Song page: %s answered %s", path, status)
            return None
        return data

    async def _song_album_tracks(self, album_id):
        """``(album, tracks)`` for an album, all of its tracks in order."""
        if self._song_albums is None:
            self._song_albums = {}
        if album_id in self._song_albums:
            return self._song_albums[album_id]
        album = await self._song_get(f"/albums/{album_id}")
        if not album:
            return None, []
        page = album.get("tracks") or {}
        items = list(page.get("items") or [])
        offset, pages = len(items), 1
        while page.get("next") and pages < ALBUM_PAGES:
            page = await self._song_get(f"/albums/{album_id}/tracks",
                                        limit="50", offset=str(offset)) or {}
            more = page.get("items") or []
            if not more:
                break
            items += more
            offset += len(more)
            pages += 1
        tracks = [_track(t) for t in items if t]
        result = (_album(album), tracks)
        if len(self._song_albums) > 20:
            self._song_albums.pop(next(iter(self._song_albums)))
        self._song_albums[album_id] = result
        return result

    async def _song_info(self, uri):
        tid = _id(uri, "track")
        if not tid:
            return {"status": "error", "message": "no track"}
        t = await self._song_get(f"/tracks/{tid}")
        if not t:
            return {"status": "error", "message": "Spotify didn't answer"}
        album_id = (t.get("album") or {}).get("id")
        album, tracks = await self._song_album_tracks(album_id) if album_id else (None, [])
        artists = [{"id": a.get("id"), "name": a.get("name")}
                   for a in t.get("artists") or [] if a.get("id")]
        work = None
        name = work_of(t.get("name"))
        parts = parts_of(name, tracks)
        if name and len(parts) >= MIN_PARTS:
            work = {
                "name": name,
                "composer": artists[0]["name"] if artists else "",
                "parts": [{**p, "part": part_name(p["title"], name)} for p in parts],
                "duration_ms": sum(p.get("duration_ms") or 0 for p in parts),
            }
        row = self._taste.get(t.get("uri")) if getattr(self, "_taste", None) else None
        return {
            "track": {"uri": t.get("uri"), "title": t.get("name"),
                      "duration_ms": t.get("duration_ms")},
            "artists": artists,
            "album": album,
            "album_tracks": len(tracks),
            "work": work,
            "kept": bool(row and row.get("kept")),
            "mots": getattr(self, "_mots_mode", None) in (mots.SEED, mots.MOTS),
        }

    async def _song_artist(self, artist_id):
        aid = _id(artist_id, "artist")
        if not aid:
            return {"status": "error", "message": "no artist"}
        albums, offset = [], 0
        while len(albums) < MAX_ARTIST_ALBUMS:
            data = await self._song_get(f"/artists/{aid}/albums",
                                        include_groups="album,compilation",
                                        limit="10", offset=str(offset))
            items = (data or {}).get("items") or []
            albums += [_album(a) for a in items if a]
            if not data or not data.get("next"):
                break
            offset += len(items)
        # The same album comes in several editions: show each name once.
        seen, unique = set(), []
        for a in albums:
            key = a["name"].lower()
            if key not in seen:
                seen.add(key)
                unique.append(a)
        return {"albums": unique[:MAX_ARTIST_ALBUMS]}

    async def _song_recordings(self, work, composer, album_id=None):
        if not work:
            return {"recordings": []}
        q = f'track:"{work}"' + (f' artist:"{composer}"' if composer else "")
        results = []
        for page in range(RECORDING_PAGES):
            data = await self._song_get("/search", q=q, type="track", limit="10",
                                        offset=str(page * 10))
            items = ((data or {}).get("tracks") or {}).get("items") or []
            results += items
            if len(items) < 10:
                break
        return {"recordings": recordings(work, composer, results, album_id)}

    async def _song_keep(self, uris):
        uris = [u for u in uris or [] if _id(u, "track")]
        if not uris:
            return {"kept": 0}
        pid = None
        for fresh in (False, True):
            pid = await self._mots_playlist('keepers_playlist', mots.KEEPERS_PLAYLIST_NAME,
                                            mots.KEEPERS_PLAYLIST_DESCRIPTION, fresh)
            if not pid:
                break
            ok = True
            for i in range(0, len(uris), 100):
                ok = ok and await self._connect.add_items(pid, uris[i:i + 100])
            if ok:
                if getattr(self, "_taste", None):
                    for u in uris:
                        self._taste.mark_kept(u)
                log.info("Song page: kept %d track(s)", len(uris))
                return {"kept": len(uris)}
            if self._connect.blocked:
                break
        return {"status": "error", "message": "couldn't add to Keepers", "kept": 0}

    async def _song_play(self, *, context_uri=None, uri=None, uris=None, action_ts=None):
        """Play an album (from ``uri``), or a list of tracks (a whole work)."""
        uris = [u for u in uris or [] if _id(u, "track")]
        if not context_uri and not uris:
            return {"status": "error", "message": "nothing to play"}
        log.info("Song page: play %s", context_uri or f"{len(uris)} track(s)")
        self._artist_run = None
        await self._mots_leave()
        self.state = "playing"
        await self.register("playing", auto_power=True)
        self._start_polling()
        if self._connect_mode:
            self._connect_queue = ()
            ok = await self._connect.play(context_uri=context_uri, uris=uris or None,
                                          expected_uri=uri if context_uri else None)
        else:
            first = uri or (uris[0] if uris else context_uri)
            ok = await self.player_play(uri=self._spotify_uri_to_url(first), action_ts=action_ts)
        if not ok:
            log.error("Song page: the player didn't start — reverting")
            await self._revert_failed_play()
        return {"played": bool(ok)}

    async def _song_play_work(self, album_id, work, action_ts=None):
        """All parts of ``work`` on the album ``album_id``, in order."""
        aid = _id(album_id, "album")
        if not aid or not work:
            return {"status": "error", "message": "no work"}
        _, tracks = await self._song_album_tracks(aid)
        parts = parts_of(work, tracks)
        if not parts:
            return {"status": "error", "message": "no parts found"}
        return await self._song_play(uris=[p["uri"] for p in parts], action_ts=action_ts)

    async def _song_command(self, cmd, data):
        """Answer a ``song_*`` command; None if it isn't one."""
        if not self._connect:
            return {"status": "error", "message": "needs the Spotify Web API"}
        action_ts = data.get("_action_ts")
        if cmd == "song_info":
            uri = data.get("uri") or getattr(self, "_connect_track_uri", None) \
                or getattr(self, "_last_track_uri", None)
            return await self._song_info(uri)
        if cmd == "song_album":
            aid = _id(data.get("id"), "album")
            if not aid:
                return {"status": "error", "message": "no album"}
            album, tracks = await self._song_album_tracks(aid)
            return {"album": album, "tracks": tracks}
        if cmd == "song_artist":
            return await self._song_artist(data.get("id"))
        if cmd == "song_recordings":
            return await self._song_recordings(data.get("work"), data.get("composer"),
                                               data.get("album_id"))
        if cmd == "song_keep":
            return await self._song_keep(data.get("uris"))
        if cmd == "song_play":
            return await self._song_play(context_uri=data.get("context_uri"),
                                         uri=data.get("uri"), uris=data.get("uris"),
                                         action_ts=action_ts)
        if cmd == "song_play_work":
            return await self._song_play_work(data.get("album_id"), data.get("work"),
                                              action_ts=action_ts)
        return None
