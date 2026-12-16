"""More of the same, in the Spotify source (Connect mode). See mots.py.

The service calls:
  _mots_init()                 from __init__
  _start_mots(uri)             the "mots" command
  _mots_leave()                the user chose music of their own
  _mots_note(reading)          every Connect reading, after it is handled
  _mots_track_changed(track)   a new track is shown (poll or skip)
  _mots_label(uri)             the mode the PLAYING view shows
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time

import mots
from lib.source_base import _action_ts_ctx

log = logging.getLogger('beo-source-spotify')


class MotsMixin:
    # Until _mots_init: nothing of MOTS happens (tests that build the service
    # without __init__ see the service as it was)
    _mots_ready = False
    _mots = None
    _mots_mode = None
    _mots_mode_uri = None

    def _mots_init(self):
        conf_dir = os.getenv('BS5C_CONFIG_DIR', '/etc/beosound5c')
        self._mots_state_path = os.path.join(conf_dir, 'spotify_mots.json')
        self._mots_taste_path = os.path.join(conf_dir, 'spotify_taste.db')
        self._mots_taste = None
        self._mots_ids = self._mots_load()   # mots_playlist, keepers_playlist, seed
        self._mots = None            # {'seed', 'restore'} while in MOTS
        self._mots_mode = None       # mode of the track playing…
        self._mots_mode_uri = None   # …which is this one
        self._mots_meta = ("", "")   # its title, artist
        self._mots_now = None        # last reading: uri, pos, dur, at, playing
        self._mots_no_vote = set()   # ends that aren't votes (PREV, our own skips)
        self._mots_lock = asyncio.Lock()
        self._mots_ready = True

    # ── Persistence ──

    def _mots_load(self):
        try:
            with open(self._mots_state_path) as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _mots_save(self):
        tmp = self._mots_state_path + '.tmp'
        try:
            with open(tmp, 'w') as f:
                json.dump(self._mots_ids, f)
            os.replace(tmp, self._mots_state_path)
        except OSError as e:
            log.warning("MOTS: can't save %s: %s", self._mots_state_path, e)

    @property
    def _taste(self):
        if self._mots_taste is None:
            try:
                self._mots_taste = mots.TasteStore(self._mots_taste_path)
            except Exception as e:
                log.warning("MOTS: no taste store at %s: %s", self._mots_taste_path, e)
                return None
        return self._mots_taste

    # ── Playlists ──

    async def _mots_playlist(self, key, name, description, fresh=False):
        """Id of one of our playlists: remembered, found by name, or made."""
        if not fresh and self._mots_ids.get(key):
            return self._mots_ids[key]
        pid = await self._connect.find_playlist(name)
        if not pid:
            pid = await self._connect.create_playlist(name, description)
            if pid:
                log.info("MOTS: created playlist %r", name)
        if pid:
            self._mots_ids[key] = pid
            self._mots_save()
        return pid

    @property
    def _mots_can_delete(self):
        granted = getattr(getattr(self, 'auth', None), 'granted_scope', None) or ''
        return 'playlist-modify-public' in granted.split()

    async def _mots_set_seed(self, seed):
        """A MOTS playlist holding only ``seed``. Its id, or None.

        A new playlist each time, when the old one can be deleted: the Spotify
        app keeps its own copy of a playlist it has played, and after a change
        it plays the old copy for anything from 2 to 20 seconds. A playlist it
        has never seen it fetches whole. Without the scope to delete, the one
        playlist is reused rather than left to pile up."""
        if self._mots_can_delete:
            pid = await self._connect.create_playlist(mots.MOTS_PLAYLIST_NAME,
                                                      mots.MOTS_PLAYLIST_DESCRIPTION)
            # Once more on a dropped connection: the fallback may play stale
            if pid and (await self._connect.add_items(pid, [seed])
                        or await self._connect.add_items(pid, [seed])):
                old = self._mots_ids.get('mots_playlist')
                self._mots_ids['mots_playlist'] = pid
                self._mots_save()
                if old and old != pid:
                    self._spawn(self._mots_delete(old), name="mots_delete")
                return pid
            if pid:
                self._spawn(self._mots_delete(pid), name="mots_delete")
            log.warning("MOTS: couldn't make a new playlist; reusing the last one")
        for fresh in (False, True):   # the remembered one may have been deleted
            pid = await self._mots_playlist('mots_playlist', mots.MOTS_PLAYLIST_NAME,
                                            mots.MOTS_PLAYLIST_DESCRIPTION, fresh)
            if pid and await self._connect.replace_items(pid, [seed]):
                return pid
            if not pid or self._connect.blocked:
                break
        log.warning("MOTS: couldn't put the seed in the playlist "
                    "(is playlist-modify-private granted? Log in again at /setup)")
        return None

    async def _mots_delete(self, pid):
        if not await self._connect.delete_playlist(pid):
            log.warning("MOTS: couldn't delete the old playlist %s", pid)

    async def _mots_keepers(self, uri, add):
        for fresh in (False, True):
            pid = await self._mots_playlist('keepers_playlist', mots.KEEPERS_PLAYLIST_NAME,
                                            mots.KEEPERS_PLAYLIST_DESCRIPTION, fresh)
            if not pid:
                break
            ok = await (self._connect.add_items(pid, [uri]) if add
                        else self._connect.remove_items(pid, [uri]))
            if ok:
                log.info("MOTS: %s Keepers: %s", "added to" if add else "removed from", uri)
                return True
            if self._connect.blocked:
                break
        if add and self._taste:
            self._taste.unkeep(uri)   # try again when it next plays through
        return False

    @property
    def _mots_uri(self):
        pid = self._mots_ids.get('mots_playlist')
        return f"spotify:playlist:{pid}" if pid else None

    # ── Starting and leaving ──

    async def _start_mots(self, seed=None, action_ts=None):
        """More of the same from ``seed``, or from what plays now.

        The track that plays now carries on where it is; afterwards
        Spotify's autoplay takes over."""
        if not self._connect_mode:
            # go-librespot and Sonos can play Spotify's own track radio
            seed = seed or self._last_track_uri
            return await self._play_track_radio(seed, action_ts=action_ts)
        seed = seed or self._connect_track_uri or self._last_track_uri
        if not seed or not seed.startswith("spotify:track:"):
            log.warning("MOTS: nothing to start from (%r)", seed)
            return False
        reading = self._connect_position()
        position = reading[0] if reading and self._connect_track_uri == seed else 0
        async with self._mots_lock:
            pid = await self._mots_set_seed(seed)
            if not pid:
                return False
            if self._mots:
                restore = self._mots.get('restore')
            else:
                now = await self._connect.player_context() or {}
                restore = {'repeat': now.get('repeat_state')}
            log.info("MOTS: more of the same from %s at %d s", seed, position // 1000)
            self._artist_run = None
            self._mots = {'seed': seed, 'restore': restore}
            self._mots_ids['seed'] = seed
            self._mots_save()
            self.state = "playing"
            await self.register("playing", auto_power=True)
            self._start_polling()
            # No offset: the Spotify app may still hold the playlist's last
            # seed, and then loads nothing for a song it doesn't see in it.
            # The playlist holds only the seed anyway.
            ok = await self._connect.play_from(f"spotify:playlist:{pid}",
                                               position_ms=position)
            if not ok:
                log.error("MOTS: Spotify didn't start the playlist")
                self._mots = None
                await self._revert_failed_play()
                return False
            # Repeat would play the seed for ever instead of autoplay
            if not await self._connect.set_repeat("off"):
                log.warning("MOTS: couldn't turn repeat off")
            self._mots_set_mode(seed, mots.SEED)
            # It plays now. The last reading may say paused (GO paused it to
            # get here), and posting that would show paused until a poll.
            if reading and self._connect_reading and self._connect_reading.get("uri") == seed:
                self._connect_reading = {**self._connect_reading, "is_playing": True,
                                         "position_ms": position,
                                         "read_at": time.monotonic()}
                self._connect_shown_playing = True
        await self._mots_repost()
        return True

    async def _mots_leave(self):
        """The user chose music of their own: MOTS is over."""
        if not self._mots:
            return
        restore = self._mots.get('restore') or {}
        self._mots = None
        log.info("MOTS: left")
        repeat = restore.get('repeat')
        if repeat and repeat != 'off':
            self._spawn(self._connect.set_repeat(repeat), name="mots_restore_repeat")

    # ── What plays ──

    def _mots_set_mode(self, uri, mode):
        self._mots_mode_uri, self._mots_mode = uri, mode

    def _mots_label(self, uri):
        """``"mots"``, ``"autoplay"`` or ``""``, for the PLAYING view."""
        if self._mots:
            return "mots"
        if uri and uri == self._mots_mode_uri and self._mots_mode == mots.AUTOPLAY:
            return "autoplay"
        return ""

    async def _mots_repost(self):
        reading = self._connect_reading
        if reading and reading.get("uri") == self._connect_track_uri:
            await self._connect_post(reading, "update")

    def _mots_note(self, reading):
        """Remember where the track is, to judge how it ended."""
        if self._mots_ready and reading and reading.get("uri"):
            self._mots_now = {
                "uri": reading["uri"], "pos": reading.get("position_ms"),
                "dur": reading.get("duration_ms"), "at": reading.get("read_at") or time.monotonic(),
                "playing": reading.get("is_playing", False),
                "title": reading.get("title", ""), "artist": reading.get("artist", ""),
            }

    def _mots_final_position(self, now):
        if not now or now["pos"] is None:
            return None
        pos = now["pos"]
        if now["playing"]:
            pos += (time.monotonic() - now["at"]) * 1000
        return min(pos, now["dur"] or pos)

    def _mots_no_vote_for(self, uri):
        if self._mots_ready and uri:
            self._mots_no_vote.add(uri)

    async def _mots_track_changed(self, track):
        """A new track is shown: count the last one, place the new one."""
        if not self._mots_ready:
            return
        before, self._mots_now = self._mots_now, None
        self._spawn(self._mots_handle_change(before, dict(track)), name="mots_change")

    async def _mots_handle_change(self, before, track):
        _action_ts_ctx.set(0.0)   # a background task: see _poll_loop
        async with self._mots_lock:
            if before and before["uri"] != track.get("uri"):
                await self._mots_vote(before)
            await self._mots_place(track)

    async def _mots_vote(self, before):
        uri = before["uri"]
        if uri in self._mots_no_vote:
            self._mots_no_vote.discard(uri)
            return
        mode = self._mots_mode if uri == self._mots_mode_uri else None
        if mode not in mots.VOTING or not self._taste:
            return
        result = mots.outcome(self._mots_final_position(before), before["dur"])
        if not result:
            return
        actions = self._taste.vote(uri, result, learning=mode in mots.LEARNING,
                                   title=before.get("title", ""),
                                   artist=before.get("artist", ""))
        log.info("MOTS: %s %s — %s (%s)", result, before.get("title") or uri,
                 before.get("artist", ""), mode)
        if actions["benched"]:
            log.info("MOTS: benched %s", before.get("title") or uri)
        if actions["banned"]:
            log.info("MOTS: banned %s for good", before.get("title") or uri)
        if actions["keep"]:
            await self._mots_keepers(uri, add=True)
        if actions["drop"]:
            await self._mots_keepers(uri, add=False)

    async def _mots_place(self, track):
        uri = track.get("uri")
        if not uri:
            return
        if "context_uri" in track:
            context = track["context_uri"]
        else:
            # The app here reports tracks without what they play from
            try:
                now = await self._connect.player_context()
            except Exception as e:
                log.warning("MOTS: can't ask what plays: %s", e)
                now = None
            context = now.get("context_uri") if now else None
        mots_uri = self._mots_uri
        if self._mots and context and context != mots_uri:
            await self._mots_leave()   # something else was started, elsewhere
        elif not self._mots and mots_uri and context == mots_uri:
            # Started before a restart, or from the Spotify app
            self._mots = {'seed': self._mots_ids.get('seed'), 'restore': None}
        mode = mots.classify(context, uri, mots_uri=mots_uri,
                             seed_uri=(self._mots or {}).get('seed'),
                             playlists=self.playlists,
                             user_id=getattr(self, '_user_id', None))
        changed_label = self._mots_label(uri)
        self._mots_set_mode(uri, mode)
        if self._mots_label(uri) != changed_label:
            await self._mots_repost()
        if mode in mots.LEARNING and self._taste and self._taste.blocked(uri):
            log.info("MOTS: skipping %s — %s (in the sin bin)",
                     track.get("title") or uri, track.get("artist", ""))
            self._mots_no_vote_for(uri)
            if uri == self._connect_track_uri:
                await self._next()
