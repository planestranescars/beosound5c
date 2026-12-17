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

async function setup({ source = 'spotify' } = {}) {
    const listeners = {};
    const sent = [];
    const body = el();
    const menuItems = el();
    let clicks = 0, menuShown = 0, highlight = null;
    const uiStore = {
        activeSource: source, currentRoute: 'menu/playing',
        mediaInfo: { title: 'Stella Natalis: V. Wintertide', track_id: '3c2RXaHNLBhWlcPV74QsHb' },
        menu: { radius: 1000, applyMenuHighlight: (i, p) => { highlight = [i, p]; } },
        view: { menuVisible: false, setMenuVisible(v) { this.menuVisible = v; menuShown++; },
                setMenuPresence() {} },
        navigateToView(p) { this.currentRoute = p; },
        sendClickCommand: () => { clicks++; },
    };
    const window = { uiStore, arcs: { getArcPoint: () => ({ x: 100, y: 100 }) } };
    vm.runInContext(code, vm.createContext({
        window, console: { warn() {} },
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
            const b = JSON.parse(o.body);
            sent.push(b);
            const answers = { song_info: INFO, song_keep: { kept: 1 } };
            return { ok: true, json: async () => answers[b.command] || {} };
        },
    }));
    const page = window.SongPage;
    const laser = async angle => { const r = page.handleLaser(angle); await tick(); return r; };
    const arc = () => menuItems.children.map(k => k.textContent);
    const chosen = () => menuItems.children.find(k => k.classList.contains('selectedItem'))?.textContent;
    const list = () => body.children.find(k => k.id === 'song-page');
    const listSel = () => list()?.querySelector('.sp-sel')?.textContent;
    return { page, laser, sent, body, uiStore, arc, chosen, listSel, listeners,
             clicks: () => clicks, highlight: () => highlight };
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

    it('is for Spotify only, for now', async () => {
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

    it('the work opens as a list: the wheel moves, RIGHT comes back out', async () => {
        const { page, laser, body, listSel } = await setup();
        await laser(208);
        await laser(LINE.work);
        assert.equal(page.handleNav({ direction: 'clock' }), false);   // no list yet
        page.handleButton('go');
        await tick();
        assert.ok(body.classList.contains('song-list-open'));
        assert.equal(listSel(), 'Play the whole work');
        assert.equal(page.handleNav({ direction: 'clock' }), true);
        assert.equal(listSel(), 'Other recordings');
        assert.equal(page.handleButton('left'), true);  // not the previous song
        page.handleButton('right');
        assert.ok(!body.classList.contains('song-list-open'));
    });

    it('pointing at another line closes the list', async () => {
        const { page, laser, body } = await setup();
        await laser(208);
        await laser(LINE.work);
        page.handleButton('go');
        await tick();
        assert.ok(body.classList.contains('song-list-open'));
        await laser(LINE.work - 2);                    // still the work
        assert.ok(body.classList.contains('song-list-open'));
        await laser(LINE.artist);
        assert.ok(!body.classList.contains('song-list-open'));
    });
});
