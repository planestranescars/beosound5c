// BS5 kiosk placer: GNOME on Wayland won't let an app choose its monitor, so
// the shell does it. Any window whose app id is "bs5kiosk" (run-on-pc.sh starts
// Firefox with --name bs5kiosk) is kept on the BS5 output, fullscreen.
// Your normal Firefox windows are untouched.
//
// A one-shot move isn't enough: Firefox's own --kiosk fullscreen request can
// land after ours and drag the window back to the monitor it started on. So the
// window is watched for its whole life, and put back whenever it moves off the
// BS5 or leaves fullscreen.
//
// It also shows Spotify's window over the kiosk when tools/pc/spotify-overlay.py
// asks (D-Bus, see IFACE), and gives the window back when that helper exits. In
// the kiosk's "cinema" layout only its picture is drawn, moved into the frame.
//
// And VacuumTube's (YouTube) as a picture within the kiosk's "cinema" layout,
// with the wheel's circle cut out of it so that the arcs stay visible. Asked by
// services/sources/youtube (D-Bus, see PICTURE_IFACE). Moved to another monitor
// by the user, it is left there until it is moved back to the BS5.

import Clutter from 'gi://Clutter';
import Cogl from 'gi://Cogl';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const APP_ID = 'bs5kiosk';
const CONNECTOR = 'HDMI-1';   // GNOME's name for the BS5 (kernel: HDMI-A-1)
const SETTLE_MS = 250;        // debounce: let a burst of moves finish first

const FADE_MS = 400;
const OVERLAY_HELPER = 'org.beosound5c.SpotifyOverlay';
const IFACE = `<node><interface name="org.beosound5c.Kiosk">
  <method name="Prepare"/><method name="Show"/><method name="Hide"/>
  <method name="ShowPart">
    <arg name="x" type="i" direction="in"/><arg name="y" type="i" direction="in"/>
    <arg name="width" type="i" direction="in"/><arg name="height" type="i" direction="in"/>
    <arg type="b" direction="out"/>
  </method>
  <method name="Snapshot"><arg type="s" direction="out"/></method>
</interface></node>`;

const PICTURE_APP = 'rocks.shy.vacuumtube';
const PICTURE_HELPER = 'org.beosound5c.YouTube';
const PICTURE_IFACE = `<node><interface name="org.beosound5c.Picture">
  <method name="Show"><arg type="b" direction="out"/></method>
  <method name="Hide"/>
  <method name="SendTo">
    <arg name="connector" type="s" direction="in"/><arg type="b" direction="out"/>
  </method>
  <method name="BringBack"><arg type="b" direction="out"/></method>
  <method name="IsOn">
    <arg name="connector" type="s" direction="in"/><arg type="b" direction="out"/>
  </method>
</interface></node>`;
// On the BS5's screen, as in the kiosk (web/styles.css: .canvas-video, .canvas-shade)
const PICTURE = {x: 0, y: 0, width: 1024, height: 576};
const TRAVEL_TRIES = 20;     // times SETTLE_MS, to get to a TV
const PICTURE_NO_MASK = {x: 0, y: 55, width: 826, height: 465};  // left of the circle
const WHEEL = {x: 1146, y: 384, radius: 320};

// Draws a window without what lies within the wheel's circle, and of it only
// one part.
const WheelMask = GObject.registerClass(
class WheelMask extends Shell.GLSLEffect {
    vfunc_build_pipeline() {
        this.add_glsl_snippet(Cogl.SnippetHook.FRAGMENT, `
            uniform vec2 win_size;
            uniform vec2 wheel;
            uniform float radius;
            uniform vec4 part;`, `
            vec2 at = cogl_tex_coord_in[0].xy * win_size;
            cogl_color_out *= smoothstep(radius - 0.75, radius + 0.75, distance(at, wheel))
                * step(part.x, at.x) * step(at.x, part.z)
                * step(part.y, at.y) * step(at.y, part.w);`,
            false);
    }

    // The wheel and the part (left, top, right, bottom) in the window's buffer.
    place(width, height, wheelX, wheelY, radius, part = [-1, -1, width + 1, height + 1]) {
        const set = (name, values) =>
            this.set_uniform_float(this.get_uniform_location(name), values.length, values);
        set('win_size', [width, height]);
        set('wheel', [wheelX, wheelY]);
        set('radius', [radius]);
        set('part', part);
        this.queue_repaint();
    }
});

