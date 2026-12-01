/**
 * The music video on PLAYING comes in once and stays.
 *
 * Run with: node --test tests/unit/js/test_music_video.js
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const SRC = fs.readFileSync(path.join(__dirname, '../../../web/js/canvas-panel.js'), 'utf8');

function setup({ showVideo = true, position = { positionMs: 60000, durationMs: 240000, playing: true },
    sync = { target: () => 60, correction: () => ({ seek: false, rate: 1 }) } } = {}) {
    let now = 0, timers = [], id = 0;
    const handlers = {}, shows = [];
    const classes = new Set();
    const el = () => ({ style: {}, textContent: '', classList: { toggle() {} } });
    const listeners = {};
    const video = { ...el(), paused: true, t: 0, duration: 240, srcs: [],
        get currentTime() { return this.t; },
        set currentTime(v) { this.t = v; const f = listeners.seeked; if (f) add(f, 0); },
        set src(v) { this.srcs.push(v); }, load() {}, removeAttribute() { this.srcs.push(''); },
        play() { this.paused = false; return Promise.resolve(); }, pause() { this.paused = true; },
        addEventListener(n, f) { listeners[n] = f; }, removeEventListener(n) { delete listeners[n]; } };
    const container = { ...el(), querySelector: (s) => s === '.canvas-video' ? video : el(),
        classList: { add(c) { classes.add(c); shows.push('in'); }, toggle() {},
            remove(c) { if (classes.delete(c)) shows.push('out'); } } };
    const uiStore = { menuVisible: false, mediaInfo: { track_id: 'a', state: 'playing', title: 'A' } };
    const window = { uiStore, AppConfig: { showVideo }, ImmersiveMode: { active: true },
        ElapsedTime: { position: () => position }, VideoSync: sync };
    const add = (fn, ms = 0) => { timers.push({ id: ++id, at: now + ms, fn }); return id; };
    const run = (ms) => {
        const end = now + ms;
        for (;;) {
            const t = timers.filter(x => x.at <= end).sort((a, b) => a.at - b.at)[0];
            if (!t) break;
            timers = timers.filter(x => x !== t); now = t.at; t.fn();
        }
        now = end;
    };
    const said = [], notes = [];
    vm.runInContext(SRC, vm.createContext({
        URLSearchParams,
        fetch: async (u, o) => { (o ? said : notes).push(o ? JSON.parse(o.body) : u); return { ok: true }; },
        window, performance: { now: () => now }, setTimeout: add, clearInterval() {},
        setInterval: (fn, ms) => { const again = () => { fn(); add(again, ms); }; return add(again, ms); },
        clearTimeout: (t) => { timers = timers.filter(x => x.id !== t); },
        document: { readyState: 'complete', createElement: () => container,
            body: { appendChild() {} }, addEventListener: (n, f) => { (handlers[n] ||= []).push(f); } },
    }));
    run(300);
    const fire = (n, detail) => handlers[n].forEach(f => f({ detail }));
    const media = (changes, reason = 'update') => {
        Object.assign(uiStore.mediaInfo, changes); fire('bs5c:media-update', { reason });
    };
    return { video, shows, window, said, notes, run, media, uiStore, fire,
        shown: () => classes.has('visible'),
        loaded: () => { run(1000); listeners.canplaythrough(); run(3000); },
        video_event: (n) => listeners[n](),
        seeked: () => listeners.seeked?.(),
        later: add,
        begin() { media({ music_video_url: 'v1' }, 'music_video_inject'); this.loaded(); } };
}

const setTimeoutIn = (s, f, ms) => s.later(f, ms);

describe('the music video', () => {
    it('comes in once and stays, whatever else is reported', () => {
        const s = setup();
        s.begin();
        for (let i = 0; i < 30; i++) { s.media({}); s.run(10000); }
        assert.deepEqual(s.shows, ['in']);
    });
    it('is not interrupted when its address changes', () => {
        const s = setup();
        s.begin();
        s.media({ music_video_url: 'v1-signed-again' });
        s.run(5000);
        assert.deepEqual([s.shows, s.video.srcs], [['in'], ['v1']]);
    });
    it('holds its picture when paused and goes on when resumed', () => {
        const s = setup();
        s.begin();
        s.media({ state: 'paused' });
        assert.deepEqual([s.shown(), s.video.paused], [true, true]);
        s.media({ state: 'playing' });
        s.run(3000);
        assert.deepEqual([s.shown(), s.video.paused], [true, false]);
        assert.deepEqual(s.shows, ['in']);
    });
    it('stops when the music stops, even if nobody says so, and does not repeat', () => {
        // Spotify paused, its media state stayed "playing": the video ran on
        // and was pulled back to the paused position again and again.
        const position = { positionMs: 21000, durationMs: 240000, playing: true };
        let seeks = 0;
        const s = setup({ position, sync: { target: () => 21, correction: (is, to) => ({ seek: Math.abs(to - is) > 2, rate: 1 }) } });
        Object.defineProperty(s.video, 'currentTime', { get() { return this.t || 0; }, set(v) { this.t = v; seeks++; } });
        s.begin();
        s.run(10000);
        const before = seeks;
        position.playing = false;
        for (let i = 0; i < 60; i++) { s.run(1000); if (!s.video.paused) s.video.t += 1; }
        assert.deepEqual([s.video.paused, seeks - before], [true, 0]);
        position.playing = true;
        s.run(8000);
        assert.equal(s.video.paused, false);
    });
    it('gives up correcting rather than repeat for ever', () => {
        let seeks = 0;
        const s = setup({ sync: { target: () => 60, correction: () => ({ seek: true, rate: 1 }) } });
        Object.defineProperty(s.video, 'currentTime', { get() { return 80; }, set() { seeks++; } });
        s.begin();
        s.run(300000);
        assert.ok(seeks <= 10, `${seeks} seeks`);
    });
    it("leaves a song to Spotify's own video", () => {
        const s = setup();
        s.begin();
        s.window.CanvasPanel.external('a');
        assert.equal(s.shown(), false);
        s.run(60000);
        assert.deepEqual(s.shows, ['in', 'out']);
        s.media({ track_id: 'b', music_video_url: 'v2' }, 'track_change');
        s.loaded(); s.run(2000);
        assert.equal(s.shown(), true);
    });
    it('does not come back for the old song after a skip', () => {
        const s = setup();
        s.begin();
        s.fire('bs5c:skip');
        s.run(2500);
        assert.equal(s.shown(), false);
    });
    it('keeps its place when an update without a video comes, as on a pause', () => {
        const s = setup();
        s.begin();
        s.run(5000);
        s.media({ state: 'paused', music_video_url: '' });
        s.run(2000);
        s.media({ state: 'playing', music_video_url: 'v1' });
        s.run(3000);
        assert.deepEqual([s.video.srcs, s.shows, s.video.paused], [['v1'], ['in'], false]);
    });
    it('the same for sources without track ids', () => {
        const s = setup();
        s.uiStore.mediaInfo.track_id = '';
        s.begin();
        s.media({ state: 'paused', music_video_url: '' });
        s.media({ state: 'playing', music_video_url: 'v1' });
        assert.deepEqual([s.video.srcs, s.shows], [['v1'], ['in']]);
        s.media({ title: 'B', music_video_url: '' });
        assert.equal(s.shown(), false);
    });
    it('is not started anew when the song only gets its id later', () => {
        const s = setup();
        s.uiStore.mediaInfo.track_id = '';
        s.begin();
        s.media({ state: 'paused', track_id: 'late' });
        s.media({ state: 'playing' });
        assert.deepEqual([s.video.srcs, s.shows], [['v1'], ['in']]);
        s.media({ title: 'B', track_id: 'b', music_video_url: '' });
        assert.equal(s.shown(), false);
    });
    it('follows a seek', () => {
        const at = { positionMs: 60000, durationMs: 240000, playing: true };
        const s = setup({ position: at, sync: { target: (p) => p.positionMs / 1000,
            correction: (is, to) => ({ seek: Math.abs(to - is) > 2, rate: 1 }) } });
        s.begin();
        for (const to of [150, 20, 200, 90, 10]) {
            at.positionMs = to * 1000;
            s.fire('bs5c:seeked');
            assert.ok(Math.abs(s.video.currentTime - to - 0.6) < 0.01);   // waits a little ahead
            s.run(3000);
            assert.equal(s.video.paused, false);
        }
        assert.deepEqual(s.shows, ['in']);
    });
    it('goes further ahead when a seek takes long, instead of lagging', () => {
        const at = { positionMs: 60000, durationMs: 240000, playing: true };
        const s = setup({ position: at, sync: { target: (p) => p.positionMs / 1000,
            correction: () => ({ seek: false, rate: 1 }) } });
        s.begin();
        // each seek takes 1.5 s, in which the music goes on
        const to = [];
        Object.defineProperty(s.video, 'currentTime', { get() { return this.t; },
            set(v) { this.t = v; to.push(v); setTimeoutIn(s, () => { at.positionMs += 1500; s.seeked(); }, 1500); } });
        at.positionMs = 100000;
        s.fire('bs5c:seeked');
        s.run(6000);
        assert.deepEqual(to.map(t => +t.toFixed(1)), [100.6, 103.5]);
        assert.equal(s.video.paused, false);
    });
    it('is not shown when it is something far longer', () => {
        const s = setup({ sync: { target: () => null, fits: () => false } });
        s.begin(); s.run(60000);
        assert.deepEqual(s.shows, []);
    });
    it('waits for the position, and takes its place in the song', () => {
        const s = setup({ position: null });
        s.media({ music_video_url: 'v1' });
        s.video_event('canplaythrough');
        s.run(3000);
        assert.equal(s.shown(), false);
        s.window.ElapsedTime.position = () => ({ positionMs: 60000, durationMs: 240000, playing: true });
        s.run(3000);
        assert.deepEqual([s.shown(), s.video.currentTime], [true, 60.6]);
    });
    it('plays freely for a player that never has a position', () => {
        const s = setup({ position: null, sync: { target: () => null } });
        s.media({ music_video_url: 'v1' });
        s.video_event('canplaythrough');
        s.run(8000);
        assert.deepEqual([s.shown(), s.video.paused], [true, false]);
    });
    it('goes when it turns out not to be of this song', () => {
        let fits = true;
        const s = setup({ position: null, sync: { target: () => null, fits: () => fits } });
        s.media({ music_video_url: 'v1' });
        s.video_event('canplaythrough');
        s.run(8000);
        fits = false;
        s.run(2000);
        assert.equal(s.shown(), false);
        s.run(60000);
        assert.deepEqual(s.shows, ['in', 'out']);
    });
    it('is not shown past its own end', () => {
        const s = setup({ sync: { target: () => null, fits: () => true } });
        s.begin(); s.run(60000);
        assert.deepEqual(s.shows, []);
    });
    it('gives way to the next song, and comes back for its own video', () => {
        const s = setup();
        s.begin();
        s.media({ track_id: 'b', music_video_url: '' }, 'track_change');
        assert.equal(s.shown(), false);
        s.media({ music_video_url: 'v2' });
        s.loaded();
        assert.deepEqual([s.shown(), s.video.srcs.at(-1)], [true, 'v2']);
    });
    it('keeps its last picture while it fades out', () => {
        const s = setup();
        s.begin();
        s.media({ track_id: 'b', music_video_url: '' }, 'track_change');
        assert.equal(s.video.srcs.at(-1), 'v1');
        s.run(900);
        assert.equal(s.video.srcs.at(-1), '');
    });
    it('does not come back after it ended', () => {
        const s = setup();
        s.begin();
        s.video_event('ended');
        s.media({}); s.run(60000);
        assert.deepEqual(s.shows, ['in', 'out']);
    });
    it('makes room for the menu and returns after it', () => {
        const s = setup();
        s.begin();
        s.uiStore.menuVisible = true; s.fire('bs5c:menu-visibility', { visible: true });
        assert.equal(s.shown(), false);
        s.uiStore.menuVisible = false; s.fire('bs5c:menu-visibility', { visible: false });
        s.run(4000);
        assert.equal(s.shown(), true);
    });
    it('is not worth showing for the last seconds of a song', () => {
        const s = setup({ position: { positionMs: 230000, durationMs: 240000 } });
        s.begin();
        assert.deepEqual(s.shows, []);
    });
    it('says once per song whether it is as long as the song', () => {
        const VideoSync = require('../../../web/js/video-sync.js');
        const at = { positionMs: 0, durationMs: 240400, playing: true };
        const s = setup({ position: at, sync: VideoSync });
        s.media({ music_video_url: 'v1' });
        s.run(3000);
        assert.deepEqual(s.said, []);            // not loaded yet
        s.video.readyState = 1;
        s.run(5000);
        assert.deepEqual(s.said, [{ track: 'a', exact: true }]);
        s.video.readyState = 0;
        s.media({ track_id: 'b', music_video_url: 'v2' }, 'track_change');
        at.durationMs = 250000;
        s.video.readyState = 1;
        s.run(5000);
        assert.deepEqual(s.said.slice(1), [{ track: 'b', exact: false }]);
    });
    it('takes it back when it cannot be played', () => {
        const VideoSync = require('../../../web/js/video-sync.js');
        const s = setup({ sync: VideoSync });
        s.media({ music_video_url: 'v1' });
        s.video.readyState = 1;
        s.run(2000);
        s.video_event('error');
        assert.deepEqual(s.said.map(x => x.exact), [true, false]);
    });
    it('is for the layout with a frame for it only', () => {
        const s = setup();
        let view = 'edge';
        s.window.DisplaySettings = { get: (n) => n === 'playing_view' ? view : true };
        s.media({ music_video_url: 'v1' });
        assert.deepEqual(s.video.srcs, []);
        view = 'cinema';
        s.fire('bs5c:display-settings');
        s.loaded();
        assert.equal(s.shown(), true);
        view = 'orbit';
        s.fire('bs5c:display-settings');
        assert.equal(s.shown(), false);
    });
    it('is never loaded for the short canvas clips, or when off', () => {
        const clip = setup();
        clip.media({ canvas_url: 'c' });
        assert.deepEqual(clip.video.srcs, []);
        const off = setup({ showVideo: false });
        off.media({ music_video_url: 'v' });
        assert.deepEqual(off.video.srcs, []);
    });
});
