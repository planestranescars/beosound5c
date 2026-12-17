# The song menu

An experiment (branch `feature/song-page`). It's a way from the song that's
playing to its album, its work, its artist and Keepers, with the laser,
like the rest of the BS5. The ideas behind it are in
[ideas-navigation.md](ideas-navigation.md).

## How it works

Move the laser past the top of the main menu. The arc's lines change to
the song's:

| Line | What it does |
|---|---|
| MORE OF THE SAME | similar music after this song (MOTS, [more-of-the-same.md](more-of-the-same.md)) |
| THE ALBUM | shows its songs: play the album, keep the album, or play from a song |
| THE WORK | only for classical music: shows play the whole work, other recordings, or play from a part |
| *artist* | the first artist (the composer, for classical music): shows their albums |
| KEEP | the song goes into "BeoSound 5c · Keepers" |

- **Pointing is enough for the lists**, as in the main menu, where pointing
  at SPOTIFY shows Spotify. THE ALBUM, THE WORK and the artist show their
  list a quarter of a second after the laser stops on them, so passing
  over a line on the way to another opens nothing. MORE OF THE SAME and
  KEEP change something, so they wait for GO. The lines are
  further apart than the main menu's (up to 7 degrees instead of 5), so
  they're easier to hit.
- **Under the artwork**, three lines say what the line the laser is on is
  about and what GO will do. They replace the song's own title for as long
  as the laser is on a line.
- **Just arrived, past the top** is the song itself: GO pauses and plays,
  as on PLAYING.
- **Off either end**, once the laser has been on one of the song's lines,
  the main menu comes back. That end of the laser then does nothing (no
  full screen, no song menu again) until the laser has come back into the
  main menu.
- **Long lists** (an album's songs, the work's parts, other recordings, an
  artist's albums) go round the wheel like the playlists, with pictures
  ([song-list.html](../web/softarc/song-list.html)). The wheel moves
  through them, GO plays, and RIGHT comes back out one level (but not out
  of the line's own list, which stays while the laser points at it). The list's
  name is at the top; the song menu's line says where it came from.
  Pointing the laser at another line closes the list.
- **Back to PLAYING by itself**: 8 seconds after something starts from the
  song menu, or after 30 seconds with nothing touched. Wherever the laser
  was left, it changes nothing until it's moved.
- **Only for Spotify.** For other sources, past the top of the menu is
  full-screen PLAYING, as before.
- The wheel on full-screen PLAYING still seeks.

## Works

A track title names a work when the part before its first ": " is shared by
at least two tracks of the same album:

    Symphony No. 5 in C Minor, Op. 67: I. Allegro con brio
    Stella Natalis: IV. Only Heavenly Music

- "Play the whole work" plays its parts in album order, as a list of tracks.
  It doesn't continue with the rest of the album.
- "Other recordings" searches Spotify for tracks named after the work by the
  same composer (the first artist). It makes one line per album, showing
  the performer and the year, with the most complete recordings first. GO
  plays that recording's parts.

## Keeping by hand

KEEP and "Keep the album" add to the same Keepers playlist that MOTS fills.
A song kept by hand is also forgiven: if it was in the sin bin or banned, it
isn't any more.

## Code

- [song-page.js](../web/js/song-page.js): the song menu, what its lists hold, the laser, the wheel and the buttons.
- [song-list.html](../web/softarc/song-list.html): draws a list round the wheel (smooth-list.js, as the
  playlists) and sends GO back to the main page.
- [song_page.py](../services/sources/spotify/song_page.py): `song_*` commands for the Spotify service.
- `ui-store.js` asks the song menu first about every laser movement.
  `immersive-mode.js` doesn't go full screen while the song menu has the laser.

## Spotify limits found while building it

- Artist albums come 10 at a time; `limit=50` is refused with "Invalid limit".
- An artist's top tracks are forbidden (403) to this app.
- Album tracks, track details and search all work.

## Still rough

- A song's work isn't found when an album spells the work differently from
  track to track.
- Album songs repeat the work's name ("Stella Natalis: I. …").
- The "go again" MOTS strip after a pause is still there, beside MORE OF THE
  SAME on the song menu.
