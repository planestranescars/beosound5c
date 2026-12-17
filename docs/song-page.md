# The song menu

An experiment (branch `feature/song-page`). It's a way from the song that's
playing to its album, its work, its artist and Keepers, with the laser,
like the rest of the BS5. The ideas behind it are in
[ideas-navigation.md](ideas-navigation.md).

## How it works

Move the laser past the top of the main menu. The arc's lines change to
the song's:

| Line | GO |
|---|---|
| MORE OF THE SAME | similar music after this song (MOTS, [more-of-the-same.md](more-of-the-same.md)) |
| THE ALBUM | opens its songs: play the album, keep the album, or play from a song |
| THE WORK | only for classical music: opens play the whole work, other recordings, or play from a part |
| *artist* | the first artist (the composer, for classical music): opens their albums |
| KEEP | the song goes into "BeoSound 5c · Keepers" |

- **The laser points and GO acts**, as in the main menu. The lines are
  further apart than the main menu's (up to 7 degrees instead of 5), so
  they're easier to hit.
- **Under the artwork**, three lines say what the line the laser is on is
  about and what GO will do. They replace the song's own title for as long
  as the laser is on a line.
- **Past the top of the song menu** is the song itself: GO pauses and plays,
  as on PLAYING.
- **Off the bottom of the song menu**, the main menu comes back. The bottom
  end of the laser doesn't go to full-screen PLAYING then: first the laser
  has to come back into the main menu.
- **Long lists** (an album's songs, the work's parts, other recordings, an
  artist's albums) open in the artwork's place. The wheel moves through
  them, GO plays, and RIGHT comes back out one level. Pointing the laser at
  another line closes the list.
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

- [song-page.js](../web/js/song-page.js): the song menu, its long lists, the laser, the wheel and the buttons.
- [song_page.py](../services/sources/spotify/song_page.py): `song_*` commands for the Spotify service.
- `ui-store.js` asks the song menu first about every laser movement.
  `immersive-mode.js` doesn't go full screen while the song menu has the laser.

## Spotify limits found while building it

- Artist albums come 10 at a time; `limit=50` is refused with "Invalid limit".
- An artist's top tracks are forbidden (403) to this app.
- Album tracks, track details and search all work.

## Still rough

- Long lists move one line per wheel step, with no acceleration.
- A song's work isn't found when an album spells the work differently from
  track to track.
- Album songs repeat the work's name ("Stella Natalis: I. …").
- The "go again" MOTS strip after a pause is still there, beside MORE OF THE
  SAME on the song menu.
