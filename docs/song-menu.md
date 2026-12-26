# The song menu and More of the same

**Status:** working for Spotify (branch `feature/song-page`, built on
`feature/mots`). Tidal is planned; section 8 is the plan, written so that
someone who hasn't seen this work can build it.

**Read with:** [more-of-the-same.md](more-of-the-same.md) (MOTS in detail)
and [ideas-navigation.md](ideas-navigation.md) (the ideas this came from).

## 1. What it is

The BeoSound 5 has a laser pointer (the arc on the left of the screen) and a
wheel. The main menu is a short list of lines on the arc; pointing at a line
shows its view, GO acts.

The **song menu** is a second menu for the song that's playing. Move the
laser past the top of the main menu (past PLAYING) and the arc's lines change
to:

| Line | What it does |
|---|---|
| MORE OF THE SAME | similar music after this song, and learning from what you skip (MOTS) |
| THE ALBUM | shows the album's songs: play the album, keep it, or play from a song |
| THE WORK | classical music only: play the whole work, other recordings, or play from a part |
| *ARTIST* | the first artist (for classical music, the composer): their albums |
| KEEP | puts the song into the "BeoSound 5c · Keepers" playlist |

It answers three things the BS5 couldn't do before:

1. **Get from a song to its album, its work, its artist.** Especially for
   classical music, where a "song" is one movement of a larger work.
2. **More of the same.** Named after the original BeoSound 5 feature: carry on
   with music like the song that's playing.
3. **Keep what you like.** Songs you keep, and songs MOTS brought that you let
   play to the end, go into one playlist. Songs you keep skipping stop coming
   back.

## 2. Using it

- **In:** move the laser past the top of PLAYING. The song menu replaces the
  main menu on the arc. Right after arriving, the laser is past the top of
  the song menu, which is the song itself: GO pauses and plays, as on
  PLAYING.
- **Pointing at THE ALBUM, THE WORK or the artist shows its list** round the
  wheel, like the playlists, a quarter of a second after the laser stops on
  the line. Passing over a line on the way to another opens nothing.
