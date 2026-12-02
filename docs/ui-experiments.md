# UI experiments

Ideas for giving the interface the polish of a B&O product, and a record of
each one we try. Every experiment is its own commit, so any of them can be
taken out later without losing the rest.

## How we work

1. Pick an idea below and set its status to *trying*.
2. Build only that idea, in one commit on the `ui-experiments` branch. The
   message starts with its id: `UI-04: ...`.
3. Reload the kiosk and live with it for a while on the BS5.
4. Record the verdict and the commit in the log.

**Backing one out:** `git revert <commit>`, then reload the kiosk. Don't reset
or rebase: later experiments stay in place. If a later one builds on it, git
reports a conflict; note such links under *Needs*.

**Changing one that stays:** a follow-up commit with the same id (`UI-04b`).

**Statuses:** idea, trying, kept (judged on the BS5), done (built, nothing left
to do), backed out, dropped.

**Rules for every experiment**

- The laser and wheel are followed instantly. Only things the user isn't moving may ease.
- It must run smoothly on a Raspberry Pi, not only on a PC. No live blur.
- Nothing moves without a reason.
- 1024 x 768, read from across a room.
- No B&O fonts, logos or artwork. Anything bundled must be openly licensed.

## Overview

| Id | Idea | Effort | Gain | Needs | Status |
|---|---|---|---|---|---|
| UI-01 | PLAYING opens at once | small | high | | kept |
| UI-02 | Typeface | small | high | | kept |
| UI-03 | Menu selection without jumping | small | medium | UI-02 | kept |
| UI-04 | Menu that slides and dissolves | medium | medium | | kept |
| UI-05 | Colour | small | high | | kept |
| UI-06 | Drawn icons | small | medium | | trying |
| UI-07 | Artwork as light | medium | high | | trying |
| UI-08 | Composed PLAYING layout | medium | high | UI-02 | kept |
| UI-09 | Progress as a hairline arc | medium | medium | UI-05, UI-08 | kept |
| UI-10 | One motion language | medium | high | | idea |
| UI-11 | Volume as an instrument | medium | medium | UI-02, UI-05 | idea |
| UI-12 | Quiet standby and waking | medium | medium | UI-02, UI-10 | idea |
| UI-13 | Full screen soon after the laser rests | small | high | | kept |
| UI-14 | No hairline across the full-screen artwork | small | medium | | kept |
| UI-15 | Glide into full screen | small | high | UI-14 | kept |
| UI-16 | A finer pointer | small | high | UI-05 | done |
| UI-17 | The titles take turns | small | medium | UI-15 | kept |
| UI-18 | Pointer moves between the laser's steps | small | high | UI-16 | done |
| UI-19 | The beam shines in behind the artwork | small | high | UI-16, UI-18 | trying |
| UI-20 | Music video comes in once and stays, or the artwork does | small | high | | trying |
| UI-21 | Four full-screen views (chosen with the wheel until UI-23) | medium | high | UI-08, UI-09 | kept |
| UI-22 | The wheel seeks | medium | medium | UI-09 | kept |
| UI-23 | Layout and videos chosen in SYSTEM > Display | medium | high | UI-21 | trying |
| UI-24 | Cinema: one frame for cover and video | medium | high | UI-20, UI-21 | trying |
| UI-25 | An exact YouTube video goes before Spotify's own | medium | medium | UI-24 | backed out |
| UI-26 | YouTube, cast from a phone (VacuumTube) | large | high | UI-22, UI-24 | trying |
| UI-27 | Spotify's video within Cinema's frame | medium | high | UI-24, UI-26 | trying |
| UI-28 | Spotify's lists go round the wheel | small | low | | trying |
| UI-29 | GO opens a playlist, GO again plays it | small | low | | trying |
| UI-30 | Spotify's lists move as smoothly as the pointer | medium | medium | UI-28 | trying |
| UI-31 | Spotify's lists come to rest on a card | medium | medium | UI-30 | trying |
| UI-32 | Songs with a video are marked, learnt while listening | small | medium | UI-27 | trying |
| UI-33 | LEFT goes in: artists, more by this artist, the album | large | medium | UI-29 | replaced by UI-34 |
| UI-34 | LEFT turns a playlist's order; a big letter while spinning | medium | medium | UI-33 | trying |
| UI-35 | TIDAL, Apple Music, Plex, Jellyfin playlists as Spotify's | medium | medium | UI-28 to UI-34 | trying |

