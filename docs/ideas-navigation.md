# Navigation ideas: getting around music on the BS5

Draft for discussion, 16 December 2026. Not a plan yet.

The problem: from a song, it's hard to get to its album, to the rest of the
work, or to put an album into a playlist. This matters most for classical
music, where the thing you think in is the *work*, not the track.

The constraint matters as much as the problem: the BS5's clean, quiet screen
and few controls are one of its main strengths. Every idea below is judged by
what it costs in controls and in clutter, not only by what it adds.

## 1. What the controls do now

| Control | Menus and lists | Now Playing (full screen) |
|---|---|---|
| Laser arc | picks a menu item | brings the menu back |
| Wheel | moves through the list | moves through the song (seek) |
| GO | opens / plays | pause / play; while the MOTS offer shows: MOTS |
| LEFT / RIGHT | sort order / back | previous / next song |
| Volume wheel | volume | volume |

MOTS added two meanings on Now Playing: GO during the five-second offer, and
the wheel resuming a paused song. Both are visible (the pill) or natural
(moving a paused song plays it), but they're the limit of what that screen can
take without becoming a puzzle.

### Rules worth keeping

1. **One meaning per control per screen.** A second meaning only while it is
   shown on screen (as the MOTS pill does), never as a hidden gesture.
2. **No long presses, double presses or chords.** Nobody finds them, and on a
   wheel-and-button device they are easy to trigger by accident.
3. **New ways of moving go into lists, not into buttons.** The BS5 is good at
   lists on an arc. A new "place" is a new list, reached the way every list
   is: GO to open, RIGHT to come back.
4. **Now Playing stays calm.** At most one transient element at a time.

## 2. The spare end of the laser

The laser has a zone beyond each end of the menu. The BS5 used the top one
for SHOWING (video from a TV) and the bottom one for PLAYING. This menu has no
SHOWING, so both ends lead to PLAYING today (`immersive-mode.js`,
`constants.js`: `topOverlayStart` 160, `bottomOverlayStart` 200). **The top
zone is free.**

A place for "the song that plays": move the laser past the top of the menu
and a page about the current song slides in, the way PLAYING slides in at the
bottom. Inside it, the usual list rules: the wheel moves, GO acts, the laser
back down leaves. Nothing on it needs a new button meaning.

```
  ▲ laser to the top
  ┌──────────────────────────────────────────┐
  │  Stella Natalis: III. Cantus Triquetrus   │
  │  Karl Jenkins                             │
  │                                           │
  │    More of the same                       │
  │  ▸ The album      Stella Natalis          │
  │    The work       Stella Natalis, 9 parts │
  │    The composer   Karl Jenkins            │
  │    Keep           → Keepers               │
  └──────────────────────────────────────────┘
  ▼ laser down: back to PLAYING
```

Why it's good:

- **It's visible and physical.** The laser's position is always on screen; a
  place at the end of its travel is found by moving it, not by knowing a
  gesture. It's how the BS5 already works.
- **It takes load off Now Playing.** MOTS could move here, and the go-again
  pill and the paused-wheel resume could go. GO on PLAYING goes back to just
  pause and play, and the wheel to just seeking (section 3, option A).
- **It's where ideas 1 to 3 and 4 live**, as lines in one list instead of
  choices squeezed into a pill.

Points to settle:

- **Habit.** If you reach PLAYING by pushing the laser up, the top zone would
  now open this page instead. Which end does your hand go to?
- **SHOWING later.** If video (YouTube, a TV) ever wants the top zone back, the
  page needs another home, for example as the first item of the menu.
- **Name.** In the BS5's style, one word in capitals: MORE, ABOUT, THIS?
- **Not playing.** With nothing playing it has nothing to say: the zone could
  do nothing, or show the last song.

> **Built as a first version** (2026-12-17, branch `feature/song-page`):
> version B below, as the song page. See [song-menu.md](song-menu.md).
> Screenshots of it: `sp-*.png` in [ideas-navigation/](ideas-navigation/).

### Overnight experiments (screenshots)

I drove the real UI in a headless browser and mocked up both versions. The
pictures are in [ideas-navigation/](ideas-navigation/).

**Finding 1: the top zone isn't quite free in practice.** Resting the laser on
PLAYING already slides the screen to full Now Playing (UI-13), so you rarely
get as far as the zone above it. Anything placed there competes with that
slide. Either version below has to start from *full* Now Playing.

