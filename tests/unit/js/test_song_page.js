/**
 * The song menu: the laser past the top of the main menu (web/js/song-page.js).
 *
 * Run with: node --test tests/unit/js/test_song_page.js
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const code = fs.readFileSync(path.join(__dirname, '../../../web/js/song-page.js'), 'utf8');

// Just enough DOM: elements with classes, children, and look-up by class.
function el() {
    const classes = new Set();
    const e = {
        textContent: '', style: {}, children: [], parent: null, id: '',
        classList: {
            add: (...c) => c.forEach(x => classes.add(x)),
            remove: (...c) => c.forEach(x => classes.delete(x)),
            toggle: (c, on) => ((on ?? !classes.has(c)) ? classes.add(c) : classes.delete(c)),
            contains: c => classes.has(c),
        },
        set className(v) { classes.clear(); v.split(' ').forEach(x => classes.add(x)); },
        set innerHTML(html) {
            e.children = [];
            for (const [, c] of html.matchAll(/class="([^"]+)"/g)) {
                const kid = el(); kid.className = c; e.appendChild(kid);
            }
        },
        appendChild: kid => { kid.parent = e; e.children.push(kid); return kid; },
        remove: () => { if (e.parent) e.parent.children = e.parent.children.filter(k => k !== e); },
        replaceChildren: (...kids) => { e.children = []; kids.forEach(k => e.appendChild(k)); },
        all: () => e.children.flatMap(k => [k, ...k.all()]),
        querySelectorAll: sel => e.all().filter(k => k.classList.contains(sel.split('.').pop())),
        querySelector: sel => e.querySelectorAll(sel)[0] || null,
        getBoundingClientRect: () => ({ left: 0, top: 0, width: 0, height: 0 }),
        contentWindow: { posted: [], postMessage(m) { this.posted.push(m); } },
    };
    return e;
}

const INFO = {
    track: { uri: 'spotify:track:3c2RXaHNLBhWlcPV74QsHb', title: 'Stella Natalis: V. Wintertide' },
    artists: [{ id: 'KJ', name: 'Karl Jenkins' }],
    album: { id: 'ALB', uri: 'spotify:album:ALB', name: 'Stella Natalis', year: '2009', total: 22,
             artist: 'Karl Jenkins' },
    album_tracks: 22,
    work: { name: 'Stella Natalis', composer: 'Karl Jenkins', duration_ms: 3420000,
            parts: [{ uri: 'spotify:track:p1', part: 'I. Celebro' },
                    { uri: 'spotify:track:p2', part: 'II. Lullay' }] },
    kept: false, mots: false,
};
// With INFO the song menu has 5 lines, 7 degrees apart, from 194 down to 166.
const LINE = { mots: 194, album: 187, work: 180, artist: 173, keep: 166 };

const tick = () => new Promise(r => setTimeout(r, 0));
// Out of the page's own context, as plain data
const plain = v => JSON.parse(JSON.stringify(v));

async function setup({ source = 'spotify', tv = { available: false, on_tv: false } } = {}) {
    const listeners = {};
    const sent = [];
    const body = el();
    const menuItems = el();
    let clicks = 0, menuShown = 0, highlight = null, immersive = 0;
    let timers = [], now = 0;
    const messages = [];
    const uiStore = {
        activeSource: source, currentRoute: 'menu/playing',
        mediaInfo: { title: 'Stella Natalis: V. Wintertide', track_id: '3c2RXaHNLBhWlcPV74QsHb' },
        menu: { radius: 1000, applyMenuHighlight: (i, p) => { highlight = [i, p]; } },
        view: { menuVisible: false, setMenuVisible(v) { this.menuVisible = v; menuShown++; },
                setMenuPresence() {} },
        navigateToView(p) { this.currentRoute = p; },
        setMenuVisible(v) { this.view.menuVisible = v; },
        sendClickCommand: () => { clicks++; },
    };
    const window = {
        uiStore, arcs: { getArcPoint: () => ({ x: 100, y: 100 }) },
        ImmersiveMode: { enter: () => { immersive++; } },
        addEventListener: (name, fn) => { if (name === 'message') messages.push(fn); },
    };
    vm.runInContext(code, vm.createContext({
        window, console: { warn() {} },
        setTimeout: (fn, ms) => { timers.push({ at: now + ms, fn }); return timers.length; },
        setInterval: () => 0,
        clearTimeout: id => { if (timers[id - 1]) timers[id - 1].fn = null; },
        AppConfig: { spotifyServiceUrl: 'http://spotify' },
        document: {
            body: Object.assign(body, {}),
            createElement: () => el(),
            getElementById: id => (id === 'menuItems' ? menuItems : null),
            querySelector: () => null,
            querySelectorAll: sel => menuItems.querySelectorAll(sel),
            addEventListener: (name, fn) => { listeners[name] = fn; },
        },
        fetch: async (url, o) => {
            if (url.endsWith('/tv')) return { ok: true, json: async () => ({ ...tv }) };
            const b = JSON.parse(o.body);
            sent.push(b);
            if (b.command === 'tv') tv.on_tv = b.on;
            const answers = { song_info: INFO, song_keep: { kept: 1 } };
            return { ok: true, json: async () => answers[b.command] || {} };
        },
    }));
    const page = window.SongPage;
    const laser = async angle => { const r = page.handleLaser(angle); await tick(); return r; };
    const arc = () => menuItems.children.map(k => k.textContent);
    const chosen = () => menuItems.children.find(k => k.classList.contains('selectedItem'))?.textContent;
    // The list page (song-list.html): what it was told, and its answers
    const frame = () => body.children.find(k => k.id === 'song-list-frame');
    const fromList = async data => {
        for (const fn of messages) fn({ data, source: frame().contentWindow });
        await tick();
    };
    const shown = () => frame()?.contentWindow.posted.filter(m => m.type !== 'nav').at(-1);
    const wait = async ms => {
        now += ms;
        for (const t of timers.filter(t => t.at <= now && t.fn)) { const fn = t.fn; t.fn = null; fn(); }
        await tick();
    };
    return { page, laser, sent, body, uiStore, arc, chosen, listeners, frame, fromList, shown, wait,
             clicks: () => clicks, highlight: () => highlight, immersive: () => immersive };
}

describe('song menu', () => {
    it('comes past the top of the main menu, for a Spotify song', async () => {
        const { page, laser, arc, body, uiStore } = await setup();
        assert.equal(await laser(199), false);         // still the main menu's
        assert.equal(await laser(205), true);
        assert.equal(page.isActive(), true);
        assert.ok(body.classList.contains('song-menu'));
        assert.equal(uiStore.view.menuVisible, true);  // the arc stays, with the song's lines
        assert.deepEqual(arc(), ['MORE OF THE SAME', 'THE ALBUM', 'THE WORK', 'KARL JENKINS', 'KEEP']);
    });

    it('a YouTube video can be shown on the TV and brought back', async () => {
        const { page, laser, sent, arc, chosen, listeners, immersive } = await setup({
            source: 'youtube', tv: { available: true, on_tv: false } });
        listeners['bs5c:media-update'](); await tick(); await tick();
        assert.equal(await laser(205), true);
        assert.deepEqual(arc(), ['SHOW ON TV']);
        await laser(180);
        assert.equal(chosen(), 'SHOW ON TV');
        assert.equal(page.handleButton('go'), true); await tick(); await tick();
        assert.deepEqual(plain(sent), [{ command: 'tv', on: true }]);   // Spotify isn't asked
        assert.equal(page.isActive(), false);          // PLAYING again
        assert.equal(immersive(), 1);
        await laser(170);
        await laser(205);
        assert.deepEqual(arc(), ['BRING BACK']);
        await laser(180);
        page.handleButton('go'); await tick(); await tick();
        assert.deepEqual(plain(sent.at(-1)), { command: 'tv', on: false });
    });

    it('no song menu for a video without a TV', async () => {
        const { page, laser, listeners } = await setup({ source: 'youtube' });
        listeners['bs5c:media-update'](); await tick(); await tick();
        assert.equal(await laser(208), false);
        assert.equal(page.isActive(), false);
    });

    it('is not there for other sources', async () => {
        const { page, laser } = await setup({ source: 'cd' });
        assert.equal(await laser(208), false);
        assert.equal(page.isActive(), false);
    });

    it('asks about the playing track by its URI', async () => {
        const { laser, sent } = await setup();
        await laser(208);
        assert.deepEqual(sent[0], { command: 'song_info', uri: 'spotify:track:3c2RXaHNLBhWlcPV74QsHb' });
    });

    it('the laser chooses a line, with a click', async () => {
        const { laser, chosen, clicks } = await setup();
        await laser(208);
        assert.equal(chosen(), undefined);             // past the top: the song itself
        await laser(LINE.album + 1);
        assert.equal(chosen(), 'THE ALBUM');
        assert.equal(clicks(), 1);
        await laser(LINE.album - 1);
        assert.equal(clicks(), 1);                     // the same line: no click
        await laser(LINE.keep);
        assert.equal(chosen(), 'KEEP');
    });

    it('off the bottom: the main menu, and no full screen there yet', async () => {
        const { page, laser, arc, highlight } = await setup();
        await laser(208);
        await laser(LINE.keep);
        assert.equal(await laser(158), true);
        assert.equal(page.isActive(), false);
        assert.deepEqual(arc(), []);                   // the song's lines are gone
        assert.deepEqual(highlight(), [-1, null]);
        assert.equal(page.holdsLaser(), true);
        assert.equal(await laser(152), true);          // the bottom end is held
        assert.equal(await laser(165), false);         // back in the menu: the main menu's
        assert.equal(page.holdsLaser(), false);
    });

    it('GO past the top is the usual GO (pause)', async () => {
        const { page, laser } = await setup();
        await laser(208);
        assert.equal(page.handleButton('go'), false);
    });

    it('GO on Keep keeps the song', async () => {
        const { page, laser, sent } = await setup();
        await laser(208);
        await laser(LINE.keep);
        assert.equal(page.handleButton('go'), true);
        await tick();
        assert.deepEqual(sent.at(-1), { command: 'song_keep', uris: ['spotify:track:3c2RXaHNLBhWlcPV74QsHb'] });
    });

    it('the work opens round the wheel: the list page gets its cards', async () => {
        const { page, laser, body, fromList, shown, frame, wait } = await setup();
        await laser(208);
        await laser(LINE.work);
        assert.equal(page.handleNav({ direction: 'clock' }), false);   // not yet
        await wait(250);                               // pointing is enough: no GO
        assert.ok(body.classList.contains('song-list-open'));
        await fromList({ type: 'song-list-ready' });
        const m = shown();
        assert.equal(m.type, 'song-list');
        assert.deepEqual(plain(m.items.map(c => c.name)),
            ['Play the whole work', 'Other recordings', 'I. Celebro', 'II. Lullay']);
        // The wheel goes to the list page
        assert.equal(page.handleNav({ direction: 'clock' }), true);
        assert.deepEqual(plain(frame().contentWindow.posted.at(-1)), { type: 'nav', data: { direction: 'clock' } });
        assert.equal(page.handleButton('left'), true);  // not the previous song
        page.handleButton('right');                    // the line's own list stays
        assert.ok(body.classList.contains('song-list-open'));
    });

    it('GO on a card plays it, and PLAYING comes back by itself', async () => {
        const { page, laser, sent, fromList, wait, immersive, uiStore } = await setup();
        await laser(208);
        await laser(LINE.work);
        await wait(250);
        await fromList({ type: 'song-list-ready' });
        page.handleButton('go');                       // the list page answers with its card
        await fromList({ type: 'song-list-go', index: 0 });
        assert.deepEqual(sent.at(-1), { command: 'song_play', uris: ['spotify:track:p1', 'spotify:track:p2'] });
        assert.equal(page.isActive(), true);
        await wait(8000);
        assert.equal(page.isActive(), false);
        assert.equal(immersive(), 1);
        assert.equal(uiStore.view.menuVisible, false);
        // The laser, still on the work's line, changes nothing until it's moved
        assert.equal(page.handleLaser(LINE.work + 1), true);
        assert.equal(page.holdsLaser(), false);        // full screen may stay
        assert.equal(page.handleLaser(LINE.work + 6), false);
    });

    it('nothing touched for a while: PLAYING again', async () => {
        const { page, laser, wait, immersive } = await setup();
        await laser(208);
        await laser(LINE.album);
        await wait(29000);
        assert.equal(page.isActive(), true);
        await wait(2000);
        assert.equal(page.isActive(), false);
        assert.equal(immersive(), 1);
    });

    it('off the top too, once the laser has been on a line', async () => {
        const { page, laser } = await setup();
        await laser(208);
        await laser(204);
        assert.equal(page.isActive(), true);           // just arrived: stays
        await laser(LINE.mots);
        assert.equal(await laser(203), true);
        assert.equal(page.isActive(), false);          // out
        assert.equal(await laser(205), true);          // held: not straight back in
        assert.equal(page.isActive(), false);
        assert.equal(await laser(196), false);         // into the main menu
        assert.equal(await laser(205), true);          // and up again: in
        assert.equal(page.isActive(), true);
    });

    it('pointing at another line closes the list', async () => {
        const { page, laser, body, wait } = await setup();
        await laser(208);
        await laser(LINE.work);
        await wait(250);
        assert.ok(body.classList.contains('song-list-open'));
        await laser(LINE.work - 2);                    // still the work
        assert.ok(body.classList.contains('song-list-open'));
        await laser(LINE.keep);                        // Keep has no list
        assert.ok(!body.classList.contains('song-list-open'));
    });

    it('passing over a line on the way to another opens nothing', async () => {
        const { laser, body, sent, wait } = await setup();
        await laser(208);
        await laser(LINE.album);
        await wait(100);
        await laser(LINE.keep);
        await wait(1000);
        assert.ok(!body.classList.contains('song-list-open'));
        assert.ok(!sent.some(m => m.command === 'song_album'));
    });
});