Suggested order: 01, 02, 05, 03, 06, 04, 10, 08, 07, 09, 11, 12. The typeface
and colours come early because everything after them is judged through them.
Before UI-08, make a mock-up at 1024 x 768.

## Ideas

### UI-01 PLAYING opens at once
**Now:** opening PLAYING took about 0.7 s: the text faded out and in, and the
artwork waited and then faded, even when both were already known. Leaving a
source page also restarted it and reloaded its data.
**Try:** show what is known immediately, and keep fades for real track changes.
Load artwork when the track changes, whichever view is open. Move source pages
with `moveBefore`, which keeps them running, and refresh their lists 2.5 s
after PLAYING opens.
**Judge:** does PLAYING feel instant? Do source pages still work when you come
back to them, and do new playlists still appear?

### UI-02 Typeface
**Now:** the CSS asks for Montserrat, but nothing supplies it. A machine
without it shows a fallback (Noto Sans on the PC this was written on).
**Try:** bundle an openly licensed typeface with real light and medium weights.
Compare two or three on the BS5 itself.
Chosen from four rendered side by side: Hanken Grotesk.
**Judge:** legible across the room? Do the thin weights hold up on this screen?

### UI-03 Menu selection without jumping
**Now:** the selected item snaps from hairline to bold, which changes its width.
**Try:** one weight throughout. Show selection with brightness and a small
glide towards the arc.
**Judge:** is the selected item still obvious while moving fast?

### UI-04 Menu that slides and dissolves
**Now:** the menu disappears and reappears instantly; transitions are switched
off in code.
**Try:** let it slide and dissolve with the hand as the laser enters the
PLAYING zone, and return the same way.
**Judge:** does it ever lag behind the hand?

### UI-05 Colour
**Now:** a blue-to-turquoise arc and a blurred blue pointer.
**Try:** warm white on true black with one restrained accent. Put the colours
in CSS variables in the same commit, so later experiments share them.
**Judge:** in daylight and in a dark room.

### UI-06 Drawn icons
**Now:** play state is shown with text characters.
**Try:** thin icons matching the weight of the typeface.

### UI-07 Artwork as light
**Now:** black around the artwork; its shadow can barely be seen.
**Try:** a very soft, dark wash of the album's colours behind it, changing
slowly with each track. Compute it once per track from a tiny copy of the
artwork and let a gradient do the rest.
**Judge:** does it stay subtle with loud covers? What does it cost on a Pi?

### UI-08 Composed PLAYING layout
**Now:** a centred card with boxed text below.
**Try:** larger, square-edged artwork; left-aligned title, artist and album in
a clear hierarchy; generous empty space.
**Judge:** long titles, missing artwork, classical tracks with many artists,
the full-screen mode, music videos and CD.

### UI-09 Progress as a hairline arc
**Now:** `1:02 / 3:20`.
**Try:** a hairline arc that echoes the wheel, with the time appearing on use.
**Judge:** players that can't report a position must look complete without it.

### UI-10 One motion language
**Now:** many different durations and curves.
**Try:** a few shared durations and one settling curve as CSS variables.
**Judge:** does it feel like one object?

### UI-11 Volume as an instrument
**Now:** a thick gradient arc.
**Try:** a fine arc with a large, light numeral that fades away.
**Judge:** is it readable at a glance while turning the wheel?

### UI-12 Quiet standby and waking
**Try:** a dim clock before the screen goes dark, and a slow fade on waking.
**Judge:** must never delay or swallow the first touch more than today.

### UI-13 Full screen soon after the laser rests
**Now:** PLAYING went full screen 30 s after the last laser or wheel movement.
It also started to on arrival, but the next laser step cancelled that.
**Try:** 1.5 s after the laser and wheel come to rest, while something plays
(`SETTLE_TIMEOUT` in `web/js/immersive-mode.js`).
**Judge:** is there time to read the menu before it goes? Does it flicker when
the laser is still?

