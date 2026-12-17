/**
 * The song page: what you can do with the song that plays.
 *
 * On PLAYING, move the laser past the top of the menu: the song slides
 * across and a short list takes the space it leaves.
 *
 *   MORE OF THE SAME   similar music after this song
 *   THE ALBUM          its songs; play it, or keep it
 *   THE WORK           classical: the whole work, or other recordings
 *   <ARTIST>           their albums
 *   KEEP               into Keepers
 *
 * The wheel moves, GO acts or opens, RIGHT comes back out (as in the
 * Spotify lists), the laser back down closes it. One line under the list
 * says what GO will do. Spotify only, for now (song_page.py answers).
 */
(function () {
    'use strict';

    const OPEN_ANGLE = 202;    // laser past PLAYING by this much: open
    const CLOSE_ANGLE = 200;   // and back below this: closed
    const SHOWN = 7;           // lines of a list on screen at once

    let open = false;
    let levels = [];           // [{ head, items, sel, wide }]
    let info = null;           // song_info for infoUri
    let infoUri = '';
    let loading = null;        // the promise of song_info
    let el = null;

    // ── Service ──

    async function ask(command, params = {}) {
        const resp = await fetch(`${AppConfig.spotifyServiceUrl}/command`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ command, ...params }),
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok || data.status === 'error') throw new Error(data.message || `HTTP ${resp.status}`);
        return data;
    }

    // The router has the track as a bare id, or as its URI
    const trackUri = () => {
        const id = window.uiStore?.mediaInfo?.track_id || '';
        if (id.startsWith('spotify:track:')) return id;
        return /^[A-Za-z0-9]{22}$/.test(id) ? `spotify:track:${id}` : '';
    };

    function eligible() {
        const s = window.uiStore;
        return !!s && s.activeSource === 'spotify'
            && s.currentRoute === 'menu/playing'
            && !!s.mediaInfo?.title && s.mediaInfo.title !== '—'
            && !window.EmulatorBridge?.isInEmulator;
    }

    // ── Words ──

    const minutes = ms => `${Math.max(1, Math.round((ms || 0) / 60000))} min`;
    const songs = n => `${n} song${n === 1 ? '' : 's'}`;
    const parts = n => `${n} part${n === 1 ? '' : 's'}`;

    // ── Levels ──

    function songLevel() {
        const items = [];
        items.push({
            label: 'More of the same',
            hint: info?.mots ? 'On now' : 'GO: similar music after this song',
            run: async item => {
                item.hint = 'Starting…'; draw();
                await ask('mots', trackUri() ? { uri: trackUri() } : {});
                item.hint = 'On now';
            },
        });
        if (info?.album) {
            const a = info.album;
            items.push({
                label: 'The album',
                hint: [a.name, a.year, songs(a.total || info.album_tracks)].filter(Boolean).join(' · '),
                run: () => openAlbum(a.id),
            });
        }
        if (info?.work) {
            const w = info.work;
            items.push({
                label: 'The work',
                hint: `${w.name} · ${parts(w.parts.length)} · ${minutes(w.duration_ms)}`,
                run: () => push(workLevel(w, info.album)),
            });
        }
        for (const artist of (info?.artists || []).slice(0, 2)) {
            items.push({
                label: artist.name,
                hint: 'GO: their albums',
                run: () => openArtist(artist),
            });
        }
        items.push({
            label: info?.kept ? 'Kept' : 'Keep',
            hint: info?.kept ? 'In Keepers' : 'GO: put it in Keepers',
            run: async item => {
                if (!trackUri()) return;
                item.hint = 'Keeping…'; draw();
                await ask('song_keep', { uris: [trackUri()] });
                item.label = 'Kept'; item.hint = 'In Keepers';
                if (info) info.kept = true;
            },
        });
        if (!info) items.splice(1, 0, { label: '…', hint: 'Looking it up', run: null });
        return { head: 'This song', items, sel: 0, top: true };
    }

    function trackItems(tracks, play) {
        const now = trackUri();
        return tracks.map((t, i) => ({
            label: t.label || `${t.number || i + 1}. ${t.title}`,
            hint: t.uri === now ? 'Playing now' : 'GO: play from here',
            now: t.uri === now,
            run: () => play(t, i),
        }));
    }

    async function openAlbum(id) {
        const level = { head: 'The album', items: [{ label: '…', hint: 'Looking it up' }], sel: 0, wide: true };
        push(level);
        const { album, tracks } = await ask('song_album', { id });
        if (levels[levels.length - 1] !== level) return;
        level.head = album.name;
        const uris = tracks.map(t => t.uri);
        level.items = [
            { label: 'Play the album', hint: `From the first song · ${songs(tracks.length)}`,
              run: () => play({ context_uri: album.uri }) },
            { label: 'Keep the album', hint: `All ${songs(tracks.length)} into Keepers`,
              run: async item => {
                  item.hint = 'Keeping…'; draw();
                  const r = await ask('song_keep', { uris });
                  item.label = 'Kept'; item.hint = `${songs(r.kept || 0)} in Keepers`;
              } },
            ...trackItems(tracks, t => play({ context_uri: album.uri, uri: t.uri })),
        ];
        const now = level.items.findIndex(i => i.now);
        level.sel = now >= 0 ? now : 0;
        draw();
    }

    function workLevel(w, album) {
        const uris = w.parts.map(p => p.uri);
        return {
            head: w.name, wide: true, sel: 0,
            items: [
                { label: 'Play the whole work', hint: `From ${w.parts[0].part} · ${minutes(w.duration_ms)}`,
                  run: () => play({ uris }) },
                { label: 'Other recordings', hint: 'GO: other performances of it',
                  run: () => openRecordings(w, album) },
                ...trackItems(w.parts.map(p => ({ ...p, label: p.part })),
                              (t, i) => play({ uris: uris.slice(i) })),
            ],
        };
    }

    async function openRecordings(w, album) {
        const level = { head: 'Other recordings', items: [{ label: '…', hint: 'Searching Spotify' }], sel: 0, wide: true };
        push(level);
        const { recordings } = await ask('song_recordings',
            { work: w.name, composer: w.composer, album_id: album?.id });
        if (levels[levels.length - 1] !== level) return;
        level.items = recordings.map(r => ({
            // Who plays it, and when: the album name says little
            label: [r.performers[0] || r.album, r.year].filter(Boolean).join(' · '),
            hint: [r.this ? 'This recording' : r.album, parts(r.parts)].join(' · '),
            now: r.this,
            run: () => play({ album_id: r.album_id, work: w.name }, 'song_play_work'),
        }));
        if (!level.items.length) level.items = [{ label: 'None found', hint: '' }];
        draw();
    }

    async function openArtist(artist) {
        const level = { head: artist.name, items: [{ label: '…', hint: 'Looking it up' }], sel: 0, wide: true };
        push(level);
        const { albums } = await ask('song_artist', { id: artist.id });
        if (levels[levels.length - 1] !== level) return;
        level.items = albums.map(a => ({
            label: a.name, hint: [a.year, a.total && songs(a.total)].filter(Boolean).join(' · '),
            run: () => openAlbum(a.id),
        }));
        if (!level.items.length) level.items = [{ label: 'None found', hint: '' }];
        draw();
    }

    async function play(params, command = 'song_play') {
        const item = current();
        if (item) { item.hint = 'Starting…'; draw(); }
        await ask(command, params);
        if (item) item.hint = 'Playing';
    }

    // ── Drawing ──

    function ensureEl() {
        if (el) return el;
        el = document.createElement('div');
        el.id = 'song-page';
        el.innerHTML = '<div class="sp-head"></div><div class="sp-list"></div><div class="sp-hint"></div>';
        document.body.appendChild(el);
        return el;
    }

    const current = () => {
        const level = levels[levels.length - 1];
        return level?.items[level.sel];
    };

    function draw() {
        if (!el) return;
        const level = levels[levels.length - 1];
        if (!level) return;
        el.classList.toggle('sp-wide', !!level.wide);
        el.querySelector('.sp-head').textContent =
            levels.length > 1 ? `‹ ${level.head}` : level.head;
        const first = Math.max(0, Math.min(level.sel - Math.floor(SHOWN / 2), level.items.length - SHOWN));
        const list = el.querySelector('.sp-list');
        list.replaceChildren(...level.items.slice(first, first + SHOWN).map((item, i) => {
            const line = document.createElement('div');
            line.className = 'sp-item';
            line.classList.toggle('sp-sel', first + i === level.sel);
            line.classList.toggle('sp-now', !!item.now);
            line.textContent = item.label;
            return line;
        }));
        list.classList.toggle('sp-more-above', first > 0);
        list.classList.toggle('sp-more-below', first + SHOWN < level.items.length);
        el.querySelector('.sp-hint').textContent = current()?.hint || '';
    }

    /** The song's own list again, on the same line if it's still there. */
    function refreshTop() {
        const was = current()?.label;
        levels = [songLevel()];
        const at = levels[0].items.findIndex(i => i.label === was);
        if (at >= 0) levels[0].sel = at;
        draw();
    }

    function push(level) {
        levels.push(level);
        draw();
    }

    // ── Opening and closing ──

    function load(force) {
        const uri = trackUri();
        if (!force && uri && uri === infoUri && (info || loading)) return;
        infoUri = uri;
        info = null;
        const mine = loading = ask('song_info', uri ? { uri } : {})
            .then(data => { if (loading === mine) info = data; })
            .catch(e => console.warn('[SONG-PAGE] song_info:', e.message))
            .finally(() => {
                if (loading !== mine) return;
                loading = null;
                if (open && levels.length === 1) refreshTop();
            });
    }

    function show() {
        if (open) return;
        open = true;
        ensureEl();
        load(false);
        levels = [songLevel()];
        draw();
        document.body.classList.add('song-page-open');
        window.MotsOffer?.close();
    }

    function hide() {
        if (!open) return;
        open = false;
        document.body.classList.remove('song-page-open');
    }

    /** The laser is where the page lives: the top zone, for a Spotify song. */
    function claims(angle) {
        return angle >= CLOSE_ANGLE && eligible();
    }

    function onWheelChange() {
        const angle = window.uiStore?.wheelPointerAngle ?? 180;
        if (!open && angle >= OPEN_ANGLE && eligible()) show();
        else if (open && (angle < CLOSE_ANGLE || !eligible())) hide();
    }

    // ── Wheel and buttons ──

    function handleNav(data) {
        if (!open) return false;
        const level = levels[levels.length - 1];
        if (!level) return true;
        const step = data.direction === 'clock' ? 1 : -1;
        level.sel = Math.max(0, Math.min(level.items.length - 1, level.sel + step));
        draw();
        return true;
    }

    function handleButton(button) {
        if (!open) return false;
        if (button === 'go') {
            const item = current();
            if (item?.run) {
                Promise.resolve(item.run(item))
                    .catch(e => { item.hint = `Didn't work: ${e.message}`; })
                    .finally(draw);
            }
            return true;
        }
        if (button === 'right') {
            if (levels.length > 1) { levels.pop(); draw(); }
            return true;
        }
        return button === 'left';   // nothing yet, but not the previous song
    }

    document.addEventListener('bs5c:wheel-change', onWheelChange);
    document.addEventListener('bs5c:media-update', () => {
        // A new song: the top of the page is about it
        if (trackUri() && trackUri() !== infoUri) {
            load(true);
            if (open && levels.length === 1) refreshTop();
        }
    });

    window.SongPage = {
        claims, handleNav, handleButton,
        isOpen: () => open,
        show, hide,
    };
})();
