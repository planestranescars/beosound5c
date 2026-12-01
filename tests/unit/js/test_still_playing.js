/**
 * PLAYING keeps the artwork: no video is loaded or shown unless
 * music_video.show is true in config.json.
 *
 * Run with: node --test tests/unit/js/test_still_playing.js
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const SRC = fs.readFileSync(path.join(__dirname, '../../../web/js/canvas-panel.js'), 'utf8');

function loaded(AppConfig) {
    const handlers = {}, timers = [];
    const el = () => ({ style: {}, addEventListener() {}, play: async () => {}, pause() {}, load() {},
        removeAttribute() {}, querySelector: el });
    const video = el();
    const container = { ...el(), querySelector: (s) => s === '.canvas-video' ? video : el() };
    const window = { AppConfig, uiStore: { mediaInfo: { track_id: 'a', state: 'playing' } } };
    vm.runInContext(SRC, vm.createContext({
        window, performance, setInterval() {}, clearInterval() {}, clearTimeout() {},
        setTimeout: (fn) => timers.push(fn), requestAnimationFrame() {}, cancelAnimationFrame() {},
        document: { readyState: 'complete', createElement: () => container, dispatchEvent() {},
            body: { appendChild() {} }, addEventListener: (n, f) => { (handlers[n] ||= []).push(f); } },
    }));
    timers.splice(0).forEach(f => f());
    for (const reason of ['track_change', 'music_video_inject']) {
        handlers['bs5c:media-update'].forEach(f => f({ detail: { reason,
            data: { state: 'playing', canvas_url: 'http://x/c.mp4', music_video_url: 'http://x/v.mp4' } } }));
    }
    return video.src;
}

describe('video on PLAYING', () => {
    it('is not even loaded when off', () => {
        assert.equal(loaded({ showVideo: false }), undefined);
    });
    it('loads when on', () => {
        assert.equal(loaded({ showVideo: true }), 'http://x/v.mp4');
    });
});
