/**
 * The menu dissolves with the laser near its end stops, and is completely
 * gone before the stop.
 *
 * Run with: node --test tests/unit/js/test_menu_presence.js
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const JS = path.join(__dirname, '../../../web/js');

describe('overlayDepth', () => {
    const { overlayDepth } = require(path.join(JS, 'laser-position-mapper.js'));
    it('is nothing in the menu', () => {
        for (const a of [160, 180, 200]) assert.equal(overlayDepth(a), 0);
    });
    it('grows alike towards both ends', () => {
        assert.equal(overlayDepth(203.5), 0.5);
        assert.equal(overlayDepth(156.5), 0.5);
    });
    it('is complete before either stop', () => {
        for (const a of [207, 210, 153, 150]) assert.equal(overlayDepth(a), 1);
    });
});

describe('menu presence', () => {
    global.window = global.window || {};
    const { ViewManager } = require(path.join(JS, 'view-manager.js'));
    function setup() {
        const classes = new Set(), vars = {};
        const menu = { style: { setProperty: (k, v) => { vars[k] = v; } }, classList: {
            add: (c) => classes.add(c), remove: (...cs) => cs.forEach(c => classes.delete(c)),
            toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)) } };
        global.document = { getElementById: (id) => (id === 'mainMenu' ? menu : null), dispatchEvent() {} };
        global.CustomEvent = class {};
        return { vm: new ViewManager(), classes, vars };
    }
    it('fades when hidden and shown', () => {
        const { vm, classes, vars } = setup();
        vm.setMenuVisible(false);
        assert.equal(vars['--menu-presence'], '0.000');
        assert.deepEqual([...classes].sort(), ['menu-gone', 'menu-hiding']);
        vm.setMenuVisible(true);
        assert.equal(vars['--menu-presence'], '1.000');
        assert.deepEqual([...classes], ['menu-showing']);
    });
    it('holds part way with the laser', () => {
        const { vm, classes, vars } = setup();
        vm.setMenuVisible(false);
        vm.setMenuPresence(0.5);
        assert.equal(vars['--menu-presence'], '0.500');
        assert.deepEqual([...classes], ['menu-tracking']);
    });
});
