"""
Spotify Connect control via the Web API.

For network players that can't consume Spotify ShareLinks (BlueSound, HEOS,
WiiM), the BS5c drives the speaker's *built-in* Spotify Connect receiver
through the Spotify Web API instead of handing a share URI to the player:
enumerate Connect devices, pick the target, and start/transfer playback there.

Requires Spotify Premium (Connect control is Premium-only) and the target
speaker logged into the same Spotify account. Reuses the source's existing
PKCE OAuth token (scopes user-read/modify-playback-state are already granted).

EXPERIMENTAL — not yet validated against real hardware / a Premium account.
"""

import asyncio
import json
import logging
import time

import aiohttp

log = logging.getLogger('beo-source-spotify')

API = "https://api.spotify.com/v1"


DEFAULT_BLOCK = 60   # seconds to leave Spotify alone after a 429 without Retry-After
WAKE_TIMEOUT = 3     # seconds to wait for an inactive device to take over playback
WAKE_POLL = 0.5
TOKEN_RETRY_INTERVAL = 30   # seconds between new tokens fetched because of a 401


class SpotifyUnavailable(Exception):
    """Spotify didn't answer, which says nothing about what is playing."""


class SpotifyConnect:
    is_local = False        # see spotify_local.py
    _blocked_until = 0.0
    _next_token_retry = 0.0

    @property
    def blocked(self) -> bool:
        """True while Spotify has told us to stop asking (429)."""
        return time.monotonic() < self._blocked_until

    def _block(self, retry_after):
        try:
            seconds = max(1, int(retry_after))
        except (TypeError, ValueError):
            seconds = DEFAULT_BLOCK
        self._blocked_until = time.monotonic() + seconds
        log.warning("Spotify Web API: too many requests; not asking again for %d s "
                    "(until %s)", seconds,
                    time.strftime("%H:%M:%S", time.localtime(time.time() + seconds)))

    def __init__(self, auth, preferred_name: str = "", strict: bool = False):
        """strict: use only preferred_name, never another device."""
        self._auth = auth
        self._strict = strict and bool(preferred_name)
        self._preferred = (preferred_name or "").strip().lower()
        self._device_id = None
        self._device_active = False
        self._session = None

    def _get_session(self):
        # Reuse one session for the service lifetime instead of opening a fresh
        # one per request (correct but wasteful — one TCP handshake each call).
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session

    async def close(self):
        if self._session is not None and not self._session.closed:
            await self._session.close()

    async def _req(self, method: str, path: str, *, params=None, body=None):
        """Return (status, parsed_json_or_None). Never raises. While blocked,
        answers 429 without asking Spotify. If Spotify refuses the access
        token (401), asks once more with a new one."""
        status, data, token = await self._send(method, path, params, body)
        if status == 401 and time.monotonic() >= self._next_token_retry:
            # Not for every request: a new token may be refused as well.
            self._next_token_retry = time.monotonic() + TOKEN_RETRY_INTERVAL
            log.warning("Spotify refused the access token; getting a new one")
            self._auth.reject_token(token)
            status, data, _ = await self._send(method, path, params, body)
        return status, data

    async def _send(self, method, path, params, body):
        """One request: (status, parsed_json_or_None, token used)."""
        if self.blocked:
            return 429, None, None
        try:
            token = await self._auth.get_token()
        except Exception as e:
            log.warning("Spotify Connect: no token: %s", e)
            return 0, None, None
        try:
            async with self._get_session().request(
                method, f"{API}{path}", params=params, json=body,
                headers={"Authorization": f"Bearer {token}"},
                timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status == 429:
                    self._block(resp.headers.get("Retry-After"))
                text = await resp.text()
                data = None
                if text:
                    try:
                        data = json.loads(text)
                    except ValueError:
                        data = None
                return resp.status, data, token
        except Exception as e:
            log.warning("Spotify Connect %s %s failed: %s", method, path, e)
            return 0, None, token

    async def list_devices(self) -> list:
        status, data = await self._req("GET", "/me/player/devices")
        if status != 200 or not data:
            log.warning("Spotify Connect: couldn't list devices (HTTP %s)", status)
            return []
        return data.get("devices", [])

    async def resolve_device_id(self, refresh: bool = False):
        """Pick the target Connect device: preferred name > active > first.
        With ``strict``, the preferred name or nothing: an app that is still
        starting isn't listed yet, and the music must not go elsewhere.

        A device only appears here when it's awake and Connect-visible, so an
        offline speaker resolves to None (caller surfaces 'no active device')."""
        if self._device_id and not refresh:
            return self._device_id
        devices = await self.list_devices()
        chosen = None
        if self._preferred:
            chosen = next((d for d in devices
                           if self._preferred in (d.get("name") or "").lower()), None)
        if not chosen and not self._strict:
            chosen = next((d for d in devices if d.get("is_active")), None)
        if not chosen and devices and not self._strict:
            chosen = devices[0]
        self._device_id = chosen.get("id") if chosen else None
        self._device_active = bool(chosen and chosen.get("is_active"))
        if self._device_id:
            log.info("Spotify Connect target: %s", chosen.get("name"))
        else:
            log.warning("Spotify Connect: no available device "
                        "(is the speaker on and logged into Spotify?)")
        return self._device_id

    async def play(self, context_uri=None, uris=None, offset=None,
                   expected_uri=None) -> bool:
        """Start playback of a context (playlist) or explicit track URIs on the
        target device. offset is a 0-based track index within the context.
        expected_uri is the requested track.

        In a context the track is named by URI when it's known: the desktop app
        answers 204 to a position deep in Liked Songs (700 of 1981, say), then
        loads nothing and greys out its controls. Position is the fallback."""
        device_id = await self.resolve_device_id(refresh=True)
        if not device_id:
            return False
        if not self._device_active:
            await self._wake(device_id)
        body = {}
        if context_uri:
            body["context_uri"] = context_uri
        if uris:
            body["uris"] = uris
        if context_uri and expected_uri:
            body["offset"] = {"uri": expected_uri}
        elif offset is not None:
            body["offset"] = {"position": int(offset)}
        status, _ = await self._req(
            "PUT", "/me/player/play", params={"device_id": device_id}, body=body)
        return status in (200, 202, 204)

    async def _wake(self, device_id) -> bool:
        """Make device_id the active device before asking it to play.

        The Spotify desktop app accepts a play request while it isn't the
        active device and then does nothing: it stays paused on the old track
        with its controls greyed out until someone presses play in the app.
        Transferring playback to it first makes the play request take."""
        status, _ = await self._req(
            "PUT", "/me/player", body={"device_ids": [device_id], "play": False})
        if status not in (200, 202, 204):
            log.warning("Spotify Connect: transfer to the device failed (HTTP %s)", status)
            return False
        deadline = time.monotonic() + WAKE_TIMEOUT
        while True:
            for d in await self.list_devices():
                if d.get("id") == device_id and d.get("is_active"):
                    log.info("Spotify Connect: device is now active")
                    self._device_active = True
                    return True
            if time.monotonic() >= deadline:
                log.warning("Spotify Connect: device still not active after transfer")
                return False
            await asyncio.sleep(WAKE_POLL)

    async def _transport(self, method: str, path: str, **params) -> bool:
        device_id = await self.resolve_device_id()
        if not device_id and self._strict:
            return False   # without an id it would act on whatever is active
        if device_id:
            params["device_id"] = device_id
        status, _ = await self._req(method, path, params=params or None)
        return status in (200, 202, 204)

    async def next(self) -> bool:
        return await self._transport("POST", "/me/player/next")

    async def previous(self) -> bool:
        return await self._transport("POST", "/me/player/previous")

    async def pause(self) -> bool:
        return await self._transport("PUT", "/me/player/pause")

    async def resume(self) -> bool:
        return await self._transport("PUT", "/me/player/play")

    async def seek(self, position_ms: int, uri: str) -> bool:
        return await self._transport("PUT", "/me/player/seek", position_ms=str(position_ms))

    @staticmethod
    def _track(item: dict) -> dict:
        album = item.get("album") or {}
        images = album.get("images") or []
        return {
            "title": item.get("name", ""),
            "artist": ", ".join(a.get("name", "") for a in item.get("artists", [])),
            "album": album.get("name", ""),
            "artwork": images[0]["url"] if images else "",
            "uri": item.get("uri", ""),
            "duration_ms": item.get("duration_ms"),
            "artist_ids": [a.get("id") for a in item.get("artists", []) if a.get("id")],
        }

    async def add_to_queue(self, uri: str) -> bool:
        """Append one track to the end of the target device's queue."""
        return await self._transport("POST", "/me/player/queue", uri=uri)

    async def search_tracks(self, query: str, limit: int = 10, offset: int = 0) -> list:
        """Track search. Returns the same dicts as currently_playing (with
        ``artist_ids``), or [] if Spotify didn't answer."""
        status, data = await self._req("GET", "/search", params={
            "q": query, "type": "track", "limit": str(limit), "offset": str(offset)})
        if status != 200 or not data:
            return []
        items = (data.get("tracks") or {}).get("items") or []
        return [self._track(t) for t in items if t]

    async def queue(self):
        """Return ``(current_uri, [upcoming tracks])``, or None."""
        status, data = await self._req("GET", "/me/player/queue")
        if status != 200 or not data:
            return None
        current = data.get("currently_playing") or {}
        return current.get("uri", ""), [self._track(t) for t in data.get("queue") or [] if t]

    async def currently_playing(self):
        """Return the current track dict from the Web API, or None if nothing
        is playing. Raises SpotifyUnavailable if Spotify didn't say."""
        asked_at = time.monotonic()
        status, data = await self._req("GET", "/me/player")
        answered_at = time.monotonic()
        if status not in (200, 204):
            raise SpotifyUnavailable(f"HTTP {status}")
        if not data:
            return None
        return {
            **self._track(data.get("item") or {}),
            "is_playing": bool(data.get("is_playing")),
            "position_ms": data.get("progress_ms"),
            # When position_ms was true: about halfway through the round trip.
            "read_at": (asked_at + answered_at) / 2,
            # The playlist or album it plays from. When autoplay has taken
            # over, this stays the one that ran out.
            "context_uri": (data.get("context") or {}).get("uri"),
            "repeat_state": data.get("repeat_state"),
            "shuffle_state": data.get("shuffle_state"),
        }

    # ── More of the same (mots.py) ──

    async def player_context(self):
        """``{"uri", "context_uri", "repeat_state", "shuffle_state"}`` from
        the Web API, or None. The Spotify app here reports tracks over D-Bus,
        which doesn't say what they play from."""
        status, data = await self._req("GET", "/me/player")
        if status != 200 or not data:
            return None
        return {
            "uri": (data.get("item") or {}).get("uri", ""),
            "context_uri": (data.get("context") or {}).get("uri"),
            "repeat_state": data.get("repeat_state"),
            "shuffle_state": data.get("shuffle_state"),
        }

    async def play_from(self, context_uri, uri=None, position_ms=0) -> bool:
        """Play ``context_uri`` (at ``uri``, if given) from ``position_ms``."""
        device_id = await self.resolve_device_id(refresh=True)
        if not device_id:
            return False
        # Wake an inactive device first, where this client knows how
        # (the desktop-app fix in play()); without it, play as before.
        wake = getattr(self, "_wake", None)
        if wake and not getattr(self, "_device_active", True):
            await wake(device_id)
        body = {"context_uri": context_uri}
        if uri:
            body["offset"] = {"uri": uri}
        if position_ms:
            body["position_ms"] = max(0, int(position_ms))
        status, _ = await self._req(
            "PUT", "/me/player/play", params={"device_id": device_id}, body=body)
        return status in (200, 202, 204)

    async def set_repeat(self, state: str) -> bool:
        """``off``, ``context`` or ``track``."""
        return await self._transport("PUT", "/me/player/repeat", state=state)

    async def set_shuffle(self, enabled: bool) -> bool:
        return await self._transport("PUT", "/me/player/shuffle",
                                     state="true" if enabled else "false")

    async def find_playlist(self, name: str):
        """Id of the user's playlist called ``name``, or None."""
        params = {"limit": "50", "offset": "0"}
        for _ in range(20):   # 1000 playlists
            status, data = await self._req("GET", "/me/playlists", params=params)
            if status != 200 or not data:
                return None
            for pl in data.get("items") or ():
                if pl and pl.get("name") == name:
                    return pl.get("id")
            if not data.get("next"):
                return None
            params["offset"] = str(int(params["offset"]) + 50)
        return None

    async def create_playlist(self, name: str, description: str = ""):
        """Id of a new private playlist, or None."""
        status, data = await self._req("POST", "/me/playlists", body={
            "name": name, "public": False, "description": description})
        if status not in (200, 201) or not data:
            log.warning("Spotify: couldn't create playlist %r (HTTP %s)", name, status)
            return None
        return data.get("id")

    async def replace_items(self, playlist_id: str, uris: list) -> bool:
        status, _ = await self._req("PUT", f"/playlists/{playlist_id}/items",
                                    body={"uris": list(uris)})
        return status in (200, 201)

    async def add_items(self, playlist_id: str, uris: list) -> bool:
        status, _ = await self._req("POST", f"/playlists/{playlist_id}/items",
                                    body={"uris": list(uris)})
        return status in (200, 201)

    async def delete_playlist(self, playlist_id: str) -> bool:
        """Take one of the user's playlists out of their library: for a
        playlist of their own, that deletes it. Needs playlist-modify-public."""
        status, _ = await self._req("DELETE", "/me/library",
                                    params={"uris": f"spotify:playlist:{playlist_id}"})
        return status == 200

    async def remove_items(self, playlist_id: str, uris: list) -> bool:
        status, _ = await self._req("DELETE", f"/playlists/{playlist_id}/items",
                                    body={"items": [{"uri": u} for u in uris]})
        return status == 200