class PictureWindow {
    constructor() {
        this._win = null;       // taken over, with where it was
        this._shown = false;
        this._arrived = false;  // it has been on the BS5 since it was asked for
        this._away = null;      // the window the user moved to another monitor
        this._awayOn = null;    // the connector it was sent to (SendTo)
        this._before = null;    // where it was before it was sent there
        // Windows are also moved when a monitor goes or comes (standby): that
        // isn't the user's doing.
        this._monitorsId = monitorManager().connect('monitors-changed', () => {
            this._arrived = false;
        });
        this._dbus = Gio.DBusExportedObject.wrapJSObject(PICTURE_IFACE, this);
        this._dbus.export(Gio.DBus.session, '/org/beosound5c/Picture');
        this._watch = Gio.bus_watch_name(Gio.BusType.SESSION, PICTURE_HELPER,
            Gio.BusNameWatcherFlags.NONE, null, () => this._release());
    }

    destroy() {
        Gio.bus_unwatch_name(this._watch);
        monitorManager().disconnect(this._monitorsId);
        this._dbus.unexport();
        this._release();
        this._stay();
    }

    // Full screen on another monitor (a TV), until BringBack, or the user moves
    // it back, or that monitor goes.
    SendTo(connector) {
        const index = monitorManager().get_monitor_for_connector(connector);
        const win = index < 0 || connector === CONNECTOR ? null : this._find();
        if (!win)
            return false;
        if (!this._away)
            this._before = this._home && this._win === win ? this._home : this._whereIs(win);
        this._release(false, false);
        this._away = win;
        this._awayOn = connector;
        if (win.minimized)
            win.unminimize();
        this._travel(win, connector, TRAVEL_TRIES);
        console.log(`[bs5-kiosk] picture sent to ${connector}`);
        return true;
    }

