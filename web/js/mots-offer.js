/**
 * More of the same: a few seconds' offer to carry on with similar music.
 *
 * It opens when GO pauses Spotify on PLAYING, and when GO plays a song from a
 * Spotify playlist (softarc/browse-list.js). While it shows, GO takes it: the
 * Spotify source plays the same song on from where it is, and Spotify's
 * autoplay follows with music like it (services/sources/spotify/mots.py).
 * Turning the wheel or waiting it out lets it go.
 *
 * While MOTS plays (body.mode-mots, from media-manager.js), the strip stays
 * on PLAYING as it looked when taken (styles.css).
 */
(function () {
    'use strict';

    const OPEN_MS = 5000;

    let timer = null, uri = null, el = null;

    function strip() {
        if (el) return el;
        el = document.createElement('div');
        el.id = 'mots-offer';
        el.innerHTML = '<span class="mots-offer-go">GO</span>'
            + '<span class="mots-offer-text">More of the same</span>'
            + '<span class="mots-offer-time"></span>';
        document.body.appendChild(el);
        return el;
    }

    /** Offer MOTS from ``trackUri`` (or from what plays, if not given). */
    function open(trackUri) {
        uri = trackUri || null;
        const s = strip();
        // Restart the time line's animation
        s.classList.remove('open');
        void s.offsetWidth;
        s.style.setProperty('--mots-offer-ms', `${OPEN_MS}ms`);
        s.classList.add('open');
        clearTimeout(timer);
        timer = setTimeout(close, OPEN_MS);
    }

    function close() {
        clearTimeout(timer);
        timer = null;
        uri = null;
        el?.classList.remove('open');
    }

    function isOpen() {
        return timer !== null;
    }

    /** GO while it shows: start MOTS. */
    async function accept() {
        const body = { command: 'mots' };
        if (uri) body.uri = uri;
        close();
        el?.classList.add('taken');
        setTimeout(() => el?.classList.remove('taken'), 1200);
        try {
            const resp = await fetch(`${AppConfig.spotifyServiceUrl}/command`, {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
            });
            if (!resp.ok) console.warn('[MOTS] Refused:', resp.status);
        } catch (e) {
            console.warn('[MOTS] Spotify unreachable:', e.message);
        }
    }

    // There from the start, so it can show the mode as well as the offer
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', strip);
    } else {
        strip();
    }

    window.MotsOffer = { open, close, isOpen, accept };
})();