- **In a list:** the wheel moves, GO plays the card (or opens it, for an
  album in the artist's list), RIGHT goes back one level. The list's name
  is at the top: "Stella Natalis › Other recordings".
- **MORE OF THE SAME and KEEP wait for GO**, because they change something.
  Under the artwork, three lines say what the line is and what GO will do.
- **Out:** move the laser off the bottom, or off the top once it has been on
  one of the song's lines. The main menu comes back. That end of the laser
  then does nothing (no full screen, no song menu) until the laser has been
  back in the main menu.
- **Back to PLAYING by itself:** 8 seconds after something starts from the
  song menu, or after 30 seconds with nothing touched. Wherever the laser
  was left, it changes nothing until it's moved.
- **For a YouTube video on the PC** the menu has one line: SHOW ON TV, or
  BRING BACK when the picture is there. GO does it, and PLAYING comes back. It
  is only there when the TV is connected; see
  [ubuntu-pc.md](ubuntu-pc.md#youtube-on-a-tv).
- **For other sources**, past the top of the menu is full-screen PLAYING, as
  before.
- The wheel on full-screen PLAYING still seeks within the song.

## 3. Design decisions, and why

The user values a calm screen with few controls more than features. Every
decision below was tested against that. In order of importance:

1. **The song's actions are a laser menu, not a new kind of page.** The first
   version slid the song aside and put a list on the left, moved with the
   wheel. The user found the wheel awkward for choosing among five things.
   Five lines is what the arc is for, and it's how the rest of the BS5 works.
2. **Pointing shows, GO acts.** In the main menu, pointing at SPOTIFY shows
   Spotify; nobody presses GO to see it. The song menu works the same way:
   lists open by pointing. Only lines that change something (start MOTS,
   add to Keepers) wait for GO. The quarter-second delay is so that sweeping
   past a line doesn't fire a lookup.
3. **Long lists go round the wheel**, in the same component as the
   playlists (`smooth-list.js`). An album's 22 songs don't fit on the arc.
   So: the laser chooses what to do, the wheel scrolls long lists. That's the
   BS5's usual split.
4. **No new buttons, no long presses, no double presses.** One meaning per
   control per screen; a second meaning only while it's shown on screen.
5. **Out at either end, and the laser is "held" afterwards.** Leaving the
   song menu puts the main menu back under a laser that is at one of its
   ends, and the top end normally means full screen. Without the hold, the
   screen would jump straight to full screen or straight back into the song
   menu.
6. **Back to PLAYING by itself**, because the BS5 rests on PLAYING. A laser
   left on a line mustn't do anything once PLAYING is back, until it's moved
   (the "still" hold).
7. **The work is found from track titles**, not from a database. Classical
   tracks are named "Work: Movement" ("Symphony No. 5 in C Minor, Op. 67: I.
   Allegro con brio"). A title names a work when the text before its first
   ": " is shared by at least two tracks of the same album. It's simple,
   needs no extra service, and works for most classical albums. MusicBrainz
   would be more complete; it's a later option (section 10).
8. **"Other recordings" means one line per album**, labelled with the
   performer and year, not the album name (classical album names say little).
   Albums with the most parts of the work come first, so complete recordings
   come before excerpts.
9. **MOTS uses the streaming service's own recommendations.** Spotify's terms
   forbid recording its audio or feeding it to a model, so nothing is
   analysed. Section 5 says how it gets Spotify to recommend.
10. **Learning is gentle.** One skip settles nothing; a song is only benched
    after it is clearly unwanted, comes back after a while, and is banned for
    good only on the third time. Songs from your own playlists are never
    skipped for you.

## 4. How it's built

```
 laser / wheel / buttons
        │
        ▼
 web/js/ui-store.js ──► web/js/song-page.js ──fetch POST /command──► source service
 hardware-input.js           │                                     (spotify: :8771)
 immersive-mode.js           │ postMessage                          song_* commands
                             ▼
                   web/softarc/song-list.html  (a list round the wheel)
```

### Screen side

- **[song-page.js](../web/js/song-page.js)** is the whole song menu: its
  lines, the laser, the holds, the preview lines, the lists and their levels,
  and the timers. It exposes `window.SongPage` with `handleLaser(angle)`,
  `holdsLaser()`, `handleNav(data)`, `handleButton(button)` and
  `isActive()`.
- **`ui-store.js`** asks `SongPage.handleLaser(angle)` first on every laser
  movement; if it answers true, the main menu doesn't see the movement.
- **`hardware-input.js`** gives buttons and wheel turns to the song menu
  first while it's active.
- **`immersive-mode.js`** doesn't go full screen while `holdsLaser()` is true.
- **[song-list.html](../web/softarc/song-list.html)** is an iframe page that
  draws a list round the wheel (`SmoothArcList`). It gets cards and wheel
  turns by `postMessage` and answers GO with `song-list-go` and the card's
  index. It knows nothing about songs.
- Angles: the laser runs from 150° (bottom) to 210° (top); the main menu is
  centred on 180°. Past 200° is the top end, below 160° the bottom end. The
  song menu's lines are spaced up to 7° apart (the main menu's are 5°).

### Service side: the contract

The screen asks the source service with `POST /command`, body
`{"command": "song_…", …}`. **Any source that answers these commands can
have the song menu.** Errors are `{"status": "error", "message": "…"}`.

URIs are opaque to the screen: it passes back whatever the service gave it.
Spotify's are `spotify:track:<id>`, `spotify:album:<id>`.

| Command | Parameters | Answer |
|---|---|---|
| `song_info` | `uri` (optional: the playing track if left out) | see below |
| `song_album` | `id` | `{album, tracks}` |
| `song_artist` | `id` | `{albums: [album]}` |
| `song_recordings` | `work`, `composer`, `album_id` | `{recordings: [recording]}` |
| `song_keep` | `uris: [track uri]` | `{kept: n}` |
| `song_play` | `context_uri` and optional `uri` to start at; or `uris` | `{played: bool}` |
| `song_play_work` | `album_id`, `work` | `{played: bool}` |
| `mots` | `uri` (optional) | starts MOTS from that track |

`song_info` answers:

```json
{
  "track":  {"uri": "spotify:track:…", "title": "Stella Natalis: IV. …", "duration_ms": 312000},
  "artists": [{"id": "…", "name": "Karl Jenkins"}],
  "album":  {"id": "…", "uri": "spotify:album:…", "name": "Stella Natalis",
             "year": "2009", "total": 22, "artist": "Karl Jenkins, …", "artwork": "https://…"},
  "album_tracks": 22,
  "work":   {"name": "Stella Natalis", "composer": "Karl Jenkins", "duration_ms": 3420000,
             "parts": [{"uri": "…", "title": "Stella Natalis: I. Celebro", "part": "I. Celebro",
                        "number": 1, "disc": 1, "duration_ms": 250000}]},
  "kept": false,
  "mots": false
}
```

- `work` is null when the song isn't part of a work. The THE WORK line only
  shows when it isn't null.
- A track in `song_album` is `{uri, title, number, disc, duration_ms}`.
- A recording is `{album_id, album, artwork, year, performers: [name],
  parts, this}`; `this` is true for the album the song is from.
- `song_play` with `context_uri` plays the album from `uri`; with `uris` it
  plays that list of tracks and stops after it.

### Spotify's implementation

- **[song_page.py](../services/sources/spotify/song_page.py):** pure helpers
  first (`work_of`, `parts_of`, `part_name`, `recordings`, `performers`), with
  no network, then `SongPageMixin` with the commands, using the Spotify Web
  API. Album tracks are cached (20 albums).
- **[mots.py](../services/sources/spotify/mots.py):** MOTS rules with no
  network: how a track ended (`outcome`), the score, the modes (`classify`),
  and `TasteStore` (SQLite: votes, Keepers, sin bin).
- **[mots_mixin.py](../services/sources/spotify/mots_mixin.py):** MOTS in the
  service: the helper playlist, watching track changes, voting, skipping
  benched songs.
- **`service.py`:** `SpotifyService(SongPageMixin, MotsMixin, …)`; commands
  starting with `song_` go to `_song_command`.

## 5. More of the same, in short

Full detail is in [more-of-the-same.md](more-of-the-same.md).

- **Spotify:** the Web API refuses track radio. Autoplay only follows a
  playlist or album that runs out. So MOTS puts the song alone into a new
  private playlist, plays it with repeat off, and Spotify's autoplay carries
  on with similar music. Each start makes a new playlist and deletes the
  previous one, because the Spotify app plays its own stale copy of a
  playlist it has played before.
- **Modes:** each song is SEED (the one you started from: no vote), MOTS
  (autoplay after the seed), AUTOPLAY (autoplay after one of your playlists
  ran out), OWN (a song of the playlist it plays from) or OTHER. The service
  sends the mode to the screen with each media update (`mode`), and the
  screen shows a MOTS badge.
- **Votes:** played to the end = a play; skipped after 30 s = a skip;
  skipped sooner = 1.5 skips; gone in under 3 s, PREV, pause, another source
  = nothing.
- **Score and sin bin:** the score is the mean of Beta(1 + plays, 1 + skips).
  With at least 2 votes and a score ≤ 0.34 a song is benched: skipped on
  sight in MOTS/AUTOPLAY for 14 days, the second time 60 days, the third time
  banned for good and taken out of Keepers.
- **Keepers:** a song from MOTS or autoplay played to the end goes into the
  private playlist "BeoSound 5c · Keepers". KEEP on the song menu adds to the
  same playlist and lifts any bench or ban.

## 6. Tests and checking

- Python: `tests/unit/spotify/test_song_page.py` (18 tests: work detection,
  recordings, every command against a fake Web API) and the MOTS tests in the
  same folder. Run with `.venv/bin/python -m pytest -q tests/unit`.
- JavaScript: `tests/unit/js/test_song_page.js` (laser, holds, lists, timers,
  with a fake DOM and fake timers). Run with
  `node --test tests/unit/js/test_*.js`.
- **Careful:** on the BS5 PC, some unit tests can reach the real services and
  switch off the real speakers. Run them with the network isolated on
  branches without the guard.
- On the device: the screen code can be driven in a headless Firefox with
  WebDriver BiDi (load `http://localhost`, call `SongPage.handleLaser(angle)`
  and `handleButton('go')`, take screenshots). The real laser can only be
  judged by hand.

## 7. Spotify limits found while building it

- An artist's albums come 10 at a time; `limit=50` is refused.
- An artist's top tracks are refused (403) for this app.
- Album tracks, track details and search all work.
- Track radio (`spotify:station:track:…`) is refused as a context.
- Deleting a playlist needs `playlist-modify-public` (the older unfollow
  endpoint was removed in February 2026).

## 8. Plan: the song menu and MOTS for Tidal

### 8.1 What's there today

- [services/sources/tidal/service.py](../services/sources/tidal/service.py),
  port 8777 (`AppConfig.tidalServiceUrl` on the screen). It uses the
  unofficial `tidalapi` library, version **0.9.0** in `.venv`, logged in by
  OAuth device flow ([tidal_auth.py](../services/sources/tidal/tidal_auth.py)).
- It plays the user's playlists, which
  [fetch.py](../services/sources/tidal/fetch.py) caches to
  `tidal_playlists.json`. Each track is `{name, artist, id, url, stream_url,
  image}`; `id` is Tidal's numeric track id.
- **Two playback modes:**
  - **Source-managed** (`_source_managed`, any player but Sonos): the
    service keeps the queue (`_current_playlist`, `_current_index`) and plays
    one stream URL at a time. `_poll_loop` notices a track has finished
    (`_handle_playback_stopped`) and plays the next. NEXT and PREV go
    through `_next` and `_prev`.
  - **ShareLink** (Sonos): the service hands Sonos a Tidal URL, and Sonos
    keeps the queue.
- Its media updates don't send `track_uri`, and the router only turns
  Spotify URIs into `track_id`. So the screen doesn't know which Tidal track
  is playing.
- Tidal isn't logged in on the BS5 PC at the moment. It must be before any
  of this can be tried for real.

### 8.2 What Tidal offers (tidalapi 0.9.0)

Checked to exist in the installed version: `Track.get_track_radio`,
`Track.isrc`, `Album.tracks`, `Artist.get_albums`,
`LoggedInUser.create_playlist`. Confirm the exact signatures and return
shapes before relying on them.

| Song menu needs | tidalapi |
|---|---|
| the track | `session.track(id)`: `.name`, `.duration` (seconds), `.artists`, `.album`, `.isrc`, `.version` |
| the album and its tracks | `session.album(id)`: `.name`, `.release_date`, `.num_tracks`, `.image(640)`, `.tracks()` |
| an artist's albums | `session.artist(id).get_albums()` |
| other recordings | `session.search(query, models=[tidalapi.Track], limit=…)` |
| Keepers | `session.user.create_playlist(title, description)`, then add tracks by id |
| MOTS | `track.get_track_radio(limit=…)`: a list of similar tracks |

**MOTS is simpler on Tidal than on Spotify.** Tidal gives track radio as a
list of tracks. In source-managed mode the BS5 already plays a list track by
track. So MOTS on Tidal = fetch the radio for the seed, and play the seed
followed by the radio as a list, with no helper playlist, no autoplay and no
waiting. Because the service picks each next track itself, it can leave
out benched songs **before** they play, instead of skipping them a second in
as Spotify has to. When the list runs low, fetch the radio of a recent
keeper and append, so MOTS doesn't end.

### 8.3 Step 1: make the screen side source-neutral

In [song-page.js](../web/js/song-page.js):

1. **Which sources.** Replace the Spotify check in `eligible()` with a table:

   ```js
   const SOURCES = {
       spotify: () => AppConfig.spotifyServiceUrl,
       tidal:   () => AppConfig.tidalServiceUrl,
   };
   ```

   `eligible()` is true when `uiStore.activeSource` is in the table. `ask()`
   posts to that source's URL. If the active source changes while the song
   menu is open, leave it.
2. **The playing track.** `trackUri()` builds a Spotify URI from
   `mediaInfo.track_id`. Make it general:
   - In [source_base.py](../services/lib/source_base.py), the router
     payload already has `_track_uri`. Have the router pass the source's own
     URI through to the screen as `track_uri` (as well as the Spotify-only
     `track_id` it stamps today), and have `media-manager.js` keep it in
     `mediaInfo`.
   - Tidal sends `track_uri="tidal:track:<id>"` in every `post_media_update`.
   - `trackUri()` returns `mediaInfo.track_uri`, falling back to today's
     Spotify rule.
3. **Wording.** "Similar music after this song, chosen by Spotify" becomes
   "…chosen by Tidal" for Tidal: take the source's name from the table.
4. Nothing else on the screen needs to change: the lists, levels, holds and
   timers don't depend on the source.

Tests: in `test_song_page.js`, a Tidal case (active source `tidal`, the
requests go to the Tidal URL, `song_info` gets the `tidal:track:` URI), and
a case where the source changes while the menu is open.

### 8.4 Step 2: share what isn't Spotify's

Move to `services/lib/` (for example `lib/song_menu.py` and
`lib/taste.py`), and import them from both services:

- From `song_page.py`: `work_of`, `parts_of`, `part_name`, `performers`, and
  the grouping in `recordings` (it takes Spotify search results today; give
  it plain dicts `{name, album_id, album, artwork, year, artists}` instead,
  and let each source convert its own results).
- From `mots.py`: `outcome`, `score`, the mode names and `TasteStore`. The
  store keys on the URI, so Spotify and Tidal can share one database or have
  one each. Use one each (`spotify_taste.db`, `tidal_taste.db`): the same
  song on two services has two URIs anyway.
- `classify` stays Spotify's: it's about Spotify's autoplay.

The existing Spotify tests must pass unchanged after the move (apart from
import paths).

### 8.5 Step 3: song commands for Tidal

New file `services/sources/tidal/song_menu.py` with a
`TidalSongMenuMixin`, added to `TidalService`'s bases. Same commands and
answer shapes as section 4.

- **URIs:** `tidal:track:<id>`, `tidal:album:<id>`, `tidal:artist:<id>`.
  Write an `_id(value, kind)` that accepts either the URI or the bare numeric
  id.
- **tidalapi is blocking:** call it off the event loop, with
  `loop.run_in_executor(None, …)` as the service already does for
  `_fresh_stream_url`.
- **`song_info`:** `session.track(id)`, then the album's tracks (cache 20
  albums, as Spotify does) to find the work with the shared helpers. Artwork
  from `album.image(640)`. `kept` and `mots` from the taste store and the MOTS
  state.
- **`song_album`, `song_artist`:** as Spotify. Remove duplicate album names
  from the artist's albums (Tidal also lists editions separately).
- **`song_recordings`:** search for the work's name and composer; keep tracks
  whose title starts with "<work>:"; group by album with the shared helper.
- **`song_keep`:** find or create the private playlist "BeoSound 5c ·
  Keepers" (remember its id in the service's state file) and add the
  tracks. Mark them kept in the taste store.
- **`song_play`, `song_play_work`:** in source-managed mode, build a
  playlist dict in the same shape `_play_playlist` uses (`{id, name,
  tracks: [{name, artist, id, url, image}]}`), set `_current_playlist` and
  `_current_index`, and call `_play_current_track()`. `stream_url` can be
  left out: `_fresh_stream_url` resolves it at play time (check that it
  copes with a missing cached URL). In ShareLink mode, play the album URL,
  or the first track's URL for a work.
- In `handle_command`, send commands starting with `song_` to the mixin, as
  Spotify's `service.py` does.

### 8.6 Step 4: MOTS for Tidal

Source-managed mode only at first. In ShareLink mode (Sonos), answer the
`mots` command with an error; the screen shows "Didn't work: …" under the
line.

1. **Start (`mots` command):** take the seed (the `uri` given, or the playing
   track). Fetch `get_track_radio(limit=50)` off the event loop. Build a playlist:
   the seed first, then the radio tracks, leaving out the seed and any track
   the taste store says is benched or banned (`TasteStore.blocked`). Remember
   `_mots_seed` and set `_mots_active`. Play it from index 0. If the seed is
   already playing, start the list at index 1 after the current track ends,
   rather than restarting it (check how `_play_current_track` would
   interrupt; the user mustn't hear the song restart).
2. **Mode:** SEED for the seed, MOTS for the rest; OWN for a track of one of
   the user's playlists played from it; OTHER otherwise. Send it with each
   `post_media_update(mode=…)`, so the screen shows the MOTS badge (this
   already works for any source: `media-manager.js` reads `mode`).
3. **Votes:** when a track stops being current, vote with
   `outcome(position_ms, duration_ms)`:
   - finished in `_handle_playback_stopped` → the last position known is the
     end;
   - NEXT in `_next` → the position from the player
     (check what `player_state`/the player's status gives; otherwise time
     since `_track_started_at`, minus pauses);
   - PREV, pause, stop, another source → no vote.
   `learning` is true in MOTS mode. Played through in MOTS → add to Keepers
   (as Spotify does in `mots_mixin._mots_vote`).
4. **Keep going:** when fewer than 5 tracks are left, fetch the radio of the
   most recent track played through (or the seed again) and append the new,
   not blocked, not already listed tracks.
5. **Leave MOTS** when the user plays a playlist, an album or a work, or
   another source takes over.
6. The sin bin needs no skipping: blocked tracks are never put in the list.

### 8.7 Testing plan

Unit tests (no network; fakes for tidalapi objects):

- `tests/unit/tidal/test_song_menu.py`:
  - `_id` accepts URIs and bare ids, refuses junk.
  - `song_info` for a classical track finds the work and its parts; for a
    pop track, `work` is null.
  - `song_album` keeps album order; the album cache is used the second
    time.
  - `song_artist` removes duplicate names.
  - `song_recordings` groups by album, this album first.
  - `song_keep` creates Keepers once and reuses it; marks kept.
  - `song_play` with `context_uri` + `uri` starts at that track; with `uris`
    plays just those; ShareLink mode uses URLs.
  - tidalapi errors become `{"status": "error"}`, not exceptions.
- `tests/unit/tidal/test_mots.py`:
  - The MOTS list is seed + radio, without the seed twice and without
    blocked tracks.
  - Votes: finished → play; NEXT at 40 s → skip; NEXT at 10 s → early skip;
    NEXT at 1 s → nothing; PREV → nothing.
  - Played through in MOTS → added to Keepers; in OWN → not.
  - The list is topped up when it runs low, without repeats.
  - ShareLink mode refuses MOTS.
- `tests/unit/js/test_song_page.js`: the Tidal cases from 8.3.
- The shared-module move (8.4): all existing Spotify tests pass.

On the device (log in to Tidal first):

1. Play a Tidal playlist. Laser past the top: the song menu shows, with
   "chosen by Tidal".
2. Point at THE ALBUM: its songs, the playing one marked. GO on a song plays
   it in the album.
3. A classical album (for example a symphony): THE WORK shows; "Play the
   whole work" plays its movements in order and stops; "Other recordings"
   lists other performers.
4. Point at the artist: their albums; GO on one opens its songs.
5. KEEP: the song appears in "BeoSound 5c · Keepers" in the Tidal app.
6. MORE OF THE SAME: the same song carries on without restarting; the MOTS
   badge shows; afterwards similar music. Skip one at about 40 s twice
   (two different MOTS sessions): it's benched and doesn't come back.
7. Switch to Spotify while the song menu is open: it closes cleanly; the
   Spotify song menu then works.

### 8.8 Done when

- Both sources pass the device checklist above.
- All Python and JavaScript unit tests pass, with the new ones.
- This document and [more-of-the-same.md](more-of-the-same.md) describe
  Tidal as well as Spotify.

## 9. Still rough (both sources)

- A work isn't found when an album spells it differently from track to
  track.
- Album songs repeat the work's name ("Stella Natalis: I. …").
- The "go again" MOTS strip after a pause is still there, beside MORE OF THE
  SAME on the song menu. If the song menu proves itself, the strip can go.

## 10. Later

- **MusicBrainz** links recordings to works and movements, and could find
  works whose titles don't follow the "Work: Movement" pattern. Look up by
  ISRC (both Spotify and Tidal give it), cache the answers, mind the rate
  limit of one request a second.
- **Plex, Jellyfin and USB** are the user's own files: THE ALBUM and the
  artist are easy, and tags (work, composer, movement) make THE WORK exact.
  Audio-based MOTS is allowed there, as the files are the user's.
- **Sonos (ShareLink) MOTS for Tidal:** queue the radio tracks on the Sonos
  instead of playing them one by one.