    // Moves the window there, then makes it full screen. The app answers each
    // change only later, so look again until it is done. On its way it is still
    // on the BS5 for a moment: that doesn't mean it was moved back (_isAway).
    _travel(win, connector, tries) {
        const index = monitorManager().get_monitor_for_connector(connector);
        const there = win.get_monitor() === index;
        this._travelling = false;
        if (index < 0 || (there && win.is_fullscreen()))
            return;
        if (!tries) {
            console.warn(`[bs5-kiosk] picture: ${there ? 'not full screen' : 'did not get'} on ${connector}`);
            return;
        }
        this._travelling = true;
        if (there) {
            win.make_fullscreen();
            win.raise();
        } else if (win.is_fullscreen()) {
            win.unmake_fullscreen();
        } else {
            win.move_to_monitor(index);
        }
        this._travelTimer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, SETTLE_MS, () => {
            this._travelTimer = 0;
            if (this._away === win && this._find() === win)
                this._travel(win, connector, tries - 1);
            else
                this._travelling = false;
            return GLib.SOURCE_REMOVE;
        });
    }

    BringBack() {
        const before = this._before;
        this._stay();
        if (!this.Show())
            return false;
        if (before)
            this._home = before;    // not the TV, when it is given back
        return true;
    }

    IsOn(connector) {
        const index = monitorManager().get_monitor_for_connector(connector);
        const win = index < 0 ? null : this._find();
        return !!win && win.get_monitor() === index;
    }

    _whereIs(win) {
        return {rect: win.get_frame_rect(), fullscreen: win.is_fullscreen(),
            monitor: win.get_monitor()};
    }

    // No longer away.
    _stay() {
        this._away = this._awayOn = this._before = null;
        if (this._travelTimer)
            GLib.source_remove(this._travelTimer);
        this._travelTimer = 0;
        this._travelling = false;
    }

    // Returns whether the picture is there, masked or not.
    Show() {
        const index = monitorManager().get_monitor_for_connector(CONNECTOR);
        this._checkMoved();
        if (index < 0 || this._isAway(index))
            return false;
        const win = this._take();
        if (!win)
            return false;
        if (win.minimized)
            win.unminimize();
        if (win.is_fullscreen())
            win.unmake_fullscreen();
        if (win.is_maximized?.() ?? win.get_maximized?.())
            win.unmaximize(Meta.MaximizeFlags?.BOTH);
        this._place(index);
        if (!this._shown) {
            this._shown = true;
            this._shownAt = GLib.get_monotonic_time();
            win.make_above();
            win.raise();
            this._fade(255);
        }
        return true;
    }

    Hide() {
        const win = this._win;
        if (!win || !this._shown)
            return;
        this._shown = false;
        this._hiddenAt = GLib.get_monotonic_time();
        this._fade(1, () => {
            if (this._win === win && !this._shown) {
                win.unmake_above();
                win.lower();
            }
        });
    }

    // Left alone where the user moved it, until it is back on the BS5 or closed.
    _isAway(index) {
        if (this._away && (this._away !== this._find() ||
            (!this._travelling && this._away.get_monitor() === index) ||
            (this._awayOn && monitorManager().get_monitor_for_connector(this._awayOn) < 0)))
            this._stay();
        return this._away !== null;
    }

    // Shown on the BS5 and now on another monitor: the user moved it there.
    _checkMoved() {
        const index = monitorManager().get_monitor_for_connector(CONNECTOR);
        const win = this._win;
        if (!win || !this._shown || index < 0)
            return;
        if (win.get_monitor() === index) {
            this._arrived = true;
        } else if (this._arrived && win.get_monitor() >= 0) {
            this._release(false);
            this._away = win;
            console.log('[bs5-kiosk] picture moved off the BS5 by the user: left there');
        }
    }

    _moved() {
        this._fit();
        if (this._moveTimer)
            GLib.source_remove(this._moveTimer);
        this._moveTimer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, SETTLE_MS, () => {
            this._moveTimer = 0;
            this._checkMoved();
            return GLib.SOURCE_REMOVE;
        });
    }

    _find() {
        for (const actor of global.get_window_actors()) {
            const win = actor.meta_window;
            const ids = [win.get_wm_class(), win.get_wm_class_instance(),
                win.get_sandboxed_app_id?.()].map(id => (id || '').toLowerCase());
            if (win.get_window_type() === Meta.WindowType.NORMAL &&
                ids.some(id => id === PICTURE_APP || id === 'vacuumtube'))
                return win;
        }
        return null;
    }

    _take() {
        if (this._win)
            return this._win;
        const win = this._find();
        if (!win)
            return null;
        this._win = win;
        this._home = this._whereIs(win);
        this._hiddenAt = 0;
        this._signals = [
            win.connect('unmanaged', () => this._forget()),
            win.connect('size-changed', () => this._fit()),
            win.connect('position-changed', () => this._moved()),
            // Clicked in the dock while hidden: the user wants it on the desktop.
            win.connect('notify::appears-focused', () => {
                if (win.appears_focused && !this._shown && this._hiddenAt &&
                    GLib.get_monotonic_time() - this._hiddenAt > 5000000)
                    this._release();
            }),
        ];
        return win;
    }

    _place(index) {
        const at = this._mask() ? PICTURE : PICTURE_NO_MASK;
        const mon = global.display.get_monitor_geometry(index);
        this._monitor = mon;
        const want = {x: mon.x + at.x, y: mon.y + at.y, width: at.width, height: at.height};
        const now = this._win.get_frame_rect();
        if (['x', 'y', 'width', 'height'].some(k => now[k] !== want[k]))
            this._win.move_resize_frame(false, want.x, want.y, want.width, want.height);
        this._fit();
    }

    // The mask, or null if this shell can't (then the window keeps clear).
    _mask() {
        if (this._effect || this._noMask)
            return this._effect;
        const actor = this._win.get_compositor_private();
        try {
            const effect = new WheelMask();
            actor.add_effect_with_name('bs5-wheel', effect);
            this._effect = effect;
        } catch (e) {
            this._noMask = true;
            this._effect = null;
            console.warn(`[bs5-kiosk] no mask: ${e}`);
        }
        return this._effect;
    }

    _fit() {
        if (!this._effect || !this._win || !this._monitor)
            return;
        const buffer = this._win.get_buffer_rect();
        this._effect.place(buffer.width, buffer.height,
            this._monitor.x + WHEEL.x - buffer.x, this._monitor.y + WHEEL.y - buffer.y,
            WHEEL.radius);
    }

    _fade(opacity, done) {
        const actor = this._win?.get_compositor_private();
        if (!actor)
            return;
        actor.remove_all_transitions();
        actor.ease({
            opacity, duration: FADE_MS,
            mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            onComplete: () => done?.(),
        });
    }

    _forget() {
        const win = this._win;
        for (const id of this._signals ?? []) {
            try { win.disconnect(id); } catch (_e) { /* window already gone */ }
        }
        this._signals = null;
        this._win = null;
        this._effect = null;
        this._monitor = null;
        this._shown = false;
        this._arrived = false;
        if (this._moveTimer)
            GLib.source_remove(this._moveTimer);
        this._moveTimer = 0;
    }

    _release(goHome = true, whole = true) {
        const win = this._win;
        if (!win)
            return;
        const home = this._home, actor = win.get_compositor_private();
        if (actor) {
            actor.remove_all_transitions();
            actor.remove_effect_by_name('bs5-wheel');
            actor.opacity = 255;
        }
        this._forget();
        win.unmake_above();
        if (!goHome) {
            // Taken out of full screen only to fit the BS5's frame
            if (home.fullscreen && whole)
                win.make_fullscreen();
            return;
        }
        if (home.monitor >= 0 && home.monitor < global.display.get_n_monitors())
            win.move_resize_frame(false, home.rect.x, home.rect.y, home.rect.width, home.rect.height);
        if (home.fullscreen)
            win.make_fullscreen();
    }
}

