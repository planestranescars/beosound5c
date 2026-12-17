# The song page

An experiment (branch `feature/song-page`). It's a way from the song that's
playing to its album, its work, its artist and Keepers, without new buttons
or new meanings for the old ones. The ideas behind it are in
[ideas-navigation.md](ideas-navigation.md).

## How it works

On PLAYING, move the laser past the top of the menu. The song slides to the
right and a short list takes the space on the left:

| Line | GO |
|---|---|
| MORE OF THE SAME | similar music after this song (MOTS, [more-of-the-same.md](more-of-the-same.md)) |
| THE ALBUM | its songs: play the album, keep the album, or play from a song |
| THE WORK | only for classical music: play the whole work, other recordings, or play from a part |
| *artist* (up to two) | their albums, and from there an album's songs |
| KEEP | the song goes into "BeoSound 5c · Keepers" |

- The wheel moves through the list, GO acts or opens, and RIGHT comes back
  out, as in the Spotify lists. LEFT does nothing here.
- The line under the list says what GO will do.
- Moving the laser back down closes the page.
- The wheel on full-screen PLAYING still seeks; it's a list only while the
  page is open.
- It's for Spotify only. Other sources get full-screen PLAYING at the top of
  the laser, as before.

## Works

A track title names a work when the part before its first ": " is shared by
at least two tracks of the same album:

    Symphony No. 5 in C Minor, Op. 67: I. Allegro con brio
    Stella Natalis: IV. Only Heavenly Music

- "Play the whole work" plays its parts in album order as a list of tracks.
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

- [song-page.js](../web/js/song-page.js): the page, its levels, the wheel and the buttons.
- [song_page.py](../services/sources/spotify/song_page.py): `song_*` commands for the Spotify service.
- `immersive-mode.js` leaves the top end of the laser to the page: there,
  the song goes full screen at once instead of following the laser.

## Spotify limits found while building it

- Artist albums come 10 at a time; `limit=50` is refused with "Invalid limit".
- An artist's top tracks are forbidden (403) to this app.
- Album tracks, track details and search all work.

## Still rough

- Long album lists scroll one line per wheel step, with no acceleration.
- A song's work isn't found when an album spells the work differently from
  track to track.
- Track lines on an album repeat the work's name ("Stella Natalis: I. …").
