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
 * will do. Once the laser has been on a line, off either end of the song
 * menu is the main menu again.
 *
 * Long lists (an album's songs, the work's parts, other recordings, an
 * artist's albums) open round the wheel like the playlists
 * (softarc/song-list.html): the wheel moves, GO plays, RIGHT comes back
 * out. Pointing at another line closes the list.
 *
 * After something starts playing from here, or when nothing is touched for
 * a while, the screen goes back to PLAYING. Wherever the laser was left, it
 * changes nothing until it's moved.
 *
 * Spotify: song_page.py answers the questions. A YouTube video has one line,
 * SHOW ON TV or BRING BACK, while its service knows a TV (/tv).
 */
(function () {
    'use strict';

    const ENTER_ANGLE = 200;   // the main menu's top end: in
    const TOP_ANGLE = 200;     // past the song menu's lines, either way: out
    const EXIT_ANGLE = 160;
    const MAX_STEP = 7;        // degrees between lines; more than the main menu's 5
    const SPAN = 38;           // the lines stay inside EXIT_ANGLE..TOP_ANGLE
    const MOVED = 2.5;         // degrees: the laser was moved, not just resting
    const AFTER_PLAY_MS = 8000;   // something started: back to PLAYING after
    const IDLE_MS = 30000;        // nothing touched: the same
    const TV_MS = 5000;           // a video plays: look for the TV this often
    const OPEN_MS = 250;          // pointed at a list's line: it opens, unless passed over

    let active = false;        // the song menu is on the arc
    let armed = false;         // the laser has been on a line: the top end leads out
    let hold = null;           // after leaving: { end: 'top' | 'bottom' } or { still: angle }
    let items = [];            // the song menu's lines
    let sel = -1;              // the line the laser is on; -1 past either end
    let levels = [];           // the long list open now, and the ones it came from
    let info = null;           // song_info for infoUri
    let infoUri = '';
    let loading = null;
    let preview = null;        // the three lines under the artwork
    let frame = null;          // softarc/song-list.html
    let frameReady = false;
    let pending = null;        // a message for the list before it was ready
    let head = null;           // the long list's name
    let backTimer = null;
    let openTimer = null;
    let tv = { available: false, on_tv: false };   // YouTube: the TV
    let tvAsked = false;

    // ── Service ──

    const video = () => window.uiStore?.activeSource === 'youtube';
    const videoUrl = () => AppConfig.youtubeServiceUrl || 'http://localhost:8784';

    async function ask(command, params = {}, url = AppConfig.spotifyServiceUrl) {
        const resp = await fetch(`${url}/command`, {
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
        return !!s && (s.activeSource === 'spotify' || (video() && tv.available))
            && !!s.mediaInfo?.title && s.mediaInfo.title !== '—'
            && !window.EmulatorBridge?.isInEmulator;
    }

    // ── Words ──

    const minutes = ms => `${Math.max(1, Math.round((ms || 0) / 60000))} min`;
    const songs = n => `${n} song${n === 1 ? '' : 's'}`;
    const parts = n => `${n} part${n === 1 ? '' : 's'}`;

    // ── The song menu ──

    function videoItems() {
        const on = !tv.on_tv;
        return [{
            label: on ? 'SHOW ON TV' : 'BRING BACK',
            title: on ? 'Show on TV' : 'Bring back',
            detail: on ? 'The picture there, the sound here' : 'The picture on the BeoSound again',
            go: on ? 'GO shows it' : 'GO brings it back',
            run: async item => {
                item.go = on ? 'Moving… the TV may need a moment' : 'Moving…'; showPreview();
                await ask('tv', { on }, videoUrl());
                tv.on_tv = on;
                item.go = on ? 'It’s on the TV' : 'It’s back';
                backToPlaying();
            },
        }];
    }

    function songItems() {
        if (video()) return videoItems();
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
                started();
            },
        });
        if (info?.album) {
            const a = info.album;
            list.push({
                label: 'THE ALBUM',
                title: a.name,
                detail: [a.artist.split(', ').slice(0, 2).join(', '), a.year,
                         songs(a.total || info.album_tracks)].filter(Boolean).join(' · '),
                open: () => openAlbum(a.id),
            });
        }
        if (info?.work) {
            const w = info.work;
            list.push({
                label: 'THE WORK',
                title: w.name,
                detail: `${w.composer} · ${parts(w.parts.length)} · ${minutes(w.duration_ms)}`,
                open: () => openLevel(workLevel(w, info.album)),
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
                open: () => openArtist(artist),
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

    // ── Back to PLAYING by itself ──

    function touched() {
        clearTimeout(backTimer);
        if (active) backTimer = setTimeout(backToPlaying, IDLE_MS);
    }

    /** Something started from here: PLAYING again soon. */
    function started() {
        clearTimeout(backTimer);
        if (active) backTimer = setTimeout(backToPlaying, AFTER_PLAY_MS);
    }

    function backToPlaying() {
        if (!active) return;
        const angle = window.uiStore?.wheelPointerAngle ?? 180;
        leave();
        hold = { still: angle };
        const s = window.uiStore;
        if (s.currentRoute !== 'menu/playing') s.navigateToView('menu/playing');
        s.setMenuVisible?.(false);
        window.ImmersiveMode?.enter();
    }

    // ── In and out ──

    function enter() {
        active = true;
        armed = false;
        hold = null;
        sel = -1;
        levels = [];
        load(false);
        items = songItems();
        const s = window.uiStore;
        if (s.currentRoute !== 'menu/playing') s.navigateToView('menu/playing');
        document.body.classList.add('song-menu');
        drawArc();
        window.MotsOffer?.close();
        touched();
    }

    function leave(end) {
        active = false;
        clearTimeout(openTimer);
        hold = end ? { end } : null;
        sel = -1;
        clearTimeout(backTimer);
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

    function toMainMenu(end) {
        leave(end);
        showMenu();
        window.uiStore?.menu?.applyMenuHighlight(-1, null);
    }

    /**
     * The laser moved (ui-store.js asks first). True when it was ours: the
     * song menu is on, or it was just left and the laser hasn't moved on.
     */
    function handleLaser(angle) {
        if (active) {
            if (!eligible()) { leave(); return false; }
            if (angle < EXIT_ANGLE) { toMainMenu('bottom'); return true; }
            if (armed && angle >= TOP_ANGLE) { toMainMenu('top'); return true; }
            showMenu();
            touched();
            const now = indexAt(angle);
            if (now >= 0) armed = true;
            if (now !== sel) {
                sel = now;
                closeList();
                highlight();
                showPreview();
                if (now >= 0) window.uiStore?.sendClickCommand();
                // Like the main menu: pointing at a line shows its view
                clearTimeout(openTimer);
                const item = items[now];
                if (item?.open) openTimer = setTimeout(() => {
                    if (active && items[sel] === item && !levels.length) openItem(item);
                }, OPEN_MS);
            }
            return true;
        }
        if (hold) {
            // Left at an end: the main menu, but nothing there until the
            // laser comes back into it
            if (hold.end === 'bottom' && angle < EXIT_ANGLE + 1) { showMenu(); return true; }
            if (hold.end === 'top' && angle >= TOP_ANGLE - 1) { showMenu(); return true; }
            // Back to PLAYING by itself: nothing until the laser is moved
            if ('still' in hold && Math.abs(angle - hold.still) < MOVED) return true;
            hold = null;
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
    const holdsLaser = () => active || !!hold?.end;

    // ── Long lists, round the wheel (softarc/song-list.html) ──

    function ensureFrame() {
        if (frame) return frame;
        frame = document.createElement('iframe');
        frame.id = 'song-list-frame';
        frame.src = 'softarc/song-list.html';
        document.body.appendChild(frame);
        head = document.createElement('div');
        head.id = 'song-list-head';
        document.body.appendChild(head);
        return frame;
    }

    function post(message) {
        ensureFrame();
        if (!frameReady) { pending = message; return; }
        frame.contentWindow?.postMessage(message, '*');
    }

    const cards = level => level.items.map((item, i) => ({
        id: `${i} ${item.label}`, name: item.label, image: item.image, icon: item.icon,
        now: !!item.now, round: !!item.round,
    }));

    function drawList(rename) {
        const level = levels[levels.length - 1];
        document.body.classList.toggle('song-list-open', !!level);
        showPreview();
        if (!level) return;
        post(rename ? { type: 'song-list-rename', items: cards(level) }
                    : { type: 'song-list', items: cards(level), at: level.sel || 0 });
        head.textContent = levels.map(l => l.head).join('  ›  ');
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
    const loadingLevel = (name, what) => ({ head: name, sel: 0, items: [{ label: what, icon: 'hourglass' }] });

    function trackItems(tracks, image, play) {
        const now = trackUri();
        return tracks.map((t, i) => ({
            label: t.label || t.title,
            image,
            now: t.uri === now,
            run: () => play(t, i),
        }));
    }

    async function openAlbum(id) {
        const level = loadingLevel('The album', 'Looking it up…');
        openLevel(level);
        const { album, tracks } = await ask('song_album', { id });
        if (!stillOpen(level)) return;
        level.head = album.name;
        const uris = tracks.map(t => t.uri);
        level.items = [
            { label: 'Play the album', icon: 'play', run: () => play({ context_uri: album.uri }) },
            { label: 'Keep the album', icon: 'bookmark-simple',
              run: async item => {
                  item.label = 'Keeping…'; drawList(true);
                  const r = await ask('song_keep', { uris });
                  item.label = `Kept: ${songs(r.kept || 0)}`;
              } },
            ...trackItems(tracks, album.artwork, t => play({ context_uri: album.uri, uri: t.uri })),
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
                { label: 'Play the whole work', icon: 'play', run: () => play({ uris }) },
                { label: 'Other recordings', icon: 'vinyl-record', run: () => openRecordings(w, album) },
                ...trackItems(w.parts.map(p => ({ ...p, label: p.part })), album?.artwork,
                              (t, i) => play({ uris: uris.slice(i) })),
            ],
        };
    }

    async function openRecordings(w, album) {
        const level = loadingLevel('Other recordings', 'Searching Spotify…');
        openLevel(level);
        const { recordings } = await ask('song_recordings',
            { work: w.name, composer: w.composer, album_id: album?.id });
        if (!stillOpen(level)) return;
        level.items = recordings.map(r => ({
            // Who plays it, and when: the album name says little
            label: [r.performers[0] || r.album, r.year].filter(Boolean).join(' · '),
            image: r.artwork,
            now: r.this,
            run: () => play({ album_id: r.album_id, work: w.name }, 'song_play_work'),
        }));
        if (!level.items.length) level.items = [{ label: 'None found', icon: 'x' }];
        drawList();
    }

    async function openArtist(artist) {
        const level = loadingLevel(artist.name, 'Looking it up…');
        openLevel(level);
        const { albums } = await ask('song_artist', { id: artist.id });
        if (!stillOpen(level)) return;
        level.items = albums.map(a => ({
            label: [a.name, a.year].filter(Boolean).join(' · '),
            image: a.artwork,
            run: () => openAlbum(a.id),
        }));
        if (!level.items.length) level.items = [{ label: 'None found', icon: 'x' }];
        drawList();
    }

    /** A line's list; if looking it up fails, the list says so. */
    function openItem(item) {
        Promise.resolve(item.open()).catch(e => {
            const level = levels[levels.length - 1];
            if (!level) return;
            level.items = [{ label: `Didn’t work: ${e.message}`, icon: 'x' }];
            drawList();
        });
    }

    async function play(params, command = 'song_play') {
        await ask(command, params);
        started();
    }

    window.addEventListener('message', e => {
        const d = e.data;
        if (!frame || e.source !== frame.contentWindow) return;
        if (d?.type === 'song-list-ready') {
            frameReady = true;
            if (pending) { const m = pending; pending = null; post(m); }
        } else if (d?.type === 'song-list-go') {
            const level = levels[levels.length - 1];
            const item = level?.items[d.index];
            if (!item?.run) return;
            level.sel = d.index;
            touched();
            Promise.resolve(item.run(item))
                .catch(err => { item.label = `Didn’t work: ${err.message}`; drawList(true); })
                .then(() => { if (stillOpen(level)) drawList(true); });
        }
    });

    // ── Song info ──

    /** Whether there is a TV, before the laser asks. */
    async function loadTv() {
        if (!video()) { tv = { available: false, on_tv: false }; return; }
        if (tvAsked) return;
        tvAsked = true;
        try {
            const resp = await fetch(`${videoUrl()}/tv`);
            const now = await resp.json();
            const changed = now.on_tv !== tv.on_tv;
            tv = { available: now.available === true, on_tv: now.on_tv === true };
            if (active && video() && changed) setItems();
        } catch (e) {
            tv = { available: false, on_tv: false };
        } finally {
            tvAsked = false;
        }
    }

    function load(force) {
        if (video()) { loadTv(); return; }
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
        touched();
        post({ type: 'nav', data });
        return true;
    }

    function handleButton(button) {
        if (!active) return false;
        touched();
        if (levels.length) {
            if (button === 'go') post({ type: 'button', button: 'go' });
            // RIGHT goes back a level; the line's own list stays while pointed at
            else if (button === 'right' && levels.length > 1) { levels.pop(); drawList(); }
            return true;                       // LEFT too: not the previous song
        }
        const item = items[sel];
        if (button === 'go' && item?.open) {
            clearTimeout(openTimer);
            if (!levels.length) openItem(item);
            return true;
        }
        if (button === 'go' && item?.run) {
            Promise.resolve(item.run(item))
                .catch(e => { item.go = `Didn’t work: ${e.message}`; })
                .finally(showPreview);
            return true;
        }
        return false;   // past the top: GO pauses, as on PLAYING
    }

    document.addEventListener('bs5c:media-update', () => {
        loadTv();
        // A new song: the menu is about it
        if (trackUri() && trackUri() !== infoUri) load(true);
    });
    document.addEventListener('bs5c:view-change', e => {
        if (active && e.detail?.to !== 'menu/playing') leave();
    });

    setInterval(() => { if (video()) loadTv(); }, TV_MS);

    window.SongPage = {
        handleLaser, holdsLaser, handleNav, handleButton,
        isActive: () => active,
    };
})();