function monitorManager() {
    return global.backend.get_monitor_manager?.() ?? Meta.MonitorManager.get();
}

class SpotifyOverlay {
    constructor() {
        this._win = null;       // taken over, with its original monitor
        this._shown = false;
        this._effect = null;    // framed: only its picture is drawn
        this._dbus = Gio.DBusExportedObject.wrapJSObject(IFACE, this);
        this._dbus.export(Gio.DBus.session, '/org/beosound5c/Kiosk');
        this._watch = Gio.bus_watch_name(Gio.BusType.SESSION, OVERLAY_HELPER,
            Gio.BusNameWatcherFlags.NONE, null, () => this._release());
    }

    destroy() {
        Gio.bus_unwatch_name(this._watch);
        this._dbus.unexport();
        this._release();
    }

    // Put Spotify on the BS5, not yet visible, so its full-screen button can
    // be pressed there. Opacity 1 of 255: an unpainted window draws no frames.
    Prepare() {
        const win = this._take();
        const index = this._bs5();
        if (!win || index < 0)
            return;
        if (win.minimized)
            win.unminimize();
        if (!this._shown)
            this._fade(win, 1, 0);
        if (win.get_monitor() !== index) {
            if (win.is_fullscreen())
                win.unmake_fullscreen();
            win.move_to_monitor(index);
        }
        win.make_above();
        win.raise();
    }

    Show() {
        this._show(null);
    }

    // Only this part of the window, its picture, fitted into the frame of the
    // kiosk's "cinema" layout. Returns whether it is (if this shell can't, the
    // whole window is shown).
    ShowPart(x, y, width, height) {
        return this._show(width > 0 && height > 0 ? {x, y, width, height} : null);
    }

    _show(part) {
        const win = this._take();
        const index = this._bs5();
        if (!win || index < 0 || win.get_monitor() !== index)
            return false;
        if (win.minimized)
            win.unminimize();
        if (part)
            this._frame(index, part);
        else
            this._unframe();
        this._shown = true;
        win.make_above();
        win.raise();
        this._fade(win, 255, FADE_MS);
        return this._effect !== null;
    }

    // Where its picture is within the window differs from video to video
    // (spotify-overlay.py reads it). Scale and move the window so that just that
    // part fills the frame, as far as its shape allows, from the left and
    // in the middle from top to bottom.
    _frame(index, part) {
        const win = this._win, actor = win.get_compositor_private();
        const mon = global.display.get_monitor_geometry(index);
        try {
            if (!this._effect) {
                const effect = new WheelMask();
                actor.add_effect_with_name('bs5-frame', effect);
                // A full-screen window may be put on the screen without being drawn.
                global.compositor.disable_unredirect();
                this._effect = effect;
            }
            const frame = win.get_frame_rect(), buffer = win.get_buffer_rect();
            const left = frame.x - buffer.x + part.x, top = frame.y - buffer.y + part.y;
            const scale = Math.min(PICTURE.width / part.width, PICTURE.height / part.height);
            const moveX = mon.x + PICTURE.x - buffer.x - scale * left;
            // A film's picture is less high than the frame: in its middle, so
            // it sits where a 16:9 one does
            const lower = Math.max(0, (PICTURE.height - scale * part.height) / 2);
            const moveY = mon.y + PICTURE.y + lower - buffer.y - scale * top;
            actor.set_pivot_point(0, 0);
            actor.set_scale(scale, scale);
            actor.translation_x = moveX;
            actor.translation_y = moveY;
            this._effect.place(buffer.width, buffer.height,
                (mon.x + WHEEL.x - buffer.x - moveX) / scale,
                (mon.y + WHEEL.y - buffer.y - moveY) / scale, WHEEL.radius / scale,
                // a hair less, or scaling mixes in what is next to it
                [left + 0.75, top + 0.75, left + part.width - 0.75, top + part.height - 0.75]);
        } catch (e) {
            console.warn(`[bs5-kiosk] not framed: ${e}`);
            this._unframe();
        }
    }

