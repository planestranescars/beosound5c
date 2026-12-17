/**
 * The song page: the laser past the top of PLAYING (web/js/song-page.js).
 *
 * Run with: node --test tests/unit/js/test_song_page.js
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const code = fs.readFileSync(path.join(__dirname, '../../../web/js/song-page.js'), 'utf8');

function fakeEl() {
    const classes = new Set();
    const el = {
        id: '', textContent: '', children: [], parts: {},
        classList: {
            add: c => classes.add(c), remove: c => classes.delete(c),
            toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)),
            contains: c => classes.has(c),
        },
        set innerHTML(_) {
            for (const name of ['sp-head', 'sp-list', 'sp-hint']) el.parts[name] = fakeEl();
        },
        querySelector: sel => el.parts[sel.slice(1)],
        replaceChildren: (...kids) => { el.children = kids; },
        set className(c) { c.split(' ').forEach(x => classes.add(x)); },
    };
    return el;
}

const INFO = {
    track: { uri: 'spotify:track:3c2RXaHNLBhWlcPV74QsHb', title: 'Stella Natalis: V. Wintertide' },
    artists: [{ id: 'KJ', name: 'Karl Jenkins' }],
    album: { id: 'ALB', uri: 'spotify:album:ALB', name: 'Stella Natalis', year: '2009', total: 22 },
    album_tracks: 22,
    work: { name: 'Stella Natalis', composer: 'Karl Jenkins', duration_ms: 3420000,
            parts: [{ uri: 'spotify:track:p1', part: 'I. Celebro' },
                    { uri: 'spotify:track:p2', part: 'II. Lullay' }] },
    kept: false, mots: false,
};

async function setup({ source = 'spotify' } = {}) {
    const listeners = {};
    const sent = [];
    const body = fakeEl();
    const made = [];
    const uiStore = {
        activeSource: source, currentRoute: 'menu/playing', wheelPointerAngle: 195,
        mediaInfo: { title: 'Stella Natalis: V. Wintertide', track_id: '3c2RXaHNLBhWlcPV74QsHb' },
    };
    const window = { uiStore };
    vm.runInContext(code, vm.createContext({
        window, console: { warn() {} },
        AppConfig: { spotifyServiceUrl: 'http://spotify' },
        document: {
            createElement: () => { const e = fakeEl(); made.push(e); return e; },
            body: Object.assign(body, { appendChild() {} }),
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
    const laser = async angle => {
        uiStore.wheelPointerAngle = angle;
        listeners['bs5c:wheel-change']();
        await new Promise(r => setImmediate(r));
    };
    // What the page shows: its heading, the chosen line, the line under it
    const shown = () => {
        const p = made[0].parts;
        return {
            head: p['sp-head'].textContent,
            sel: p['sp-list'].children.find(c => c.classList.contains('sp-sel'))?.textContent,
            hint: p['sp-hint'].textContent,
        };
    };
    return { page, laser, sent, body, uiStore, shown };
}

const tick = () => new Promise(r => setTimeout(r, 0));

describe('song page', () => {
    it('opens past the top of PLAYING and closes below it', async () => {
        const { page, laser, body } = await setup();
        await laser(201);
        assert.equal(page.isOpen(), false);           // not far enough yet
        await laser(205);
        assert.equal(page.isOpen(), true);
        assert.ok(body.classList.contains('song-page-open'));
        await laser(200.5);
        assert.equal(page.isOpen(), true);            // a little back: still open
        await laser(199);
        assert.equal(page.isOpen(), false);
        assert.ok(!body.classList.contains('song-page-open'));
    });

    it('is for Spotify only, for now', async () => {
        const { page, laser } = await setup({ source: 'cd' });
        await laser(208);
        assert.equal(page.isOpen(), false);
        assert.equal(page.claims(208), false);
    });

    it('asks about the playing track by its URI', async () => {
        const { laser, sent } = await setup();
        await laser(208);
        assert.deepEqual(sent[0], { command: 'song_info', uri: 'spotify:track:3c2RXaHNLBhWlcPV74QsHb' });
    });

    it('has the wheel and buttons only while open', async () => {
        const { page, laser } = await setup();
        assert.equal(page.handleNav({ direction: 'clock' }), false);
        assert.equal(page.handleButton('go'), false);
        await laser(208);
        assert.equal(page.handleNav({ direction: 'clock' }), true);
        assert.equal(page.handleButton('left'), true);   // not the previous song
    });

    it('keeps the song with GO on Keep', async () => {
        const { page, laser, sent } = await setup();
        await laser(208);
        // More of the same, The album, The work, Karl Jenkins, Keep
        for (let i = 0; i < 4; i++) page.handleNav({ direction: 'clock' });
        await tick();
        page.handleButton('go');
        await tick();
        assert.deepEqual(sent.at(-1), { command: 'song_keep', uris: ['spotify:track:3c2RXaHNLBhWlcPV74QsHb'] });
    });

    it('goes into the work and RIGHT comes back out', async () => {
        const { page, laser, shown } = await setup();
        await laser(208);
        await tick();
        assert.deepEqual(shown(), { head: 'This song', sel: 'More of the same',
                                    hint: 'GO: similar music after this song' });
        page.handleNav({ direction: 'clock' });
        page.handleNav({ direction: 'clock' });
        assert.equal(shown().sel, 'The work');
        assert.equal(shown().hint, 'Stella Natalis · 2 parts · 57 min');
        page.handleButton('go');
        await tick();
        assert.deepEqual(shown(), { head: '‹ Stella Natalis', sel: 'Play the whole work',
                                    hint: 'From I. Celebro · 57 min' });
        page.handleButton('right');
        assert.equal(shown().head, 'This song');
        assert.equal(shown().sel, 'The work');        // where it was
    });
});
