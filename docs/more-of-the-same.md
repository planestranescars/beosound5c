# More of the same (MOTS)

Carries on from a Spotify song with music like it, and learns from what you
let play and what you skip. Named after the BeoSound 5's MOTS, which did this
by analysing the music library on the BeoMaster 5.

> **Experimental.** Works in Spotify Connect mode only (the Spotify desktop
> app, or a network speaker driven through the Web API). With go-librespot or
> Sonos, the same button starts Spotify's own track radio instead, and nothing
> is learned.

## Using it

- **On PLAYING:** press GO to pause. "GO · More of the same" shows for five
  seconds; GO again plays the same song on from where it is. Afterwards,
  Spotify's autoplay carries on with similar music. Wait, or turn the wheel,
  and nothing changes. Turning the wheel while paused moves through the song
  and plays on from there.
- **In the Spotify browser:** GO on a song plays it, as before, and the same
  offer shows for five seconds.
- While MOTS is on, the strip stays on PLAYING with a blue MOTS badge.
  Playing a playlist or a song, on the BS5 or anywhere else, ends it.
- "AUTOPLAY" under the title says Spotify's autoplay has taken over after one
  of your playlists ran out. That counts as MOTS too.

## What it learns

Each song autoplay brings is a vote:

| How it ended | Counts as |
|---|---|
| Played to the end (last 15 s, or 90 %) | a play |
| Skipped after 30 s | a skip |
| Skipped sooner | 1.5 skips |
| Gone in under 3 s, PREV, paused, another source | nothing |

The song you started MOTS from is never voted on.

- **Keepers:** a song from MOTS or autoplay played to the end goes into the
  private playlist "BeoSound 5c · Keepers", which appears among the BS5's
  playlists.
- **Score:** the mean of Beta(1 + plays, 1 + skips), so it starts at 0.5 and
  one skip settles nothing.
- **Sin bin:** with at least two votes and a score of 0.34 or less, a song is
  benched. In MOTS and autoplay it is skipped on sight for two weeks; the
  second time for two months. The third time it is banned for good and taken
  out of Keepers. Played through after it comes back, it earns its way back.
- **Your own playlists:** plays and skips count towards the score, but a song
  is never skipped for you there, and doesn't go into Keepers.

The votes are kept in `/etc/beosound5c/spotify_taste.db` (SQLite, table
`tracks`). Deleting the file forgets everything.

## How it works

Spotify's Web API refuses track radio (`spotify:station:track:…` answers
"Non supported context uri"), and a song started on its own just stops at the
end. Autoplay only follows a playlist or album that runs out. So MOTS makes a
private playlist, "BeoSound 5c · More of the same", holding only the song,
and plays it with repeat off. The BS5 hides that playlist.

Each start makes a new one and deletes the last. The Spotify app keeps its own
copy of a playlist it has played, and after a change it plays the old copy for
anything from 2 to 20 seconds; a playlist it has never seen, it fetches whole.

Mode detection: when autoplay takes over, Spotify still reports the playlist
that ran out as the context, but the song isn't in it. The service compares the
song with its cached copy of the playlist (`mots.classify`). The Spotify app on
the BS5 reports songs over D-Bus without their context, so the service asks the
Web API once per song change.

Code: `services/sources/spotify/mots.py` (rules, no network),
`mots_mixin.py` (the service's part), `web/js/mots-offer.js` (the offer).

## Setup

Needs these Spotify permissions besides the usual ones:

- `playlist-modify-private`: the MOTS and Keepers playlists
- `playlist-modify-public`: deleting the last MOTS playlist

An account logged in before MOTS existed lacks them: log in again at the
Spotify setup page (`https://<device>:8772/setup`). Without
`playlist-modify-public`, MOTS reuses one playlist, and the first seconds may
be the previous song.

Spotify's terms forbid recording its audio or feeding it to a model, so MOTS
analyses nothing: the recommendations are Spotify's own.