### UI-14 No hairline across the full-screen artwork
**Now:** a thin black line appears across the artwork as it settles, about an
eighth up; once from a third in, once the full width. Only the first time: it
is gone when a music video has played over the artwork.
**Tried:** (14) hide the faded-out text panel, whose corner was there. Not it.
(14b) redraw the artwork once it has settled. Not it either.
**Try:** (14c) no zoom left at rest: lay the artwork out at its real size.
(14d) and no forced graphics layer, from the same rule in `hardware-input.js`.
To back out, revert 14d before 14c.
**Judge:** is the line gone on the BS5? Not reproducible headless.

### UI-15 Glide into full screen
**Was:** going full screen jumped; only leaving glided. A rule in
`hardware-input.js` that keeps the pointer immediate also caught the artwork.
**Done:** leave the artwork out of that rule, so the intended 0.6 s glide runs.

### UI-16 A finer pointer
**Was:** soft ellipses, judged clumsy.
**Try:** a point of light on the arc with a slim blue beam into the screen,
ending before the artwork.
**Judge:** easy to find from across the room? Right brightness in the dark?

### UI-17 The titles take turns
**Was:** going full screen, the title below the artwork and the one beside it
were both visible for a moment, overlapping the artwork; the same on leaving.
**Try:** one is gone before the other comes.

### UI-18 Pointer moves between the laser's steps
**Was:** the laser reports about 120 positions, 8 to 10 px apart on the arc. The
pointer jumped from one to the next and stood still in between.
**Try:** a spring towards the latest position, softer when steps come slowly
(`_movePointer` in `web/js/ui-store.js`). Selection, clicks and highlight still
follow the laser itself.
**Judge:** smooth? Does it feel attached to the hand, above all when flicked?

### UI-19 The beam shines in behind the artwork
**Was:** the beam lay over the artwork's edge, or had to end before it.
**Try:** on PLAYING, a longer beam that goes under the artwork and lights the
edge where it disappears (`_lightEdge` in `web/js/ui-store.js`).
**Judge:** does it look real while moving? Is the edge light too much or too
little on bright and dark covers?

## Parking lot

New ideas go here until they get an id.

- SYSTEM and other source pages don't use the new typeface or colours
  everywhere, and the pointer's beam reaches their text.

## Log