**Version A, actions on the arc.** On full Now Playing, the arc's labels turn
into the actions for this song, the artwork stays in the middle, and the
lines under it preview what GO would do.

| Arc with actions | "The work" chosen | "The album" chosen |
|---|---|---|
| ![](ideas-navigation/tools-1-arc.png) | ![](ideas-navigation/tools-2-work.png) | ![](ideas-navigation/tools-album.png) |

**Version B, Playing slides across** (your idea). Moving the laser up on full
Now Playing slides the artwork and title to the right and a little smaller;
the actions appear in the space it leaves on the left, with one line saying
what GO will do. Moving the laser back down slides it home.

| Full Now Playing | Slid across | "The work" chosen |
|---|---|---|
| ![](ideas-navigation/slide-0-full.png) | ![](ideas-navigation/slide-2-mots.png) | ![](ideas-navigation/slide-4-work.png) |

What I think after seeing them:

- **B reads better.** The artwork never jumps, the song stays the subject, and
  the list is plainly "things about this song". In A the arc's labels change
  meaning in place, which is easy to miss and could be confused with the main
  menu.
- **B's preview line works.** One short line ("GO: play the whole work from
  part I") answers "what happens if I press?", so the list items can stay one
  or two words.
- **Five items is the most it should have.** More of the same, The album, The
  work (only for classical), The artist or composer, Keep.
- **If B is built, the MOTS pill can go.** MOTS becomes the first line of the
  list, and GO on Now Playing goes back to plain pause and play. The badge
  while MOTS is on would stay, in the same top-right corner
  ([fixed-full.png](ideas-navigation/fixed-full.png)).

## 3. What the wheel on Now Playing is for

Seeking inside a three-minute song is rare. It earns its place for:

- YouTube and other video (finding a moment),
- long classical movements, live recordings, podcasts, DJ mixes,
- coming back to the bit you were listening to.

Three ways to go:

| Option | Wheel on Now Playing | Good | Bad |
|---|---|---|---|
| A. Keep it | always seeks | simple, already built | wastes the best control on a rare job |
| B. Seek only where it pays | seeks for video, and for tracks over ~8 min; otherwise does what C says | the wheel does what matters per content | two behaviours on one screen: you have to know which |
| C. Seek only when paused | paused: seeks (and plays on, as now); playing: walks to neighbours (idea 3) | "pause to edit time" is easy to explain, and pausing already shows ❚❚ | you can't nudge forward without a pause first |

Leaning: **C**, if idea 3 happens; **A** otherwise. B looks clever but breaks
rule 1.

## 4. The ideas, elaborated

### Idea 1: Up a level, as a list (the plain one)

LEFT and RIGHT are taken on Now Playing (previous and next), so the way up
starts from a song, in the browser or in the pill.

- On a song card, **GO opens** a short list instead of playing at once:
  *Play this song · The album · The work · The artist · Add to…*. GO on the
  first item plays, as today. Costs one extra GO for the common case, which is
  a real price.
- Cheaper variant: GO still plays, and the **five-second pill** (the MOTS one)
  gains a second choice the wheel moves between: *More of the same · Album ·
  Work*. GO takes the one showing. Nothing changes if you ignore it.

Data: album and artist are on every Spotify track. "The work" needs idea 4.

Verdict: the pill variant is cheap, uses a pattern we already have, and fixes
"get to the album from a track" today. Best first step.

### Idea 2: Add to playlist without menus (the collecting tray)

While the five-second pill shows, one more choice: *Keep*, which adds the song,
or with the album card the whole album, to Keepers or to a playlist chosen once
in the config page ("collect into: Classical"). A small counter appears in the
corner for a moment: "Classical · 214".

No tray to manage, no new screen. Spotify's playlist permission is already
granted.

Verdict: small, useful, fits the pill. Later: choosing the target playlist
from the BS5 itself (a list, rule 3).

### Idea 3: Walking sideways (neighbours of what plays)

The idea: from what plays, step to its neighbours along one dimension at a
time. For classical: other recordings of this work, the next movement, the
next work by this composer, the same performers in something else.

Without new controls it's a **list**, not a mode: a "Neighbours" entry
(reached from the pill, or from the menu while something plays) opens a list
of cards grouped by dimension:

