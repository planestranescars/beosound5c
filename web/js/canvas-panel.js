/**
 * Music video on full-screen PLAYING (YouTube, found by the router).
 *
 * It comes in once, when it is ready, and stays until the song or the video
 * ends. It is in step with the music where the recording is the same
 * (video-sync.js). Pausing holds the picture. One overlay, whatever view is
 * chosen: that of the "edge" view, see styles.css.
 *
 * music_video.show false in config.json turns it off. Spotify's short looping
 * canvas clips are not shown.
 */
(function() {
    'use strict';

    const SYNC_CHECK_MS = 1000;      // how often a visible video is corrected
    const SEEK_AHEAD_S = 1.5;        // cue this far ahead, then wait for the music
    const SEEK_TIMEOUT_MS = 5000;    // show anyway if a seek takes this long
    const SEEK_COOLDOWN_MS = 8000;   // a slow stream must not be seeked repeatedly
    const MIN_LEFT_MS = 20000;       // too little of the song left to bother
    const MENU_GONE_MS = 800;
    const FADE_MS = 800;             // as in styles.css
    const MAX_ERRORS = 2;            // stream errors per song

    let container = null, video = null;
    let url = '';            // this song's video
    let trackId = '';
    let ready = false, shown = false, done = false;
    let errors = 0;
    let cueCleanup = null, cueing = false;
    let syncTimer = null, startTimer = null, pauseTimer = null, loadTimer = null;
    let lastSeek = 0;

    const mediaInfo = () => window.uiStore?.mediaInfo || {};
    const isPlaying = () => mediaInfo().state === 'playing' || mediaInfo().state === 'TRANSITIONING';
    const wanted = () => window.AppConfig?.showVideo !== false;
    const sameTrack = () => !trackId || mediaInfo().track_id === trackId;
    const inPlace = () => !!window.ImmersiveMode?.active && window.uiStore?.menuVisible !== true;

    // ── Elements ──

    function build() {
        if (container) return;
        container = document.createElement('div');
        container.className = 'canvas-panel';
        container.innerHTML =
            '<video class="canvas-video" muted playsinline preload="auto"></video>' +
            '<div class="canvas-shade"></div>' +
            '<div class="canvas-text">' +
                '<div class="canvas-state media-view-state"></div>' +
                '<div class="canvas-title"></div><div class="canvas-artist"></div>' +
                '<div class="canvas-album"></div><div class="canvas-time"></div>' +
            '</div>' +
            (window.PROGRESS_ORBIT || '');
        video = container.querySelector('.canvas-video');
        video.addEventListener('canplaythrough', () => { ready = true; start(); });
        video.addEventListener('loadedmetadata', fit);
        video.addEventListener('ended', () => { done = true; hide(); });
        video.addEventListener('error', failed);
        document.body.appendChild(container);
    }

    function failed() {
        if (!url) return;
        ready = false;
        hide();
        if (++errors > MAX_ERRORS) done = true;
    }

    // Wide pictures fill the width; narrow ones stand where an artwork would.
    function fit() {
        const ar = video.videoWidth / video.videoHeight;
        container.classList.toggle('is-portrait', ar < 1);
    }

    function fillText() {
        if (!container) return;
        const info = mediaInfo();
        const set = (name, text) => {
            const el = container.querySelector('.canvas-' + name);
            if (el && el.textContent !== text) el.textContent = text;
            return el;
        };
        const title = info.title === '—' ? '' : info.title || '';
        set('title', title)?.classList.toggle('is-long', title.length > 34);
        set('artist', info.artist === '—' ? '' : info.artist || '');
        set('album', info.album === '—' ? '' : info.album || '');
    }

    // ── In step with the music ──

    // Seconds into the video that match the music, or null to play freely.
    function syncTarget() {
        if (!video || !window.VideoSync || !window.ElapsedTime) return null;
        return window.VideoSync.target(window.ElapsedTime.position(), video.duration,
            window.AppConfig?.musicVideoOffsetMs || 0);
    }

    function cancelCue() {
        if (cueCleanup) cueCleanup();
        cueCleanup = null;
        cueing = false;
    }

    // Park the video slightly ahead of the music and go on when the music
    // reaches it, so that buffering doesn't become lag.
    function cueThen(target, go) {
        cancelCue();
        cueing = true;
        let timer = null;
        const cleanup = () => {
            clearTimeout(timer);
            video.removeEventListener('seeked', onSeeked);
            cueCleanup = null;
            cueing = false;
        };
        const finish = () => { cleanup(); go(); };
        const onSeeked = () => {
            const now = syncTarget();
            const wait = now === null ? 0 : (video.currentTime - now) * 1000;
            clearTimeout(timer);
            timer = setTimeout(finish, Math.max(0, Math.min(wait, SEEK_AHEAD_S * 1000)));
        };
        cueCleanup = cleanup;
        timer = setTimeout(finish, SEEK_TIMEOUT_MS);
        video.addEventListener('seeked', onSeeked);
        video.pause();
        video.playbackRate = 1;
        lastSeek = performance.now();
        video.currentTime = Math.min(target + SEEK_AHEAD_S, video.duration - 0.1);
    }

    function correctSync() {
        if (!shown || video.seeking || video.paused) return;
        const target = syncTarget();
        if (target === null) { video.playbackRate = 1; return; }
        const fix = window.VideoSync.correction(video.currentTime, target);
        video.playbackRate = fix.rate;
        if (fix.seek && performance.now() - lastSeek > SEEK_COOLDOWN_MS) {
            lastSeek = performance.now();
            video.currentTime = target;
        }
    }

    // ── Coming and going ──

    function canShow() {
        return wanted() && url && ready && !done && sameTrack() && isPlaying() && inPlace();
    }

    function start() {
        if (shown || cueing || !canShow()) return;
        const at = window.ElapsedTime?.position?.();
        if (at && at.durationMs - at.positionMs < MIN_LEFT_MS) return;
        const target = syncTarget();
        if (target === null) { show(); return; }
        // The view or the song may have changed during the seek.
        cueThen(target, () => { if (canShow()) show(); });
    }

    function show() {
        shown = true;
        clearTimeout(pauseTimer);
        fillText();
        container.classList.add('visible');
        video.play()?.catch?.(() => {});
        clearInterval(syncTimer);
        syncTimer = setInterval(correctSync, SYNC_CHECK_MS);
    }

    function hide() {
        clearTimeout(startTimer);
        cancelCue();
        clearInterval(syncTimer);
        if (!video) return;
        video.playbackRate = 1;
        if (!shown) { video.pause(); return; }
        shown = false;
        container.classList.remove('visible');
        clearTimeout(pauseTimer);
        pauseTimer = setTimeout(() => { if (!shown) video.pause(); }, FADE_MS);
    }

    // Paused: hold the picture. Resumed: from where the music is.
    function followState() {
        const state = mediaInfo().state;
        if (isPlaying()) {
            if (!shown) start();
            else if (video.paused && !cueing) {
                const target = syncTarget(), go = () => { if (shown && isPlaying()) video.play()?.catch?.(() => {}); };
                if (target === null || Math.abs(target - video.currentTime) < 2) go();
                else cueThen(target, go);
            }
        } else if (shown && state === 'paused') {
            cancelCue();
            video.pause();
        } else {
            hide();
        }
    }

    // ── Loading ──

    function load(next) {
        build();
        const wasShown = shown;
        hide();
        ready = done = false;
        errors = 0;
        url = next;
        trackId = mediaInfo().track_id || '';
        clearTimeout(loadTimer);
        // The old one keeps its picture while it fades out.
        if (wasShown) loadTimer = setTimeout(attach, FADE_MS);
        else attach();
    }

    function attach() {
        ready = false;
        if (video._hls) {
            try { video._hls.destroy(); } catch (e) { /* already dead */ }
            video._hls = null;
        }
        if (!url) {
            video.removeAttribute('src');
            video.load();
            return;
        }
        if (url.includes('.m3u8') && typeof Hls !== 'undefined' && Hls.isSupported()) {
            const hls = new Hls({ enableWorker: false });
            video._hls = hls;
            hls.on?.(Hls.Events?.ERROR, (_, data) => { if (data?.fatal) failed(); });
            hls.loadSource(url);
            hls.attachMedia(video);
        } else {
            video.src = url;
            video.load();
        }
    }

    function onMedia(reason) {
        const next = wanted() ? mediaInfo().music_video_url || '' : '';
        const newTrack = reason === 'track_change' || !sameTrack();
        // The same video again (its address is signed anew now and then) must
        // not interrupt the one that is playing.
        if (newTrack ? next || url : next !== url && !(url && next && !done)) load(next);
        if (shown) fillText();
        followState();
    }

    function init() {
        if (!window.uiStore) { setTimeout(init, 200); return; }
        document.addEventListener('bs5c:skip', hide);
        document.addEventListener('bs5c:media-update', (e) => onMedia(e.detail.reason));
        document.addEventListener('bs5c:menu-visibility', (e) => {
            clearTimeout(startTimer);
            if (e.detail.visible) hide();
            else startTimer = setTimeout(start, MENU_GONE_MS);
        });
        document.addEventListener('bs5c:view-change', (e) => {
            if (e.detail.to !== 'menu/playing') { hide(); return; }
            clearTimeout(startTimer);
            startTimer = setTimeout(start, 2 * MENU_GONE_MS);
        });
        if (mediaInfo().music_video_url) onMedia('init');
    }

    window.CanvasPanel = {
        start, hide,
        get active() { return shown; },
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => setTimeout(init, 300));
    } else {
        setTimeout(init, 300);
    }
})();