| Date | Id | Commit | Result |
|---|---|---|---|
| 2026-11-30 | | `cc06c08` | Baseline: the live folder before any experiment |
| 2026-11-30 | UI-01 | `6cac3b4` | Measured in headless Firefox 154 on the PC, 3 runs each. Artwork fully shown after 682-685 ms before, 5-16 ms after; text 382-384 ms before, 5-16 ms after; Spotify page reloads per visit 1 before, 0 after. Longest pause in drawing 20-33 ms before, 18-20 ms after, so the fades were the delay, not the reload. Wheel still works in a source page after three returns. Not yet tried on the BS5 or on a Pi. |
| 2026-11-30 | UI-01 | | On the BS5: "a heck of a lot snappier". Kept. |
| 2026-11-30 | UI-13 | `91df133` | Unit tests only so far. |
| 2026-11-30 | UI-13 | | On the BS5: 1.5 s is "much more natural". Kept. |
| 2026-11-30 | UI-14 | `69a413f` | Position matches the panel's corner; the line itself could not be reproduced headless. |
| 2026-11-30 | UI-14 | `e0298ac` | Not fixed on the BS5: backed out (`git revert 69a413f`). |
| 2026-11-30 | UI-14b | `d9dffeb` | Not yet seen on the BS5. |
| 2026-11-30 | UI-14b | `f64cde3` | Not fixed on the BS5: backed out (`git revert d9dffeb`). The user suspects the zoom. |
| 2026-11-30 | UI-14c | `3d64741` | Headless: at rest the artwork is unzoomed, on whole pixels; leaving still animates. Not yet seen on the BS5. |
| 2026-11-30 | UI-14d | `c098232` | Headless: at rest no transform, will-change auto; laser tracking and leaving still work. Not yet seen on the BS5. |
| 2026-11-30 | UI-15 | `7612361` | Headless: 492 to 595 px over 0.6 s, longest pause 20-23 ms; was a jump. Marked done at the user's request, before being seen on the BS5. |
| 2026-11-30 | UI-15 | | On the BS5: "smoooooooooothhhhh. Now it looks like a polished product." Kept. UI-13, 14c, 14d and 15 went upstream as PR #42. |
| 2026-11-30 | UI-14 | | On the BS5: the line is gone, with 14c, 14d and 15 loaded together, so which of them did it isn't known. Kept. |
| 2026-11-30 | UI-01 | | Sent upstream as PR #43. |
| 2026-11-30 | UI-04 | `d149c04` | Headless: gone in 0.4 s with the glide, back in 0.25 s, part way in step with the laser at both ends, longest pause 20-21 ms. The last degrees complete 3 before the stop. Not yet seen on the BS5. |
| 2026-11-30 | UI-02 | `7fab040` | Hanken Grotesk, 54 KB. Also used by the source pages, whose own layout is untouched. Not yet seen on the BS5. |
| 2026-11-30 | UI-03 | `359c55b` | Selected item brighter, 5 px towards the arc. Not yet seen on the BS5. |
| 2026-11-30 | UI-05 | `88a6758` | Warm white and champagne as CSS variables. Only the main page; the source pages keep their colours. Not yet seen on the BS5. |
| 2026-11-30 | UI-02 to UI-05 | | On the BS5: "nice in general". |
| 2026-11-30 | UI-04 | | On the BS5: "I love the laser menu dissolving", but the pointer came back too early. Kept. |
| 2026-11-30 | UI-04b | `aa1f893` | Headless: on return the items are there after 0.2 s, the pointer from 0.35 to 0.6 s, as the artwork arrives. Not yet seen on the BS5. |
| 2026-11-30 | UI-04b |  | On the BS5: pointer and menu still landed on top of the artwork. Replaced in part by UI-04c. |
| 2026-11-30 | UI-04c | `e1e44b3` | Headless: artwork in front throughout, clear of the menu 0.11 s after leaving starts (275 px; the arc ends at 220), in place after 0.35 s. Not yet seen on the BS5. |
| 2026-11-30 | UI-05 |  | On the BS5: blue is preferred for the pointer ("one thing that B&O got right"). |
| 2026-11-30 | UI-05b | `05614ab` | Blue as the accent for pointer and volume. Not yet seen on the BS5. |
| 2026-11-30 | UI-16, 16b | `34423ce`, `8be1df0` | Not yet seen on the BS5. |
| 2026-11-30 | UI-17 | `cd5ba9b` | Headless: below gone by 0.17 s, beside from 0.3 s; leaving, beside gone by 0.11 s, below from 0.2 s. Not yet seen on the BS5. |
| 2026-11-30 | UI-16 | | On the BS5: "pretty nice", but the pointer looks drawn and blanked as it moves. |
| 2026-11-30 | UI-18 | `677db1e` | Headless, before to after. 160 ms per step: still in 90% of frames to 5%, biggest jump 7.6 to 2.0 px. 80 ms: 79% to 2%, 10.3 to 2.7 px. 40 ms: 59% to 1%, 10.3 to 6.9 px. 16 ms: 2% both, 20.5 to 12.9 px. Cost: behind the laser by up to 10, 17, 21 and 43 px. Not yet seen on the BS5. |
| 2026-11-30 | UI-16, UI-18 | | On the BS5: "Now THAT's a pointer ... it's AWESOME now". Kept. |
| 2026-11-30 | UI-16c | `777878e` | Beam 180 px instead of 150, at the user's request. Ends about where the artwork begins (PLAYING in a five-item menu). Not rendered or seen on the BS5. |
| 2026-11-30 | UI-16, UI-18 | | On the BS5, after UI-16c: "pretty flipping A now". Done. |
| 2026-11-30 | UI-18 | | Sent upstream as PR #44, with the original pointer's look. |
| 2026-11-30 | UI-02, 03, 04c, 05b, 17 | | On the BS5: all kept. |
| 2026-11-30 | UI-08 | | Mock-up started. |
| 2026-11-30 | UI-08 | | Mock-up made. The user wants the pointer to go under the artwork. |
| 2026-11-30 | UI-19 | `e5500ab` | Headless: steady 60 frames a second while moving (longest pause 18-23 ms in 8 runs; one earlier run had a single 2 s pause, not repeated). Not yet seen on the BS5. |
| 2026-11-30 | UI-19 | | On the BS5: the beam changes length between pages; a constant, longer one is preferred. |
| 2026-11-30 | UI-19b | `16eb6e3` | 380 px everywhere. Headless: clear of the Spotify list, close to the last line of text on SYSTEM. Not yet seen on the BS5. |
| 2026-11-30 | UI-07 | | From the mock-up: the light from the cover is preferred to black; it also belongs with the pointer's light. |
| 2026-11-30 | UI-19 |  | On the BS5: the edge light isn't subtle enough; the blur around it looks strange. |
| 2026-11-30 | UI-19c | `efec6b0` | A hairline, no blur. Not yet seen on the BS5. |
| 2026-11-30 | UI-08, 06, 09 | `8b60231`, `f596d1d` | The layout from the mock-up, with the line always there, times on touch, drawn play state. Agreed while tired ("I think. I dunno"): ask again. Headless: at rest 56,84 600 px; longest pause in the glide 20-38 ms. Music video copy and CD not looked at. Not yet seen on the BS5. |
| 2026-11-30 | UI-07 | `2035466` | Two colours from a 12 px copy of the cover. Spotify's image server allows it. Not yet seen on the BS5 or on a Pi. |
| 2026-11-30 | UI-08 | | On the BS5: "Looking good", but the full-screen text to the right is partly behind the wheel. Hardly anything is visible right of the blue volume arc (centre 1146,384, radius 274). Mock-up of five layouts that keep clear of it. |
| 2026-12-01 | UI-08, 20 | | On the BS5: changing between artwork, video and zoomed video, and between layouts, is very distracting. The user likes all five mock-ups and can't decide; perhaps a choice later. |
| 2026-12-01 | UI-20 | `22e44b7` | Video off unless music_video.show is true in config.json. Not yet seen on the BS5. |
| 2026-12-01 | UI-08c, 08d, 09b | `9cf7f8b`, `baf1490`, `33cba11` | "Orbit" built: one text, under the artwork in both views, moving with it; progress around the wheel. Headless screenshots only; the glide wasn't timed. Not yet seen on the BS5. |
| 2026-12-01 | UI-21 | | The user prefers some of the other layouts, with the progress arc, and suggests the idle wheel for sticky views or for seeking. |
| 2026-12-01 | UI-21 | `cd6fbcd` | Four views. Headless: longest pause when changing 18-20 ms; artwork on whole pixels in each. How many wheel steps make a turn (3) is a guess. Not yet seen on the BS5. |
| 2026-12-01 | UI-21 | | On the BS5: all four liked, and the wheel is good enough. Kept. |
| 2026-12-01 | UI-09b | | On the BS5: the line sometimes goes backwards or jumps, and the dot isn't liked; a plain line would match the volume. |
| 2026-12-01 | UI-09c | `98dd0bb` | Spotify's reported position was steady, so the drawing was at fault. Headless screenshots and simulated tracks only. Not yet seen on the BS5. |
| 2026-12-01 | UI-20 | | The user wants YouTube videos whenever there is one, regardless of view, with one fitting overlay; and prefers the view with the text at the bottom (the kiosk had "edge" stored). |
| 2026-12-01 | UI-20b | `598343a` | Headless with generated test videos (16:9 and 4:3): no zoom, text where the edge view has it. Real YouTube streams, sync and long playing not tried. Spotify's own video overlay is unchanged. |
| 2026-12-01 | UI-20b | | On the BS5: paused during Spotify's own video, the YouTube video came up and repeated a few seconds. Returning to the UI on pause is wanted. |
| 2026-12-01 | UI-20c | `ffdffc0` | The old code fails the new test the same way (34 seeks in five minutes). Headless: a frozen clock holds the video and it goes on afterwards. Needs a restart for Spotify's part. Not yet seen on the BS5. |
| 2026-12-01 | UI-08, 19 | `76ae254` | On the BS5 with nothing playing: the edge light looked like a mark on the pointer, and there were dashes for text. UI-08e: an empty page. Headless screenshots only. |
| 2026-12-01 | UI-08, 20c | | On the BS5: "Oh it's perfect." The user wants the layout as a setting, and the wheel to seek. |
| 2026-12-01 | UI-23 | `5055de4` | Kept in display.json by the router (a hardened Pi's browser profile is in memory). Headless: choosing changes the shell at once. Needs a restart to be kept. Not yet seen on the BS5. |
| 2026-12-01 | UI-22 | `0a51659` | The D-Bus helper against a stand-in on a private bus; the wheel headless with the demo player. How far a step goes is a guess. Needs a restart. Not yet tried with the real Spotify or on the BS5. |
| 2026-12-01 | UI-22 | | On the BS5 with the real Spotify: "probably the best I have EVER seen EVER in any media player. It's so seamless." Kept. Idea: hear the music in short pieces while turning; not needed, it feels natural as it is. |
| 2026-12-01 | UI-08, 09, 21, 22, 23 | | "I'm happy with Playing now." Sent upstream as PR #45, on #36 and #42, without the typeface, colours, pointer, cover light and video changes. |
| 2026-12-01 | UI-20c | | On the BS5: after a pause the video started from its beginning, and it didn't follow seeks. One cause: an empty address with each pause. The other: a 913 s video of a whole sonata for one movement. |
| 2026-12-01 | UI-20d | `62a706a` | Headless with a video of the track's length: within 0.06 s playing, after a pause and after a seek, without reloading. Not yet seen on the BS5 with YouTube. |
| 2026-12-01 | UI-23 | | #45 now has today's layout as "classic", the default, drawn by upstream's own styles. Not on this branch. |
| 2026-12-01 | UI-20e | `95b60de` | On the BS5: the soft dark arc made the video look dirty on the right; only the innermost dark circle is wanted. Not yet seen on the BS5. |
| 2026-12-01 | UI-20f | `1b5c055` | At the user's request, the fade above the words is gone as well. Not yet seen on the BS5. |
| 2026-12-01 | UI-20 | | On the BS5: the video still changes the layout with each track, and clashes with the cover's fade; unsure about the hard edges. The change of shape is the problem: the video comes some seconds after the song. |
| 2026-12-01 | UI-24 | `6145b6a` | Headless: the words are identical to the pixel with and without a video. The glide into it wasn't timed. Needs a restart (a new layout name). Not yet seen on the BS5. |
| 2026-12-01 | UI-24 | `456af44` | On the BS5: Cinema liked so far, not yet with a video. Found on the way: songs picked from a playlist had no track id, so a pause would have restarted their video. |
| 2026-12-01 | UI-24 | | On the BS5: videos in Cinema look awesome. The wash beside the cover is a weird block of colour, above all with a black border. |
| 2026-12-01 | UI-24b | `fd0f314` | Headless with a bordered, a white, a two-part and a photographic cover. Not yet seen on the BS5. |
| 2026-12-01 | UI-25 | `510d0a6` | The user prefers it, without a fixed wait. Unit tests and simulated runs only. Needs a restart. Not yet seen on the BS5. |
| 2026-12-01 | UI-25 | | On the BS5: Spotify was killed for lack of memory (7.3 GB PC) while skipping through tracks; perhaps two videos at once. Open. |
| 2026-12-01 | UI-22b, 20g | `9741af9`, `388bdf0` | On the BS5: after seeking the video lagged more with each try and then vanished (why isn't known), and a seek flew to near the end. Spotify's position is exact. Headless replay: within 0.2 s a second after each seek. Not yet seen on the BS5. |
| 2026-12-01 | UI-22b | `cab9623` | Backed out: the seek speed was almost perfect, and the jump to 206.5 s is unexplained. Don't change it without evidence. |
| 2026-12-01 | UI-20g | | On the BS5: video sync and seeking seem fixed. |
| 2026-12-01 | UI-20h | `da7726d` | From the log: two videos started with the position unknown; one was 8 s off when it left. Unit tests only. Not yet seen on the BS5. |
| 2026-12-01 | UI-26 | | VacuumTube tried on this PC: casting works; position and length exact; a seek landed exactly, 2 s to load; about 1.2 GB. |
| 2026-12-01 | UI-26 | `bad5c0f` | Step 1, the source, without placing its window. Unit tests, and the D-Bus helper with stand-ins. Not yet run with the real app. |
| 2026-12-01 | UI-26 | `dc147bc` | On the BS5: step 1 works great. Step 2, its window in the frame: tried in a separate headless GNOME 50.1 with stand-in windows (placing, circle, hiding, giving back). Needs logging out and in. Not yet with the real app. |
| 2026-12-01 | UI-26 | | On the BS5, with the window in the frame: "working perfectly". Seeking needs a lot of turning in a long video: the step doesn't grow with the length. Open. |
| 2026-12-01 | UI-27 | `b50e629` | Assumes that Spotify centres a 16:9 video on 1024 x 768. Tried in a separate headless GNOME 50.1 with a stand-in. Needs logging out and in, and a restart. Not yet with the real Spotify. |
| 2026-12-01 | UI-27 | `9a6c5e7` | On the BS5: the picture sat at the wrong height. Read from Spotify: its picture area is 1008 x 672 at 8,8, with the player bar below; a 4:3 video is 1004 x 752 at 10,-48, so 1004 x 672 of it is visible. Now read for each video. Tried in a separate headless GNOME with a 4:3 and a 16:9 stand-in: exact to the edge. A 16:9 video's real place not yet read. |
| 2026-12-01 | UI-25 | `6582c89` | Backed out: Spotify's video is preferred wherever it exists, now that it fits the frame. |
| 2026-12-01 | UI-27 | `6582c89` | Read from Spotify: it slides 56 px when its controls come and go, and a wide video has its bars inside the rectangle read. Measured until it stands still, and followed. Headless GNOME: exact. Assumes 16:9 for videos wider than their box; a snapshot can check it. Not yet seen on the BS5. |
| 2026-12-01 | UI-27 | `fe0cf04` | On the BS5: "seems good". From the log: three videos framed at 8,100 1008 x 567; once the whole window for 3.6 s first; flashes after skips. Both fixed (fail on the old code). The picture itself not yet checked with a snapshot. Spotify (2 GB) was killed for memory again at 21:25, while VS Code started. |
| 2026-12-01 | UI-28 | `8ec6cc8` | On the BS5: the Spotify list is weird, not a smooth arc, and over the seek line. It was a V, not an arc. Now a circle round the wheel, 18 degrees a card, upright, smaller further out; nearest 340 px from the wheel's middle. Only Spotify: the other lists keep theirs. Headless with made-up playlists. The counter moved to the top left. Not yet seen on the BS5. |
| 2026-12-01 | UI-28 | `c16a9a2` | Found on the way, old: after going back the list stayed dimmed. |
| 2026-12-01 | UI-29 | `d3d2d47` | GO played a playlist at once, which the user never expects. The second GO plays the playlist as before (shuffled if shuffle is on), or from the track chosen once the wheel has turned. Headless. Not yet seen on the BS5. |
| 2026-12-01 | UI-28, 29 | | On the BS5: "it's great". Scrolling isn't as smooth as the pointer, and the list stops between cards. |
| 2026-12-01 | UI-30 | `4a7289e` | The track list built every card anew in each frame. Headless, before to after, for the same turns: cards built 903 to 3 (slow), 936 to 10, 227 to 12; unevenness of the movement 0.99 to 0.18 (slow), 0.67 to 0.11; frames without movement 14% to 0. Names are one weight now, and wrap the same whatever their size. Not yet seen on the BS5. |
| 2026-12-01 | UI-31 | `b87704a` | It stopped beside a card for a second and then jumped. Simulated: on a card within 0.6 s, no halt first; after a fast turn on to the next card rather than back. A slow stop less than half past a card, or a step every 0.5 s, still drifts back, up to 0.3 of a card. The pull costs some evenness in a slow turn (0.18 to 0.34). The wheel's speeds are guesses. Not yet seen on the BS5. |
| 2026-12-02 | UI-27 | | Snapshot on the BS5 (A Thousand Kisses Deep): in place, but a film-shaped video (2.39:1) kept Spotify's bars (73 px above and below), its title showed over the top one, and a small video was framed for a few seconds before full screen. |
| 2026-12-02 | UI-27 | `35930b0` | The picture's shape read from snapshots of the frame, two alike needed (the real snapshot reads 2.39); a video under a third of the window is never framed. Unit tests and that snapshot only. Helper restarted; not yet seen with a film-shaped video. |
| 2026-12-02 | UI-27 | | On the BS5 (a 2.35:1 video): framed without bars or title, from a snapshot. But it lay at the top of the frame, 140 px above the words: "too high". |
| 2026-12-02 | UI-27 | `6578b18` | In the middle of the frame from top to bottom, still from the left. Extension version 7: needs logging out and in. Not tried in the headless GNOME; not yet seen on the BS5. |
| 2026-12-02 | UI-27 | `a23794b` | After logging in Spotify's page wasn't visible to accessibility tools, so no video was seen. run-on-pc.sh now switches them on first. On the BS5 after a Spotify restart: a 16:9 video framed cleanly. The middle for a film's shape not yet seen. |
| 2026-12-02 | UI-32 | `00d09a8` | Spotify doesn't say which songs have a video; spotify-overlay.py keeps those it sees in web/json/spotify_videos.json and the list marks them. Unit tests; headless with made-up songs. Needs the helper restarted. Not yet seen on the BS5. |
| 2026-12-02 | UI-33 | `60c04c8`, `dc30fae` | The user's idea, to try for feel. Playlists now keep artists and album ids (fetched again once). Two settings to try at the end of the playlists: LEFT again for the album, artists by photo or cover. Photos come from Spotify's Web API with the service's token; not tried for real. Headless with made-up playlists. Not yet seen on the BS5. |
| 2026-12-02 | UI-34 | `0921da0` | The user didn't want settings at the end of the playlists, and a long playlist takes long to scroll to either end. LEFT now turns the order: As added, Newest first (the playlist backwards: Spotify's order, so a reordered list isn't by date), A–Z, By artist; on the same song, remembered for each playlist. The album step and the setting cards are gone; artists by photo. A letter over the playlist's card while turning fast (over 5 cards a second) in A–Z or By artist. Unit tests; headless with made-up playlists. Not yet seen on the BS5. |
| 2026-12-02 | UI-34 | `4b40630` | On the BS5: liked. The order's name under the counter was in a weird place; now larger, above the playlist's card. Headless only. |
| 2026-12-02 | UI-34 | `21b5489` | On the BS5: why a counter at the top as well? Now the order, and "14 of 312", sit under the opened playlist's name; no counter in the corner, also among the playlists. Headless only. |
| 2026-12-02 | UI-35 | `0d4c882` | The user asked for all four. The Spotify list's code is now browse-list.js; each page keeps only what is its own (Spotify: shuffle, video marks, artist photos). All four services already play from a chosen song. Their songs keep only joined artist names, so a duet is an artist of its own; artists shown by covers. Headless with made-up playlists on all five pages. None of the four is set up on this PC, so not seen for real. |
| 2026-12-02 | UI-34 | `ed3e2cd`, `fe079f3` | On the BS5: opening a playlist first showed no order; only after RIGHT then LEFT. The page had come back with the playlist open by an old way of its own (removed; it opens as GO does now). The playlist's name now white and bold like the order. Headless, reloading the page with a playlist open. |
| 2026-12-02 | UI-24 | `1d1a21f` | On the BS5 a film-shaped YouTube video (2.39:1, Kalandra, My Kingdom) lay at the top of the frame. Now in its middle from top to bottom, as Spotify's own (UI-27). The stream is 640 x 268: YouTube's only file with sound and picture together is 360p. Not yet seen on the BS5. |
