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
// asks (D-Bus, see IFACE), and gives the window back when that helper exits.

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const APP_ID = 'bs5kiosk';
const CONNECTOR = 'HDMI-1';   // GNOME's name for the BS5 (kernel: HDMI-A-1)
const SETTLE_MS = 250;        // debounce: let a burst of moves finish first

const FADE_MS = 400;
const OVERLAY_HELPER = 'org.beosound5c.SpotifyOverlay';
const IFACE = `<node><interface name="org.beosound5c.Kiosk">
  <method name="Prepare"/><method name="Show"/><method name="Hide"/>
</interface></node>`;

function monitorManager() {
    return global.backend.get_monitor_manager?.() ?? Meta.MonitorManager.get();
}

class SpotifyOverlay {
    constructor() {
        this._win = null;       // taken over, with its original monitor
        this._shown = false;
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
        const win = this._take();
        const index = this._bs5();
        if (!win || index < 0 || win.get_monitor() !== index)
            return;
        if (win.minimized)
            win.unminimize();
        this._shown = true;
        win.make_above();
        win.raise();
        this._fade(win, 255, FADE_MS);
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
        this._createdId = global.display.connect('window-created',
            (_display, win) => this._consider(win));
        for (const actor of global.get_window_actors())
            this._consider(actor.meta_window);
    }

    disable() {
        this._overlay?.destroy();
        this._overlay = null;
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
            if (win.is_fullscreen())
                win.unmake_fullscreen();
            win.move_to_monitor(index);
        }
        win.make_fullscreen();
        console.log(`[bs5-kiosk] kept kiosk on ${CONNECTOR} (monitor ${index})`);
    }
}
