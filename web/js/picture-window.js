/**
 * YouTube's own window as the picture in the "cinema" layout (Ubuntu PC): asks
 * the YouTube source for it while there is room, which has the GNOME extension
 * place it. Where that isn't possible the cover stays.
 */
(function () {
    'use strict';

    const CHECK_MS = 500;
    const ASK_MS = 4000;       // and again, so that it goes if this page does
    const SETTLE_MS = 700;     // after the glide into full screen

    let shown = false, asked = null, askedAt = -Infinity, roomSince = null, asking = false;

    function room() {
        const ui = window.uiStore;
        return ui?.activeSource === 'youtube' && ui.currentRoute === 'menu/playing'
            && ui.menuVisible !== true && window.ImmersiveMode?.progress >= 1
            && window.DisplaySettings?.get('playing_view') === 'cinema'
            && ['playing', 'paused'].includes(ui.mediaInfo?.state);
    }

    async function check() {
        const now = performance.now();
        const there = room();
        roomSince = there ? roomSince ?? now : null;
        const show = there && now - roomSince >= SETTLE_MS;
        if (asking || (show === asked && (!show || now - askedAt < ASK_MS))) return;
        if (!show && !asked) { asked = false; return; }      // nothing to take away
        asked = show;
        askedAt = now;
        asking = true;
        try {
            const resp = await fetch(`${window.AppConfig?.youtubeServiceUrl || 'http://localhost:8784'}/window`, {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ show }) });
            shown = resp.ok && (await resp.json()).shown === true;
        } catch (e) {
            shown = false;
        }
        asking = false;
        document.body.classList.toggle('has-picture', shown && room());
    }

    function now() {
        if (!room()) document.body.classList.remove('has-picture');
        check();
    }

    setInterval(check, CHECK_MS);
    for (const event of ['bs5c:menu-visibility', 'bs5c:view-change', 'bs5c:media-update', 'bs5c:display-settings']) {
        document.addEventListener(event, now);
    }
})();