```
  THIS WORK        Symphony No. 5 · Karajan 1962 · Rattle 2002 · Nézet-Séguin
  THIS COMPOSER    Symphony No. 6 · Symphony No. 7 · Piano Concerto No. 5
  THESE PLAYERS    Berliner Philharmoniker: Brahms 1 · Mahler 5
  THIS ALBUM       I. Allegro con brio · II. Andante con moto · …
```

LEFT already turns a playlist's sort order in the browser; here it would turn
the dimension. The wheel moves along it, GO plays, RIGHT goes back.

If option C (section 3) is taken, the wheel on Now Playing while playing could
step straight to the next neighbour, without opening the list. That is the
"radio tuning" idea below, and it's the riskiest part.

Data: album, artist and the artist's albums come from Spotify's Web API (check
which endpoints development-mode apps still get; Spotify cut several in 2024
and 2025). Work and other recordings need idea 4.

Verdict: the list is safe and fits the browser. The wheel-on-Now-Playing
version is a separate decision.

### Idea 4: The work as the unit, for classical

Spotify stores classical music as tracks on albums. The work is only in the
title: "Stella Natalis: IV. Only Heavenly Music", "Symphony No. 5 in C Minor,
Op. 67: I. Allegro con brio". Two ways to recover it:

1. **From the titles.** Text before the last colon is the work, after it the
   movement (Roman numerals, "No. 2"). Works for most major-label releases.
   No network.
2. **From MusicBrainz** (open data, CC0). Each Spotify track has an ISRC; the
   MusicBrainz API turns an ISRC into a recording, the recording links to its
   work, and the work to its composer and its parent work (movement → work).
   It also lists other recordings of the same work, which Spotify search can
   then find. Limit: one request per second, so look up once and cache in the
   taste database. Coverage is good for well-known repertoire, patchy for
   obscure releases: fall back to the titles.

With works known:

- A playlist can be shown **by work**: one card per work, movements inside.
  GO plays the work, all movements in order, even if the playlist holds only
  one movement.
- "This work" in idea 3 becomes possible: other performances side by side,
  each card showing conductor, orchestra and year, like LPs on a shelf.
- Keepers could keep the work, not the movement.
- MOTS from a movement could play the rest of the work first, then autoplay.

Verdict: the most valuable idea for classical, and it needs no controls at
all; it changes what the lists contain. The title rule alone is a good first
step.

### Idea 5: Radio tuning

Turning the wheel jumps between neighbouring songs at their middle, a second
or two of each, like tuning between stations; stopping lands on one.

Allowed: Spotify plays, we only start and skip. But:

- each step is a Web API play request, so fast turning hits Spotify's rate
  limit; it would need a deliberate, slow detent (one step per click),
- the MOTS votes must be switched off while tuning, or every step is a skip,
- the Spotify app takes a second or two to start a song, so it would feel
  sluggish compared with a real tuner.

Verdict: charming, but technically fragile and it overloads the wheel.
Park it.

### Idea 6: A map of your taste

The laser sweeps across composers or artists laid out by similarity, brighter
where you listen more, from Keepers and the votes. Similarity from Last.fm or
ListenBrainz (open data).

Verdict: lovely to look at, big to build, and it's a new kind of screen, not
a list. Later, if ever.

## 5. A possible order

1. **Pill with choices** (idea 1, cheap variant): *More of the same · Album*.
   Fixes "track → album" with no new controls.
2. **Works from titles** (idea 4.1): playlists by work, GO plays a whole work.
3. **Collect** (idea 2): *Keep* in the pill, a target playlist in the config.
4. **MusicBrainz works** (idea 4.2): other recordings of a work.
5. **Neighbours list** (idea 3) once 4 exists.
6. Decide the wheel on Now Playing (section 3) with all of that in hand.

With the top zone (section 2), steps 1 and 3 become lines on that page
instead of choices in the pill, and MOTS's go-again moves there too.

## 6. Questions for the morning

- The top of the laser for a page about the current song (section 2): does
  your hand reach PLAYING from the top or the bottom?
- If not the top zone: is one extra choice in the pill acceptable, or does the
  pill have to stay a single yes/no?
- For classical, is "play the whole work" the main wish, or "find another
  recording of this work"?
- Where should collected albums go: Keepers, or a playlist of your choosing?
- Wheel on Now Playing: keep seeking (A), or seek only when paused (C)?
