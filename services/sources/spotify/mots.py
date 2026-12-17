"""More of the same (MOTS): Spotify's autoplay, and what we learn from it.

After a track the user picked, Spotify's autoplay carries on with similar
music, but only once a playlist or album runs out. The Web API refuses track
radio (``spotify:station:track:…`` gives "Non supported context uri") and a
lone track started by ``uris`` just stops. So MOTS keeps one private playlist
holding only the seed track and plays it with repeat off: the seed plays, then
autoplay takes over.

Every track that autoplay brings is a vote. Played to the end: kept. Skipped:
not wanted, more so in the first seconds. A track's score is the mean of a
Beta(1 + plays, 1 + skips), so one skip on a bad day settles nothing. A
clearly low score benches it (the sin bin): MOTS skips it on sight for two
weeks, then two months, and the third time it is banned for good. Played
through, it earns its way back. Tracks played through in MOTS go into the
Keepers playlist; a ban takes them out.

This module has no network and no UI: the service feeds it what Spotify says.
"""

from __future__ import annotations

import os
import sqlite3
import time

MOTS_PLAYLIST_NAME = "BeoSound 5c · More of the same"
MOTS_PLAYLIST_DESCRIPTION = ("Used by the BeoSound 5c's More of the same. "
                             "Its contents are replaced each time.")
KEEPERS_PLAYLIST_NAME = "BeoSound 5c · Keepers"
KEEPERS_PLAYLIST_DESCRIPTION = ("Songs the BeoSound 5c's More of the same "
                                "brought, played to the end.")

# How a track ended
PLAYED_END_MS = 15_000      # this close to the end counts as played through
PLAYED_FRACTION = 0.9       # …as does this much of it
EARLY_SKIP_MS = 30_000      # skipped sooner: a clearer no
EARLY_SKIP_WEIGHT = 1.5
NOISE_MS = 3_000            # gone sooner: a glitch or a flick, not a vote

# The sin bin
BENCH_MIN_VOTES = 2
BENCH_SCORE = 0.34          # 0 of 2, 1 of 4: benched; 1 of 3: not yet
BENCH_DAYS = (14, 60)       # the first and second time; the third is for good
DAY = 86_400

# Modes: what is playing, as far as votes are concerned
SEED = "seed"           # the track the user started MOTS from: theirs, no vote
MOTS = "mots"           # autoplay after the seed
AUTOPLAY = "autoplay"   # autoplay after one of the user's playlists ran out
OWN = "own"             # a track of the playlist it plays from
OTHER = "other"         # an album, an artist, anything we can't place

LEARNING = (MOTS, AUTOPLAY)        # votes, Keepers and the sin bin
VOTING = (MOTS, AUTOPLAY, OWN)     # votes only, in OWN


def outcome(position_ms, duration_ms):
    """How a track that stopped being current ended, from the last position
    known: ``"played"``, ``"early_skip"``, ``"skip"``, or None (no vote)."""
    if position_ms is None or not duration_ms:
        return None
    if position_ms >= duration_ms - PLAYED_END_MS or position_ms >= duration_ms * PLAYED_FRACTION:
        return "played"
    if position_ms < NOISE_MS:
        return None
    return "early_skip" if position_ms < EARLY_SKIP_MS else "skip"


def score(plays, skips):
    """Mean of Beta(1 + plays, 1 + skips): 0.5 knowing nothing."""
    return (1 + plays) / (2 + plays + skips)


def classify(context_uri, track_uri, *, mots_uri, seed_uri, playlists, user_id=None):
    """The mode of ``track_uri`` playing from ``context_uri``.

    ``playlists`` is the service's playlist cache: dicts with ``id``,
    ``uri`` and ``tracks`` (each with a ``uri``). Liked Songs is the one with
    id ``liked-songs``; its context is ``spotify:user:<id>:collection``."""
    if not track_uri or not context_uri:
        return OTHER
    if mots_uri and context_uri == mots_uri:
        return SEED if track_uri == seed_uri else MOTS
    playlist = _playlist_for(context_uri, playlists, user_id)
    if playlist is None:
        return OTHER
    uris = {t.get("uri") for t in playlist.get("tracks") or ()}
    if not uris:
        return OTHER   # a playlist we don't know the songs of
    return OWN if track_uri in uris else AUTOPLAY