    _unframe() {
        if (!this._effect)
            return;
        this._effect = null;
        global.compositor.enable_unredirect();
        const actor = this._win?.get_compositor_private();
        if (actor) {
            actor.remove_effect_by_name('bs5-frame');
            actor.set_scale(1, 1);
            actor.translation_x = actor.translation_y = 0;
        }
    }

    // Spotify's window as it is, unframed, as a picture in a file of the user's
    // own: to check where things are in it.
    SnapshotAsync(_params, invocation) {
        this._snapshot().then(
            path => invocation.return_value(new GLib.Variant('(s)', [path])),
            e => invocation.return_dbus_error('org.beosound5c.Error', `${e}`));
    }

    async _snapshot() {
        const actor = this._win?.get_compositor_private();
        if (!actor || !this._shown)
            throw new Error('not shown');   // hidden it is almost transparent
        const content = actor.paint_to_content(null);
        const texture = content.get_texture();
        const path = GLib.build_filenamev([GLib.get_user_runtime_dir(), 'bs5-spotify.png']);
        const file = Gio.File.new_for_path(path);
        const stream = file.replace(null, false,
            Gio.FileCreateFlags.PRIVATE | Gio.FileCreateFlags.REPLACE_DESTINATION, null);
        await new Promise((resolve, reject) => {
            Shell.Screenshot.composite_to_stream(texture, 0, 0, -1, -1, 1,
                null, 0, 0, 1, stream, (_o, res) => {
                    try {
                        resolve(Shell.Screenshot.composite_to_stream_finish(res));
                    } catch (e) {
                        reject(e);
                    }
                });
        });
        stream.close(null);
        return path;
    }

    Hide() {
        const win = this._win;
        if (!win)
            return;
        this._shown = false;
        this._fade(win, 1, FADE_MS, () => {
            if (this._win === win && !this._shown) {
                win.unmake_above();
                win.lower();
                this._unframe();
            }
        });
    }

    _bs5() {
        return monitorManager().get_monitor_for_connector(CONNECTOR);
    }

    _take() {
        if (this._win)
            return this._win;
        let best = null, area = 0;
        for (const actor of global.get_window_actors()) {
            const win = actor.meta_window;
            const ids = [win.get_wm_class(), win.get_wm_class_instance(),
                win.get_sandboxed_app_id?.()].map(id => (id || '').toLowerCase());
            if (win.get_window_type() !== Meta.WindowType.NORMAL ||
                !ids.some(id => id === 'spotify' || id === 'com.spotify.client'))
                continue;
            const r = win.get_frame_rect();
            if (r.width * r.height > area) {   // not the miniplayer
                best = win;
                area = r.width * r.height;
            }
        }
        if (!best)
            return null;
        this._win = best;
        this._home = best.get_monitor();
        this._signals = [
            best.connect('unmanaged', () => this._forget()),
            // Clicked in the dock while hidden: the user wants it on the desktop.
            best.connect('notify::appears-focused', () => {
                if (best.appears_focused && !this._shown && this._hiddenLongEnough())
                    this._release();
            }),
        ];
        this._takenAt = GLib.get_monotonic_time();
        return best;
    }

    // Prepare/fullscreen can themselves focus the window for a moment.
    _hiddenLongEnough() {
        return !this._win?.is_above() &&
            GLib.get_monotonic_time() - this._takenAt > 5000000;
    }

    _fade(win, opacity, duration, done) {
        const actor = win.get_compositor_private();
        if (!actor)
            return;
        actor.remove_all_transitions();
        if (!duration) {
            actor.opacity = opacity;
            done?.();
            return;
        }
        actor.ease({
            opacity, duration,
            mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            onComplete: () => done?.(),
        });
    }

