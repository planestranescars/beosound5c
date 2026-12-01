/**
 * YouTube's window is only in the frame while there is room for it.
 *
 * Run with: node --test tests/unit/js/test_picture_window.js
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const SRC = fs.readFileSync(path.join(__dirname, '../../../web/js/picture-window.js'), 'utf8');

function setup({ possible = true, up = true } = {}) {
    let now = 0, tick;
    const asks = [], rooms = [], handlers = {}, classes = new Set();
    const ui = { activeSource: 'youtube', currentRoute: 'menu/playing', menuVisible: false, mediaInfo: { state: 'playing' } };
    const window = { uiStore: ui, ImmersiveMode: { progress: 1 }, DisplaySettings: { get: () => 'cinema' } };
    vm.runInContext(SRC, vm.createContext({
        window, performance: { now: () => now }, setInterval: (f) => { tick = f; },
        fetch: async (u, o) => {
            if (u.endsWith('/router/picture')) { rooms.push(JSON.parse(o.body).room); return { ok: true }; }
            asks.push(JSON.parse(o.body).show);
            if (!up) throw new Error('down');
            return { ok: true, json: async () => ({ shown: asks.at(-1) && possible }) };
        },
        document: { addEventListener: (n, f) => { handlers[n] = f; },
            body: { classList: { toggle: (c, on) => on ? classes.add(c) : classes.delete(c), remove: (c) => classes.delete(c) } } },
    }));
    return { ui, window, asks, rooms, picture: () => classes.has('has-picture'), fire: (n) => handlers[n](),
        async run(ms) { for (let t = 0; t < ms; t += 500) { now += 500; tick(); await new Promise(r => setImmediate(r)); } } };
}

describe('the picture', () => {
    it('comes when the glide has settled, and is asked for again', async () => {
        const s = setup();
        await s.run(500);
        assert.deepEqual(s.asks, []);
        await s.run(1000);
        assert.deepEqual([s.asks, s.picture()], [[true], true]);
        await s.run(8500);
        assert.deepEqual(s.asks, [true, true, true]);
    });
    it('goes at once with the menu, and comes back after it', async () => {
        const s = setup();
        await s.run(2000);
        s.ui.menuVisible = true;
        s.fire('bs5c:menu-visibility');
        assert.equal(s.picture(), false);
        assert.deepEqual(s.asks, [true, false]);
        await s.run(3000);
        s.ui.menuVisible = false;
        await s.run(2000);
        assert.deepEqual([s.asks, s.picture()], [[true, false, true], true]);
    });
    it('stays when paused, and goes for another source or layout', async () => {
        const s = setup();
        await s.run(2000);
        s.ui.mediaInfo.state = 'paused';
        await s.run(1000);
        assert.equal(s.picture(), true);
        s.ui.activeSource = 'spotify';
        await s.run(1000);
        assert.deepEqual([s.asks.at(-1), s.picture()], [false, false]);
        s.ui.activeSource = 'youtube';
        s.window.DisplaySettings.get = () => 'edge';
        await s.run(3000);
        assert.equal(s.picture(), false);
    });
    it('leaves the cover where it cannot be', async () => {
        for (const s of [setup({ possible: false }), setup({ up: false })]) {
            await s.run(6000);
            assert.equal(s.picture(), false);
        }
    });
    it('asks for nothing while something else plays', async () => {
        const s = setup();
        s.ui.activeSource = 'spotify';
        await s.run(20000);
        assert.deepEqual(s.asks, []);
    });
    it('is told to the router for Spotify, again and again, and at once when over', async () => {
        const s = setup();
        s.ui.activeSource = 'spotify';
        await s.run(500);
        assert.deepEqual(s.rooms, []);
        await s.run(9500);
        assert.deepEqual([s.rooms, s.asks, s.picture()], [[true, true, true], [], false]);
        s.ui.menuVisible = true;
        s.fire('bs5c:menu-visibility');
        assert.equal(s.rooms.at(-1), false);
        await s.run(10000);
        assert.equal(s.rooms.length, 4);
    });
});
