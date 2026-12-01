/**
 * The wheel chooses the full-screen view on PLAYING, and it stays chosen.
 *
 * Run with: node --test tests/unit/js/test_playing_views.js
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const SRC = fs.readFileSync(path.join(__dirname, '../../../web/js/immersive-mode.js'), 'utf8');

function setup({ full = true, stored = {}, route = 'menu/playing' } = {}) {
    let now = 10000;
    const timers = [];
    const on = new Set();
    const classList = { add() {}, remove() {}, toggle(c, v) { v ? on.add(c) : on.delete(c); }, contains: () => false };
    const el = () => ({ classList: { ...classList, toggle() {} }, style: { setProperty() {}, removeProperty() {} },
        querySelector: () => null, children: [], appendChild() {} });
    const container = el();
    const window = { uiStore: { currentRoute: route, menuVisible: false, mediaInfo: { state: 'playing' },
        setMenuVisible() {} }, AppConfig: {} };
    vm.runInContext(SRC, vm.createContext({
        window, console: { log() {} }, performance: { now: () => now },
        localStorage: { getItem: k => stored[k], setItem: (k, v) => { stored[k] = v; } },
        setTimeout: (fn) => timers.push(fn), clearTimeout() {},
        document: { readyState: 'complete', body: { classList }, createElement: el,
            getElementById: () => container, addEventListener() {} },
    }));
    timers.splice(0).forEach(f => f());
    if (full) window.ImmersiveMode.enter();
    return { stored, on, mode: window.ImmersiveMode,
        turn(direction, times = 3, gap = 50) {
            let claimed;
            for (let i = 0; i < times; i++) { now += gap; claimed = window.ImmersiveMode.turn(direction); }
            return claimed;
        },
        wait(ms) { now += ms; } };
}

describe('views on PLAYING', () => {
    it('change with a deliberate turn and are remembered', () => {
        const s = setup();
        assert.equal(s.mode.view, 'orbit');
        s.turn('clock');
        assert.equal(s.mode.view, 'dock');
        assert.equal(setup({ stored: s.stored }).mode.view, 'dock');
    });
    it('go round in both directions', () => {
        const s = setup();
        s.turn('counter');
        assert.equal(s.mode.view, 'edge');
        s.wait(2000);
        s.turn('clock');
        assert.equal(s.mode.view, 'orbit');
    });
    it('ignore a nudge', () => {
        const s = setup();
        s.turn('clock', 2);
        assert.equal(s.mode.view, 'orbit');
        s.wait(1000);
        s.turn('clock', 2);
        assert.equal(s.mode.view, 'orbit');
    });
    it('change once in one long turn, not several times', () => {
        const s = setup();
        s.turn('clock', 40);
        assert.equal(s.mode.view, 'dock');
    });
    it('leave the wheel alone outside full-screen PLAYING', () => {
        assert.equal(setup({ full: false }).turn('clock'), false);
        assert.equal(setup({ route: 'menu/spotify' }).turn('clock'), false);
    });
    it('survive a stored view that no longer exists', () => {
        const s = setup({ stored: { 'bs5c-playing-view': 'gone' } });
        assert.equal(s.mode.view, 'orbit');
        assert.ok(s.on.has('playing-orbit'));
    });
});
