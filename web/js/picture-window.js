/**
 * Another program's picture in the "cinema" layout (Ubuntu PC), placed by the
 * GNOME extension while there is room for it. YouTube's window is asked of the
 * YouTube source; where that isn't possible the cover stays. For Spotify's video
 * the router is told, and tools/pc/spotify-overlay.py shows it.
 */
(function () {
    'use strict';

    const CHECK_MS = 500;
    const ASK_MS = 4000;       // and again, so that it goes if this page does
    const SETTLE_MS = 700;     // after the glide into full screen

    let shown = false, asked = null, askedAt = -Infinity, roomSince = null, asking = false;

    let told = false, toldAt = -Infinity, spotifySince = null;

    function room(source = 'youtube') {
        const ui = window.uiStore;
        return ui?.activeSource === source && ui.currentRoute === 'menu/playing'
            && ui.menuVisible !== true && window.ImmersiveMode?.progress >= 1
            && window.DisplaySettings?.get('playing_view') === 'cinema'
            && ['playing', 'paused'].includes(ui.mediaInfo?.state);
    }

    function tellRouter() {
        const now = performance.now();
        const there = room('spotify');
        spotifySince = there ? spotifySince ?? now : null;
        const enough = there && now - spotifySince >= SETTLE_MS;
        if (enough === told && (!enough || now - toldAt < ASK_MS)) return;
        told = enough;
        toldAt = now;
        fetch(`${window.AppConfig?.routerUrl}/router/picture`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ room: enough }) }).catch(() => {});
    }

    async function check() {
        tellRouter();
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
