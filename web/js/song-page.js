/**
 * The song menu: what you can do with the song that plays.
 *
 * Move the laser past the top of the main menu and the arc's lines become
 * the song's:
 *
 *   MORE OF THE SAME   similar music after this song
 *   THE ALBUM          its songs; play it, or keep it
 *   THE WORK           classical: the whole work, or other recordings
 *   <ARTIST>           their albums
 *   KEEP               into Keepers
 *
 * The laser points, GO acts. Under the artwork, three lines say what GO
 * will do. Past the top of the song menu is the song itself (GO pauses, as
 * on PLAYING); off its bottom, the main menu comes back.
 *
 * Long lists (an album's songs, other recordings, an artist's albums) open
 * in the artwork's place: the wheel moves, GO plays, RIGHT comes back out.
 * Pointing at another line closes the list.
 *
 * Spotify only, for now: song_page.py answers the questions.
 */
(function () {
    'use strict';

    const ENTER_ANGLE = 200;   // laser past the main menu's top: in (its overlay)
    const EXIT_ANGLE = 160;    // past the song menu's bottom: out
    const MAX_STEP = 7;        // degrees between lines; more than the main menu's 5
    const SPAN = 38;           // the lines stay inside EXIT_ANGLE..200
    const SHOWN = 7;           // lines of a long list on screen at once

    let active = false;        // the song menu is on the arc
    let holdBottom = false;    // just left at the bottom: no full screen there yet
    let items = [];            // the song menu's lines
    let sel = -1;              // the line the laser is on; -1 past the top
    let levels = [];           // the long list open now, and the ones it came from
    let info = null;           // song_info for infoUri
    let infoUri = '';
    let loading = null;
    let panel = null;          // the long list
    let preview = null;        // the three lines under the artwork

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
            && !!s.mediaInfo?.title && s.mediaInfo.title !== '—'
            && !window.EmulatorBridge?.isInEmulator;
    }

    // ── Words ──

    const minutes = ms => `${Math.max(1, Math.round((ms || 0) / 60000))} min`;
    const songs = n => `${n} song${n === 1 ? '' : 's'}`;
    const parts = n => `${n} part${n === 1 ? '' : 's'}`;

    // ── The song menu ──

    function songItems() {
        const list = [];
        list.push({
            label: 'MORE OF THE SAME',
            title: 'More of the same',
            detail: 'Similar music after this song, chosen by Spotify',
            go: info?.mots ? 'On now' : 'GO starts it',
            run: async item => {
                item.go = 'Starting…'; showPreview();
                await ask('mots', trackUri() ? { uri: trackUri() } : {});
                item.go = 'On now';
            },
        });
        if (info?.album) {
            const a = info.album;
            list.push({
                label: 'THE ALBUM',
                title: a.name,
                detail: [a.artist.split(', ').slice(0, 2).join(', '), a.year,
                         songs(a.total || info.album_tracks)].filter(Boolean).join(' · '),
                go: 'GO opens it',
                run: () => openAlbum(a.id),
            });
        }
        if (info?.work) {
            const w = info.work;
            list.push({
                label: 'THE WORK',
                title: w.name,
                detail: `${w.composer} · ${parts(w.parts.length)} · ${minutes(w.duration_ms)}`,
                go: 'GO opens it: the whole work, or other recordings',
                run: () => openLevel(workLevel(w, info.album)),
            });
        }
        // The first artist only: for classical music, the composer. A long
        // name would run off the screen's edge, as the menu's are right-aligned.
        for (const artist of (info?.artists || []).slice(0, 1)) {
            const name = artist.name.toUpperCase();
            list.push({
                label: name.length > 18 ? `${name.slice(0, 17).trim()}…` : name,
                title: artist.name,
                detail: 'Their albums',
                go: 'GO opens them',
                run: () => openArtist(artist),
            });
        }
        list.push({
            label: 'KEEP',
            title: info?.kept ? 'Kept' : 'Keep',
            detail: 'BeoSound 5c · Keepers',
            go: info?.kept ? 'It’s in Keepers' : 'GO puts it in Keepers',
            run: async item => {
                if (!trackUri()) return;
                item.go = 'Keeping…'; showPreview();
                await ask('song_keep', { uris: [trackUri()] });
                item.title = 'Kept'; item.go = 'It’s in Keepers';
                if (info) info.kept = true;
            },
        });
        return list;
    }

    const step = () => Math.min(MAX_STEP, SPAN / Math.max(1, items.length));
    const angleOf = i => 180 + ((items.length - 1) / 2 - i) * step();

    function indexAt(angle) {
        const half = step() / 2;
        return items.findIndex((_, i) => Math.abs(angle - angleOf(i)) <= half);
    }

    // arcs.js declares it with const: not on window in the browser
    const arcsLib = () => (typeof arcs !== 'undefined' ? arcs : window.arcs);

    function drawArc() {
        const container = document.getElementById('menuItems');
        if (!container || !arcsLib()) return;
        container.querySelectorAll('.song-item').forEach(el => el.remove());
        const radius = window.uiStore?.menu?.radius || 1000;
        items.forEach((item, i) => {
            const el = document.createElement('div');
            el.className = 'list-item song-item';
            el.textContent = item.label;
            const p = arcsLib().getArcPoint(radius, 20, angleOf(i));
            Object.assign(el.style, {
                position: 'absolute', left: `${p.x - 100}px`, top: `${p.y - 25}px`,
                width: '100px', height: '50px',
            });
            el.classList.toggle('selectedItem', i === sel);
            container.appendChild(el);
        });
    }

    function highlight() {
        const els = document.querySelectorAll('#menuItems .song-item');
        if (els.length !== items.length) { drawArc(); return; }   // the menu was redrawn
        els.forEach((el, i) => el.classList.toggle('selectedItem', i === sel));
    }

    function setItems() {
        const was = items[sel]?.label;
        items = songItems();
        if (was) {
            const at = items.findIndex(i => i.label === was);
            if (at >= 0) sel = at;
        }
        drawArc();
        showPreview();
    }

    // ── The three lines under the artwork ──

    function ensurePreview() {
        if (preview) return preview;
        preview = document.createElement('div');
        preview.id = 'song-preview';
        preview.innerHTML = '<div class="sp-title"></div><div class="sp-detail"></div><div class="sp-go"></div>';
        document.body.appendChild(preview);
        return preview;
    }

    function showPreview() {
        const item = items[sel];
        const on = active && !!item && !levels.length;
        document.body.classList.toggle('song-previewing', on);
        if (!on) return;
        ensurePreview();
        // Where PLAYING has the song's own title
        const words = document.querySelector('#now-playing .media-view-info');
        const box = words?.getBoundingClientRect();
        if (box && box.width) {
            preview.style.left = `${Math.round(box.left)}px`;
            preview.style.top = `${Math.round(box.top)}px`;
            preview.style.width = `${Math.round(box.width)}px`;
        }
        preview.querySelector('.sp-title').textContent = item.title || '';
        preview.querySelector('.sp-detail').textContent = item.detail || '';
        preview.querySelector('.sp-go').textContent = item.go || '';
    }

    // ── In and out ──

    function enter() {
        active = true;
        holdBottom = false;
        sel = -1;
        levels = [];
        load(false);
        items = songItems();
        const s = window.uiStore;
        if (s.currentRoute !== 'menu/playing') s.navigateToView('menu/playing');
        document.body.classList.add('song-menu');
        drawArc();
        window.MotsOffer?.close();
    }

    function leave(atBottom) {
        active = false;
        holdBottom = atBottom;
        sel = -1;
        closeList();
        document.body.classList.remove('song-menu', 'song-previewing');
        document.querySelectorAll('#menuItems .song-item').forEach(el => el.remove());
    }

    function showMenu() {
        const view = window.uiStore?.view;
        if (!view) return;
        if (!view.menuVisible) view.setMenuVisible(true);
        view.setMenuPresence?.(1);
    }

    /**
     * The laser moved (ui-store.js asks first). True when it was ours:
     * the song menu is on, or the bottom end is held after leaving it.
     */
    function handleLaser(angle) {
        if (active) {
            if (!eligible()) { leave(false); return false; }
            if (angle < EXIT_ANGLE) {
                leave(true);
                showMenu();
                window.uiStore?.menu?.applyMenuHighlight(-1, null);
                return true;
            }
            showMenu();
            const now = indexAt(angle);
            if (now !== sel) {
                sel = now;
                closeList();
                highlight();
                showPreview();
                if (now >= 0) window.uiStore?.sendClickCommand();
            }
            return true;
        }
        if (holdBottom) {
            if (angle < EXIT_ANGLE + 1) { showMenu(); return true; }
            holdBottom = false;
            return false;
        }
        if (angle >= ENTER_ANGLE && eligible()) {
            enter();
            showMenu();
            return true;
        }
        return false;
    }

    /** No full screen for the laser while the song menu has it. */
    const holdsLaser = () => active || holdBottom;

    // ── Long lists ──

    function ensurePanel() {
        if (panel) return panel;
        panel = document.createElement('div');
        panel.id = 'song-page';
        panel.innerHTML = '<div class="sp-head"></div><div class="sp-list"></div><div class="sp-hint"></div>';
        document.body.appendChild(panel);
        return panel;
    }

    const current = () => {
        const level = levels[levels.length - 1];
        return level?.items[level.sel];
    };

    function drawList() {
        const level = levels[levels.length - 1];
        document.body.classList.toggle('song-list-open', !!level);
        showPreview();
        if (!level) return;
        ensurePanel();
        panel.querySelector('.sp-head').textContent = levels.length > 1 ? `‹ ${level.head}` : level.head;
        const first = Math.max(0, Math.min(level.sel - Math.floor(SHOWN / 2), level.items.length - SHOWN));
        const list = panel.querySelector('.sp-list');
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
        panel.querySelector('.sp-hint').textContent = current()?.hint || '';
    }

    function openLevel(level) {
        levels.push(level);
        drawList();
    }

    function closeList() {
        if (!levels.length) return;
        levels = [];
        drawList();
    }

    const stillOpen = level => levels[levels.length - 1] === level;

    function trackItems(tracks, play) {
        const now = trackUri();
        return tracks.map((t, i) => ({
            label: t.label || `${t.number || i + 1}. ${t.title}`,
            hint: t.uri === now ? 'Playing now' : 'GO plays from here',
            now: t.uri === now,
            run: () => play(t, i),
        }));
    }

    async function openAlbum(id) {
        const level = { head: 'The album', items: [{ label: '…', hint: 'Looking it up' }], sel: 0 };
        openLevel(level);
        const { album, tracks } = await ask('song_album', { id });
        if (!stillOpen(level)) return;
        level.head = album.name;
        const uris = tracks.map(t => t.uri);
        level.items = [
            { label: 'Play the album', hint: `From the first song · ${songs(tracks.length)}`,
              run: () => play({ context_uri: album.uri }) },
            { label: 'Keep the album', hint: `All ${songs(tracks.length)} into Keepers`,
              run: async item => {
                  item.hint = 'Keeping…'; drawList();
                  const r = await ask('song_keep', { uris });
                  item.label = 'Kept'; item.hint = `${songs(r.kept || 0)} in Keepers`;
              } },
            ...trackItems(tracks, t => play({ context_uri: album.uri, uri: t.uri })),
        ];
        const now = level.items.findIndex(i => i.now);
        level.sel = now >= 0 ? now : 0;
        drawList();
    }

    function workLevel(w, album) {
        const uris = w.parts.map(p => p.uri);
        return {
            head: w.name, sel: 0,
            items: [
                { label: 'Play the whole work', hint: `From ${w.parts[0].part} · ${minutes(w.duration_ms)}`,
                  run: () => play({ uris }) },
                { label: 'Other recordings', hint: 'GO finds other performances of it',
                  run: () => openRecordings(w, album) },
                ...trackItems(w.parts.map(p => ({ ...p, label: p.part })),
                              (t, i) => play({ uris: uris.slice(i) })),
            ],
        };
    }

    async function openRecordings(w, album) {
        const level = { head: 'Other recordings', items: [{ label: '…', hint: 'Searching Spotify' }], sel: 0 };
        openLevel(level);
        const { recordings } = await ask('song_recordings',
            { work: w.name, composer: w.composer, album_id: album?.id });
        if (!stillOpen(level)) return;
        level.items = recordings.map(r => ({
            // Who plays it, and when: the album name says little
            label: [r.performers[0] || r.album, r.year].filter(Boolean).join(' · '),
            hint: [r.this ? 'This recording' : r.album, parts(r.parts)].join(' · '),
            now: r.this,
            run: () => play({ album_id: r.album_id, work: w.name }, 'song_play_work'),
        }));
        if (!level.items.length) level.items = [{ label: 'None found', hint: '' }];
        drawList();
    }

    async function openArtist(artist) {
        const level = { head: artist.name, items: [{ label: '…', hint: 'Looking it up' }], sel: 0 };
        openLevel(level);
        const { albums } = await ask('song_artist', { id: artist.id });
        if (!stillOpen(level)) return;
        level.items = albums.map(a => ({
            label: a.name, hint: [a.year, a.total && songs(a.total)].filter(Boolean).join(' · '),
            run: () => openAlbum(a.id),
        }));
        if (!level.items.length) level.items = [{ label: 'None found', hint: '' }];
        drawList();
    }

    async function play(params, command = 'song_play') {
        const line = current();
        if (line) { line.hint = 'Starting…'; drawList(); }
        await ask(command, params);
        if (line) line.hint = 'Playing';
    }

    // ── Song info ──

    function load(force) {
        const uri = trackUri();
        if (!force && uri && uri === infoUri && (info || loading)) return;
        infoUri = uri;
        info = null;
        const mine = loading = ask('song_info', uri ? { uri } : {})
            .then(data => { if (loading === mine) info = data; })
            .catch(e => console.warn('[SONG-MENU] song_info:', e.message))
            .finally(() => {
                if (loading !== mine) return;
                loading = null;
                if (active) setItems();
            });
    }

    // ── Wheel and buttons ──

    function handleNav(data) {
        if (!active || !levels.length) return false;
        const level = levels[levels.length - 1];
        const by = data.direction === 'clock' ? 1 : -1;
        level.sel = Math.max(0, Math.min(level.items.length - 1, level.sel + by));
        drawList();
        return true;
    }

    function run(item, redraw) {
        if (!item?.run) return;
        Promise.resolve(item.run(item))
            .catch(e => {
                if ('hint' in item) item.hint = `Didn’t work: ${e.message}`;
                else item.go = `Didn’t work: ${e.message}`;
            })
            .finally(redraw);
    }

    function handleButton(button) {
        if (!active) return false;
        if (levels.length) {
            if (button === 'go') run(current(), drawList);
            else if (button === 'right') { levels.pop(); drawList(); }
            return true;                       // LEFT too: not the previous song
        }
        if (button === 'go' && items[sel]) {
            run(items[sel], showPreview);
            return true;
        }
        return false;   // past the top: GO pauses, as on PLAYING
    }

    document.addEventListener('bs5c:media-update', () => {
        // A new song: the menu is about it
        if (trackUri() && trackUri() !== infoUri) load(true);
    });
    document.addEventListener('bs5c:view-change', e => {
        if (active && e.detail?.to !== 'menu/playing') leave(false);
    });

    window.SongPage = {
        handleLaser, holdsLaser, handleNav, handleButton,
        isActive: () => active,
    };
})();