    _forget() {
        for (const id of this._signals ?? []) {
            try { this._win.disconnect(id); } catch (_e) { /* window already gone */ }
        }
        this._unframe();
        this._signals = null;
        this._win = null;
        this._shown = false;
    }

    _release() {
        const win = this._win;
        if (!win)
            return;
        const home = this._home;
        this._forget();
        win.unmake_above();
        if (home >= 0 && home !== win.get_monitor() &&
            home < global.display.get_n_monitors()) {
            if (win.is_fullscreen())
                win.unmake_fullscreen();
            win.move_to_monitor(home);
        }
        this._fade(win, 255, 0);
    }
}

export default class Bs5KioskPlacer extends Extension {
    enable() {
        this._watched = new Map();   // MetaWindow -> {signals, timer}
        this._overlay = new SpotifyOverlay();
        this._picture = new PictureWindow();
        this._createdId = global.display.connect('window-created',
            (_display, win) => this._consider(win));
        for (const actor of global.get_window_actors())
            this._consider(actor.meta_window);
    }

    disable() {
        this._overlay?.destroy();
        this._overlay = null;
        this._picture?.destroy();
        this._picture = null;
        if (this._createdId)
            global.display.disconnect(this._createdId);
        this._createdId = null;
        for (const win of [...this._watched.keys()])
            this._unwatch(win);
        this._watched = null;
    }

    _isKiosk(win) {
        const ids = [win.get_wm_class(), win.get_wm_class_instance(),
            win.get_sandboxed_app_id?.()];
        return ids.some(id => (id || '').toLowerCase() === APP_ID);
    }

    _consider(win) {
        if (!win || win.get_window_type() !== Meta.WindowType.NORMAL)
            return;
        if (this._isKiosk(win)) {
            this._watch(win);
            return;
        }
        // The app id can arrive just after the window is created.
        const id = win.connect('notify::wm-class', () => {
            if (this._isKiosk(win)) {
                win.disconnect(id);
                this._watch(win);
            }
        });
    }

    _watch(win) {
        if (this._watched.has(win))
            return;
        const entry = {signals: [], timer: 0};
        this._watched.set(win, entry);
        const check = () => this._schedule(win);
        entry.signals.push(
            win.connect('position-changed', check),
            win.connect('notify::fullscreen', check),
            win.connect('shown', check),
            win.connect('unmanaged', () => this._unwatch(win)));
        this._monitorsId ??= monitorManager().connect('monitors-changed', () => {
            for (const w of this._watched.keys())
                this._schedule(w);
        });
        this._schedule(win);
    }

    _unwatch(win) {
        const entry = this._watched?.get(win);
        if (!entry)
            return;
        for (const id of entry.signals) {
            try { win.disconnect(id); } catch (_e) { /* window already gone */ }
        }
        if (entry.timer)
            GLib.source_remove(entry.timer);
        this._watched.delete(win);
        if (this._watched.size === 0 && this._monitorsId) {
            monitorManager().disconnect(this._monitorsId);
            this._monitorsId = null;
        }
    }

    _schedule(win) {
        const entry = this._watched?.get(win);
        if (!entry)
            return;
        if (entry.timer)
            GLib.source_remove(entry.timer);
        entry.timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, SETTLE_MS, () => {
            entry.timer = 0;
            this._enforce(win);
            return GLib.SOURCE_REMOVE;
        });
    }

    _enforce(win) {
        const index = monitorManager().get_monitor_for_connector(CONNECTOR);
        if (index < 0)
            return;   // BS5 not connected/enabled: leave the window alone
        const onBs5 = win.get_monitor() === index;
        if (onBs5 && win.is_fullscreen())
            return;   // already right; this is what ends the signal loop
        if (!onBs5) {
            // One step at a time, each in its own round: Firefox answers a
            // change only later. All at once, the window stayed fullscreen on
            // the wrong monitor and this ran again and again.
            if (win.is_fullscreen())
                win.unmake_fullscreen();
            else
                win.move_to_monitor(index);
            this._schedule(win);
            return;
        }
        win.make_fullscreen();
        console.log(`[bs5-kiosk] kept kiosk on ${CONNECTOR} (monitor ${index})`);
    }
}
