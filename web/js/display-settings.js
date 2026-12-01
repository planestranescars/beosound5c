/**
 * What the user chose in SYSTEM > Display.
 *
 * The router keeps it. The copy here makes it apply at once when the UI
 * starts, and is all there is without a router. SYSTEM is a page of its own
 * with its own copy of this script; the two hear of each other's changes
 * through the router and through the browser's storage.
 */
(function () {
    'use strict';

    const KEY = 'bs5c-display';
    const VIEWS = ['orbit', 'dock', 'curve', 'edge', 'cinema'];
    const DEFAULTS = { playing_view: 'orbit' };

    const read = () => {
        try {
            const stored = JSON.parse(localStorage.getItem(KEY) || 'null');
            return stored && typeof stored === 'object' ? stored : {};
        } catch (e) { return {}; }
    };
    let values = read();

    function valid(name, value) {
        if (name === 'playing_view') return VIEWS.includes(value);
        return name === 'show_video' && typeof value === 'boolean';
    }

    function get(name) {
        if (valid(name, values[name])) return values[name];
        if (name === 'show_video') return window.AppConfig?.showVideo !== false;
        return DEFAULTS[name];
    }

    function apply(changes) {
        const before = { playing_view: get('playing_view'), show_video: get('show_video') };
        for (const [name, value] of Object.entries(changes || {})) {
            if (valid(name, value)) values = { ...values, [name]: value };
        }
        try { localStorage.setItem(KEY, JSON.stringify(values)); } catch (e) { /* no storage */ }
        if (before.playing_view !== get('playing_view') || before.show_video !== get('show_video')) {
            document.dispatchEvent(new CustomEvent('bs5c:display-settings'));
        }
    }

    const url = () => `${window.AppConfig?.routerUrl || ''}/router/display`;

    function send(changes) {
        return fetch(url(), { method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(changes) }).catch(() => {});
    }

    function set(name, value) {
        if (!valid(name, value)) return;
        apply({ [name]: value });
        send({ [name]: value });
    }

    async function load() {
        try {
            const resp = await fetch(url(), { cache: 'no-store' });
            if (!resp.ok) return;
            const kept = await resp.json();
            if (VIEWS.includes(kept.playing_view) || typeof kept.show_video === 'boolean') apply(kept);
            else if (Object.keys(values).length) send(values);   // it has nothing yet
        } catch (e) { /* no router */ }
    }

    window.addEventListener?.('storage', (e) => {
        if (e.key === KEY) apply(read());
    });

    window.DisplaySettings = { VIEWS, get, set, apply, load };
})();
