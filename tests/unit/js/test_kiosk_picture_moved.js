// BeoSound 5c
// SPDX-License-Identifier: GPL-3.0-or-later
/**
 * The GNOME extension's picture window (VacuumTube on the BS5): moved to another
 * monitor by the user it stays there, until it is moved back or closed.
 * Runs the extension's own class against a small stand-in for GNOME Shell.
 */
const fs = require('fs');
const path = require('path');
const assert = require('assert');

const BS5 = 1, TV = 0;
const SOURCE = path.join(__dirname, '../../../tools/pc/gnome-extension/bs5-kiosk@beosound5c/extension.js');

function setup() {
    const timers = new Map();
    let nextTimer = 1, monitorsChanged = null, clock = 0;
    const windows = [];
    const manager = {
        bs5: BS5,
        tv: TV,
        get_monitor_for_connector: c => (c === 'HDMI-1' ? manager.bs5 : c === 'DVI-D-1' ? manager.tv : -1),
        connect: (_name, cb) => { monitorsChanged = cb; return 1; },
        disconnect: () => { monitorsChanged = null; },
    };
    const geometry = [{ x: 0, y: 0 }, { x: 3840, y: 0 }];
    const global = {
        get_window_actors: () => windows.map(w => w.actor),
        backend: { get_monitor_manager: () => manager },
        display: { get_monitor_geometry: i => geometry[i], get_n_monitors: () => 2 },
    };
    const GLib = {
        PRIORITY_DEFAULT: 0, SOURCE_REMOVE: false,
        get_monotonic_time: () => clock,
        timeout_add: (_p, _ms, cb) => { timers.set(nextTimer, cb); return nextTimer++; },
        source_remove: id => timers.delete(id),
    };
    const Gio = {
        DBusExportedObject: { wrapJSObject: () => ({ export() {}, unexport() {} }) },
        DBus: {}, BusType: {}, BusNameWatcherFlags: {},
        bus_watch_name: () => 1, bus_unwatch_name() {},
    };
    const code = fs.readFileSync(SOURCE, 'utf8')
        .replace(/^import .*$/gm, '').replace('export default class', 'class');
    const PictureWindow = new Function('Clutter', 'Cogl', 'Gio', 'GLib', 'GObject', 'Meta',
        'Shell', 'Extension', 'global', 'console', `${code}; return PictureWindow;`)(
        { AnimationMode: {} }, {}, Gio, GLib, { registerClass: c => c },
        { WindowType: { NORMAL: 0 } }, { GLSLEffect: class {
            get_uniform_location() {} set_uniform_float() {} queue_repaint() {} } },
        class {}, global, { log() {}, warn() {} });

    function openWindow() {
        const handlers = {};
        const win = {
            rect: { x: 100, y: 100, width: 1280, height: 720 }, above: false, full: false,
            get_wm_class: () => 'VacuumTube', get_wm_class_instance: () => '',
            get_window_type: () => 0, is_fullscreen: () => win.full,
            make_fullscreen() { win.full = true; }, unmake_fullscreen() { win.full = false; }, is_maximized: () => false,
            get_monitor: () => (win.rect.x >= 3840 ? BS5 : TV),
            get_frame_rect: () => ({ ...win.rect }), get_buffer_rect: () => ({ ...win.rect }),
            get_compositor_private: () => win.actor,
            make_above() { win.above = true; }, unmake_above() { win.above = false; },
            raise() {}, lower() {}, move_to_monitor(i) { win.move_resize_frame(true, geometry[i].x + 9, 9, win.rect.width, win.rect.height); },
            move_resize_frame(_user, x, y, width, height) {
                const move = () => { win.rect = { x, y, width, height }; win.emit('position-changed'); };
                if (win.late) win.late.push(move); else move();
            },
            connect(name, cb) { handlers[name] = cb; return name; },
            disconnect(name) { delete handlers[name]; },
            emit(name) { handlers[name]?.(); },
        };
        win.actor = {
            meta_window: win, opacity: 255, effects: new Set(),
            add_effect_with_name(n) { this.effects.add(n); },
            remove_effect_by_name(n) { this.effects.delete(n); },
            remove_all_transitions() {},
            ease({ opacity, onComplete }) { this.opacity = opacity; onComplete?.(); },
        };
        windows.push(win);
        return win;
    }
    return {
        manager, openWindow, picture: new PictureWindow(),
        settle() { for (const [id, cb] of [...timers]) { timers.delete(id); cb(); } },
        monitorsChange() { monitorsChanged(); },
        close(win) { windows.splice(windows.indexOf(win), 1); win.emit('unmanaged'); },
        moveTo(win, monitor) { win.move_resize_frame(true, geometry[monitor].x + 50, 50, 1024, 576); },
    };
}