def _playlist_for(context_uri, playlists, user_id):
    liked = context_uri in ("spotify:collection:tracks",) or (
        context_uri.endswith(":collection") and (
            not user_id or context_uri == f"spotify:user:{user_id}:collection"))
    for pl in playlists or ():
        if liked and pl.get("id") == "liked-songs":
            return pl
        if pl.get("uri") == context_uri or (
                pl.get("id") and context_uri == f"spotify:playlist:{pl['id']}"):
            return pl
    return None


class TasteStore:
    """Plays and skips per track, in SQLite, with the sin bin's state.

    ``vote`` returns what the service should do with Spotify:
    ``{"keep": bool, "drop": bool, "benched": bool, "banned": bool}``."""

    def __init__(self, path, clock=time.time):
        self._path = path
        self._clock = clock
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.row_factory = sqlite3.Row
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS tracks (
                uri TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT '',
                artist TEXT NOT NULL DEFAULT '',
                plays REAL NOT NULL DEFAULT 0,
                skips REAL NOT NULL DEFAULT 0,
                benched INTEGER NOT NULL DEFAULT 0,    -- times put in the sin bin
                benched_until REAL NOT NULL DEFAULT 0,
                banned INTEGER NOT NULL DEFAULT 0,
                kept INTEGER NOT NULL DEFAULT 0,       -- in the Keepers playlist
                last_vote REAL NOT NULL DEFAULT 0
            )""")
        self._db.commit()

    def close(self):
        self._db.close()

    def get(self, uri):
        row = self._db.execute("SELECT * FROM tracks WHERE uri = ?", (uri,)).fetchone()
        return dict(row) if row else None

    def blocked(self, uri):
        """True if MOTS should skip this track on sight."""
        row = self.get(uri)
        return bool(row) and (bool(row["banned"]) or row["benched_until"] > self._clock())

    def vote(self, uri, result, *, learning, title="", artist=""):
        """Count one ``outcome()`` for ``uri``. ``learning``: it came from
        MOTS or autoplay, so it may go into Keepers or the sin bin."""
        actions = {"keep": False, "drop": False, "benched": False, "banned": False}
        if result not in ("played", "skip", "early_skip"):
            return actions
        now = self._clock()
        row = self.get(uri) or {"plays": 0.0, "skips": 0.0, "benched": 0,
                                "benched_until": 0.0, "banned": 0, "kept": 0}
        plays, skips = row["plays"], row["skips"]
        benched, until, banned, kept = (row["benched"], row["benched_until"],
                                        row["banned"], row["kept"])
        if result == "played":
            plays += 1
            if learning and not banned and not kept:
                kept = 1
                actions["keep"] = True
        else:
            skips += EARLY_SKIP_WEIGHT if result == "early_skip" else 1
            if (learning and not banned and until <= now
                    and plays + skips >= BENCH_MIN_VOTES
                    and score(plays, skips) <= BENCH_SCORE):
                benched += 1
                if benched > len(BENCH_DAYS):
                    banned = 1
                    actions["banned"] = True
                    if kept:
                        kept = 0
                        actions["drop"] = True
                else:
                    until = now + BENCH_DAYS[benched - 1] * DAY
                    actions["benched"] = True
        self._db.execute("""
            INSERT INTO tracks (uri, title, artist, plays, skips, benched,
                                benched_until, banned, kept, last_vote)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(uri) DO UPDATE SET
                title = CASE WHEN excluded.title != '' THEN excluded.title ELSE title END,
                artist = CASE WHEN excluded.artist != '' THEN excluded.artist ELSE artist END,
                plays = excluded.plays, skips = excluded.skips,
                benched = excluded.benched, benched_until = excluded.benched_until,
                banned = excluded.banned, kept = excluded.kept,
                last_vote = excluded.last_vote""",
            (uri, title or "", artist or "", plays, skips, benched, until,
             banned, kept, now))
        self._db.commit()
        return actions

    def mark_kept(self, uri):
        """Kept by hand on the song page: in Keepers, and forgiven."""
        now = self._clock()
        self._db.execute("""
            INSERT INTO tracks (uri, title, artist, plays, skips, benched,
                                benched_until, banned, kept, last_vote)
            VALUES (?, '', '', 0, 0, 0, 0, 0, 1, ?)
            ON CONFLICT(uri) DO UPDATE SET kept = 1, banned = 0, benched_until = 0""",
            (uri, now))
        self._db.commit()

    def unkeep(self, uri):
        """Keepers couldn't take it after all: try again next time."""
        self._db.execute("UPDATE tracks SET kept = 0 WHERE uri = ?", (uri,))
        self._db.commit()
