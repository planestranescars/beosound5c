/**
 * More of the same, on offer for a few seconds (web/js/mots-offer.js).
 *
 * Run with: node --test tests/unit/js/test_mots_offer.js
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const code = fs.readFileSync(path.join(__dirname, '../../../web/js/mots-offer.js'), 'utf8');

function setup() {
    let now = 0, timers = [], id = 0;
    const sent = [];
    const classes = new Set();
    const el = {
        id: '', innerHTML: '', offsetWidth: 0, style: { setProperty() {} },
        classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c) },
    };
    const window = {};
    vm.runInContext(code, vm.createContext({
        window, console: { warn() {} },
        AppConfig: { spotifyServiceUrl: 'http://spotify' },
        document: { createElement: () => el, body: { appendChild() {} } },
        fetch: async (url, o) => { sent.push({ url, body: JSON.parse(o.body) }); return { ok: true }; },
        setTimeout: (fn, ms) => { timers.push({ id: ++id, at: now + ms, fn }); return id; },
        clearTimeout: (t) => { timers = timers.filter(x => x.id !== t); },
    }));
    const run = (ms) => {
        now += ms;
        for (const t of timers.filter(x => x.at <= now)) {
            timers = timers.filter(x => x !== t);
            t.fn();
        }
    };
    return { offer: window.MotsOffer, sent, classes, run };
}

describe('the more-of-the-same offer', () => {
    it('shows for five seconds', () => {
        const s = setup();
        s.offer.open('spotify:track:A');
        assert.ok(s.offer.isOpen() && s.classes.has('open'));
        s.run(4900);
        assert.ok(s.offer.isOpen());
        s.run(200);
        assert.ok(!s.offer.isOpen() && !s.classes.has('open'));
    });
    it('GO takes it, for the song it was offered for', async () => {
        const s = setup();
        s.offer.open('spotify:track:A');
        await s.offer.accept();
        assert.deepEqual(s.sent, [{ url: 'http://spotify/command',
                                    body: { command: 'mots', uri: 'spotify:track:A' } }]);
        assert.ok(!s.offer.isOpen());
    });
    it('without a song, for what plays', async () => {
        const s = setup();
        s.offer.open();
        await s.offer.accept();
        assert.deepEqual(s.sent[0].body, { command: 'mots' });
    });
    it('opening again starts the time again', () => {
        const s = setup();
        s.offer.open('spotify:track:A');
        s.run(4000);
        s.offer.open('spotify:track:B');
        s.run(4000);
        assert.ok(s.offer.isOpen());
    });
    it('closed, nothing is sent', () => {
        const s = setup();
        s.offer.open('spotify:track:A');
        s.offer.close();
        assert.ok(!s.offer.isOpen());
        assert.deepEqual(s.sent, []);
    });
});
