/**
 * Music video on full-screen PLAYING (YouTube, found by the router).
 *
 * It comes in once, when it is ready, and stays until the song or the video
 * ends. It is in step with the music where the recording is the same
 * (video-sync.js). Pausing holds the picture. It fills the frame the cover has
 * in the "cinema" layout, with the same words in the same place (styles.css).
 *
 * SYSTEM > Display turns it on and off; until then music_video.show in
 * config.json does. Spotify's short looping
 * canvas clips are not shown.
 */
(function() {
    'use strict';

    const SYNC_CHECK_MS = 1000;      // how often a visible video is corrected
    const LEAD_S = 0.6, MAX_LEAD_S = 4;  // cue this far ahead, then wait for the music
    const LATE_S = 0.25;             // later than this after all: again, further ahead
    const MAX_CUES = 3;
    const SEEK_TIMEOUT_MS = 5000;    // show anyway if a seek takes this long
    const SEEK_COOLDOWN_MS = 5000;   // a slow stream must not be seeked repeatedly
    const POSITION_MS = 6000;        // a player that has no position by then has none
    const MIN_LEFT_MS = 20000;       // too little of the song left to bother
    const MENU_GONE_MS = 800, SKIP_MS = 3000;
    const MAX_SEEKS = 8;             // without the user: then something is wrong, and it plays freely
    const FADE_MS = 800;             // as in styles.css
    const MAX_ERRORS = 2;            // stream errors per song

    let container = null, video = null;
    let url = '';            // this song's video
    let loadedFor = null;    // the song it was loaded for: { id, name }
    let said = null;         // exact or not, as told to the router for this song
    let ready = false, shown = false, done = false;
    let errors = 0;
    let cueCleanup = null, cueing = false;
    let pauseTimer = null, loadTimer = null;
    let lastSeek = 0, seeks = 0, loadedAt = 0;
    let notBefore = 0;
    let externalTrack = null;   // Spotify shows its own video for this one

    const mediaInfo = () => window.uiStore?.mediaInfo || {};
    // Both the last broadcast and the player's clock: a source may pause
    // without a broadcast, and the music's clock then stands still.
    const isPlaying = () => (mediaInfo().state === 'playing' || mediaInfo().state === 'TRANSITIONING')
        && window.ElapsedTime?.position?.()?.playing !== false;
    // Only the "cinema" layout has a frame for it: the others never change.
    const framed = () => !window.DisplaySettings || window.DisplaySettings.get('playing_view') === 'cinema';
    const wanted = () => framed() && (window.DisplaySettings?.get('show_video') ?? window.AppConfig?.showVideo !== false);
    // Not every update has an id, and a pause must not look like another song.
    const trackName = () => `${mediaInfo().title}|${mediaInfo().artist}`;
    const sameTrack = () => !loadedFor || (loadedFor.id && mediaInfo().track_id
        ? loadedFor.id === mediaInfo().track_id : loadedFor.name === trackName());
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

    // For the web server's log: an unknown address is written down there.
    function note(what, more) {
        const at = window.ElapsedTime?.position?.();
        const told = new URLSearchParams({ what, ...more, music: at ? (at.positionMs / 1000).toFixed(1) : '',
            video: video.currentTime.toFixed(1), playing: at ? at.playing : '', state: mediaInfo().state });
        fetch(`/video-note?${told}`).catch(() => {});
    }

    function failed() {
        if (!url) return;
        note('error', { code: video.error?.code });
        ready = false;
        hide();
        if (++errors > MAX_ERRORS) done = true;
        say(false);
    }

    // A video as long as the track is surely the same cut, and goes before
    // Spotify's own, which has the whole screen (tools/pc/spotify-overlay.py).
    function say(exact) {
        const track = mediaInfo().track_id;
        if (!track || said === exact || !sameTrack()) return;
        said = exact;
        fetch(`${window.AppConfig?.routerUrl}/router/video`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ track, exact }),
        }).catch(() => { said = null; });
    }

    function judge() {
        if (said !== null || !url || !wanted() || !(video.readyState >= 1)) return;
        const exact = window.VideoSync?.exact?.(window.ElapsedTime?.position?.(), video.duration);
        if (exact === true || exact === false) say(exact);
    }

    // Wide pictures fill the width; narrow ones stand where an artwork would.
    function fit() {
        const ar = video.videoWidth / video.videoHeight;
        container.classList.toggle('is-portrait', ar < 1);
        judge();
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
    function cueThen(target, go, lead = LEAD_S, tries = 1) {
        cancelCue();
        cueing = true;
        let timer = null;
        const began = performance.now();
        const cleanup = () => {
            clearTimeout(timer);
            video.removeEventListener('seeked', onSeeked);
            cueCleanup = null;
            cueing = false;
        };
        const finish = () => { cleanup(); go(); };
        const onSeeked = () => {
            const now = syncTarget();
            const ahead = now === null ? 0 : video.currentTime - now;
            if (ahead < -LATE_S && tries < MAX_CUES) {
                const took = (performance.now() - began) / 1000;
                note('late', { took: +took.toFixed(1) });
                cueThen(now, go, Math.min(MAX_LEAD_S, took + 0.5), tries + 1);
                return;
            }
            clearTimeout(timer);
            timer = setTimeout(finish, Math.max(0, Math.min(ahead, lead) * 1000));
        };
        cueCleanup = cleanup;
        timer = setTimeout(finish, SEEK_TIMEOUT_MS);
        video.addEventListener('seeked', onSeeked);
        video.pause();
        video.playbackRate = 1;
        lastSeek = performance.now();
        video.currentTime = Math.min(target + lead, video.duration - 0.1);
    }

    const resume = () => { if (shown && isPlaying()) video.play()?.catch?.(() => {}); };

    function correctSync() {
        if (video.seeking) return;
        const target = syncTarget();
        if (target === null) { video.playbackRate = 1; return; }
        const fix = window.VideoSync.correction(video.currentTime, target);
        video.playbackRate = fix.rate;
        if (fix.seek && seeks < MAX_SEEKS && performance.now() - lastSeek > SEEK_COOLDOWN_MS) {
            seeks++;
            note('drift', { by: +(video.currentTime - target).toFixed(1) });
            cueThen(target, resume);
        }
    }

    // ── Coming and going ──

    function canShow() {
        return wanted() && url && ready && !done && performance.now() >= notBefore
            && externalTrack !== mediaInfo().track_id && sameTrack() && isPlaying() && inPlace();
    }

    function start() {
        if (shown || cueing || !canShow()) return;
        const at = window.ElapsedTime?.position?.();
        if (!at && performance.now() - loadedAt < POSITION_MS) return;   // about to be known
        if (at && at.durationMs - at.positionMs < MIN_LEFT_MS) return;
        if (window.VideoSync?.fits?.(at, video.duration) === false) return;
        const target = syncTarget();
        // Known lengths but no target: the music is past the video's end.
        if (target === null && at?.durationMs && Number.isFinite(video.duration)) return;
        if (target === null) { show(); return; }
        // The view or the song may have changed during the seek.
        cueThen(target, () => { if (canShow()) show(); });
    }

    function show() {
        shown = true;
        note('show', {});
        clearTimeout(pauseTimer);
        fillText();
        container.classList.add('visible');
        video.play()?.catch?.(() => {});
    }

    function hide() {
        cancelCue();
        if (!video) return;
        video.playbackRate = 1;
        if (!shown) { video.pause(); return; }
        shown = false;
        note('hide', { done, ended: video.ended });
        container.classList.remove('visible');
        clearTimeout(pauseTimer);
        pauseTimer = setTimeout(() => { if (!shown) video.pause(); }, FADE_MS);
    }

    // Paused: hold the picture. Resumed: from where the music is.
    function followState() {
        if (!video) return;
        judge();
        // Shown before the position was known, and then not a video of this song
        if (shown && window.VideoSync?.fits?.(window.ElapsedTime?.position?.(), video.duration) === false) {
            done = true;
            hide();
            return;
        }
        const state = mediaInfo().state;
        if (isPlaying()) {
            if (!shown) start();
            else if (cueing) return;
            else if (!video.paused) correctSync();
            else if (!video.ended) {
                const target = syncTarget();
                if (target === null || Math.abs(target - video.currentTime) < LATE_S) resume();
                else cueThen(target, resume);
            }
        } else if (shown && (state === 'paused' || state === 'playing')) {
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
        said = null;
        loadedAt = performance.now();
        errors = seeks = 0;
        url = next;
        loadedFor = { id: mediaInfo().track_id, name: trackName() };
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
        const next = wanted() && externalTrack !== mediaInfo().track_id ? mediaInfo().music_video_url || '' : '';
        const newTrack = reason === 'track_change' || !sameTrack();
        // A song keeps its video while it lasts: an update without one (paused)
        // takes nothing away. Only the user, or Spotify's own video, does.
        const taken = !wanted() || externalTrack === mediaInfo().track_id;
        if (!newTrack && !next && url && !taken) { followState(); return; }
        // The same video again (its address is signed anew now and then) must
        // not interrupt the one that is playing.
        if (newTrack ? next || url : next !== url && !(url && next && !done)) {
            if (newTrack) notBefore = 0;
            load(next);
        }
        if (shown) fillText();
        followState();
    }

    /** Spotify shows its own video for this track: none of ours. */
    function external(track) {
        externalTrack = track || null;
        onMedia('external');
    }

    function init() {
        if (!window.uiStore) { setTimeout(init, 200); return; }
        const wait = (ms) => { notBefore = performance.now() + ms; };
        setInterval(followState, SYNC_CHECK_MS);
        document.addEventListener('bs5c:skip', () => { wait(SKIP_MS); hide(); });
        document.addEventListener('bs5c:seeked', () => {
            seeks = 0;
            lastSeek = -Infinity;
            done = errors > MAX_ERRORS;   // it may have ended before
            const target = syncTarget();
            note('seek', { to: target });
            if (shown && isPlaying() && target !== null) cueThen(target, resume);
            else followState();
        });
        document.addEventListener('bs5c:display-settings', () => onMedia('setting'));
        document.addEventListener('bs5c:media-update', (e) => onMedia(e.detail.reason));
        document.addEventListener('bs5c:menu-visibility', (e) => {
            if (e.detail.visible) hide();
            else wait(MENU_GONE_MS);
        });
        document.addEventListener('bs5c:view-change', (e) => {
            if (e.detail.to !== 'menu/playing') hide();
            else wait(2 * MENU_GONE_MS);
        });
        if (mediaInfo().music_video_url) onMedia('init');
    }

    window.CanvasPanel = {
        start, hide, external,
        get active() { return shown; },
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => setTimeout(init, 300));
    } else {
        setTimeout(init, 300);
    }
})();