const tests = {
    'asked for, it comes to the BS5'() {
        const s = setup(), win = s.openWindow();
        assert.strictEqual(s.picture.Show(), true);
        assert.strictEqual(win.get_monitor(), BS5);
        assert(win.above);
    },
    'moved by the user, it stays there, whole'() {
        const s = setup(), win = s.openWindow();
        s.picture.Show(); s.settle();
        s.moveTo(win, TV); s.settle();
        const there = { ...win.rect };
        assert.strictEqual(s.picture.Show(), false);
        s.picture.Hide(); s.settle();
        assert.strictEqual(s.picture.Show(), false);
        assert.deepStrictEqual(win.rect, there);
        assert(!win.above);
        assert.strictEqual(win.actor.opacity, 255);
        assert.strictEqual(win.actor.effects.size, 0);
    },
    'full screen before, it is full screen again where the user moves it'() {
        const s = setup(), win = s.openWindow();
        for (let time = 0; time < 2; time++) {      // and the next time too
            win.full = true;
            assert.strictEqual(s.picture.Show(), true);
            assert(!win.full);
            s.settle();
            s.moveTo(win, TV); s.settle();
            assert(win.full);
            assert.strictEqual(win.get_monitor(), TV);
            s.moveTo(win, BS5);
        }
    },
    'in a window before, it stays in a window'() {
        const s = setup(), win = s.openWindow();
        s.picture.Show(); s.settle();
        s.moveTo(win, TV); s.settle();
        assert(!win.full);
    },
    'asked for again before the move has settled, it stays too'() {
        const s = setup(), win = s.openWindow();
        s.picture.Show(); s.settle();
        s.moveTo(win, TV);
        assert.strictEqual(s.picture.Show(), false);
        assert.strictEqual(win.get_monitor(), TV);
    },
    'moved back to the BS5, it is the picture again'() {
        const s = setup(), win = s.openWindow();
        s.picture.Show(); s.settle();
        s.moveTo(win, TV); s.settle();
        s.moveTo(win, BS5);
        assert.strictEqual(s.picture.Show(), true);
        assert(win.above);
    },
    'sent to the TV it fills it, and stays; brought back it is the picture'() {
        const s = setup(), win = s.openWindow(), first = { ...win.rect };
        s.picture.Show(); s.settle();
        s.picture.Hide();                              // the song menu is open
        assert.strictEqual(s.picture.IsOn('DVI-D-1'), false);
        assert.strictEqual(s.picture.SendTo('DVI-D-1'), true);
        s.settle();
        assert(win.full);
        assert.strictEqual(win.actor.opacity, 255);
        assert.strictEqual(s.picture.IsOn('DVI-D-1'), true);
        assert.strictEqual(s.picture.Show(), false);
        assert.strictEqual(win.get_monitor(), TV);
        assert.strictEqual(s.picture.BringBack(), true);
        s.settle();
        assert(!win.full && win.above);
        assert.strictEqual(win.get_monitor(), BS5);
        assert.strictEqual(s.picture.Show(), true);
        s.picture._release();                          // given back: where it was at first
        assert.deepStrictEqual(win.rect, first);
        assert(!win.full);
    },
    'PLAYING asks for it before it has left: it goes to the TV all the same'() {
        const s = setup(), win = s.openWindow();
        win.full = true;
        s.picture.Show(); s.settle();
        win.late = [];                                 // the app answers later
        assert.strictEqual(s.picture.SendTo('DVI-D-1'), true);
        assert.strictEqual(s.picture.Show(), false);
        s.settle();
        assert.strictEqual(s.picture.Show(), false);
        win.late.forEach(move => move()); win.late = null;
        s.settle(); s.settle();
        assert(win.full);
        assert.strictEqual(win.get_monitor(), TV);
        assert.strictEqual(s.picture.Show(), false);
        s.moveTo(win, BS5);                            // there; now moved back by hand
        assert.strictEqual(s.picture.Show(), true);
    },
    'it never gets there: the BS5 can have it again'() {
        const s = setup(), win = s.openWindow();
        s.picture.Show(); s.settle();
        win.move_to_monitor = () => {};
        s.picture.SendTo('DVI-D-1');
        for (let i = 0; i < 25; i++) s.settle();
        assert.strictEqual(s.picture.Show(), true);
    },
    'the TV goes: the picture comes back'() {
        const s = setup(), win = s.openWindow();
        s.picture.SendTo('DVI-D-1'); s.settle();
        s.manager.tv = -1; s.monitorsChange();
        assert.strictEqual(s.picture.Show(), true);
        assert.strictEqual(win.get_monitor(), BS5);
    },
    'no such screen, or no window: nothing happens'() {
        const s = setup();
        assert.strictEqual(s.picture.SendTo('DVI-D-1'), false);
        const win = s.openWindow(), first = { ...win.rect };
        assert.strictEqual(s.picture.SendTo('DP-9'), false);
        assert.strictEqual(s.picture.SendTo('HDMI-1'), false);
        assert.deepStrictEqual(win.rect, first);
    },
    'closed and opened again, it comes to the BS5'() {
        const s = setup(), win = s.openWindow();
        s.picture.Show(); s.settle();
        s.moveTo(win, TV); s.settle();
        s.close(win);
        const next = s.openWindow();
        assert.strictEqual(s.picture.Show(), true);
        assert.strictEqual(next.get_monitor(), BS5);
    },
    'moved because a monitor went (standby), it comes back'() {
        const s = setup(), win = s.openWindow();
        s.picture.Show(); s.settle();
        s.manager.bs5 = -1; s.monitorsChange();
        s.moveTo(win, TV); s.settle();
        assert.strictEqual(s.picture.Show(), false);
        s.manager.bs5 = BS5; s.monitorsChange();
        assert.strictEqual(s.picture.Show(), true);
        assert.strictEqual(win.get_monitor(), BS5);
    },
};

let failed = 0;
for (const [name, run] of Object.entries(tests)) {
    try { run(); console.log(`  ✓ ${name}`); }
    catch (e) { failed++; console.log(`  ✗ ${name}\n    ${e.message}`); }
}
console.log(`${Object.keys(tests).length - failed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
