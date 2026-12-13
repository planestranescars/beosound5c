/**
 * Artwork that fails to load is tried again (the network comes back a few
 * seconds after the computer wakes).
 *
 * Run with: node --test tests/unit/js/test_image_retry.js
 */
const { describe, it, beforeEach, afterEach, mock } = require('node:test');
const assert = require('node:assert/strict');

let online = false, requests = 0;
class FakeImage {
    set src(url) {
        this._src = url;
        requests++;
        queueMicrotask(() => (online ? this.onload : this.onerror)?.());
    }
    get src() { return this._src; }
    get complete() { return online; }
}
global.window = { Image: FakeImage };
const { retryImage, IMAGE_RETRY_AFTER } = require('../../../web/js/arc-utils.js');
require('../../../web/js/artwork-manager.js');

const settle = async () => { for (let i = 0; i < 8; i++) await Promise.resolve(); };
async function pass(seconds) {
    for (let i = 0; i < seconds; i++) { mock.timers.tick(1000); await settle(); }
}
const URL = 'https://example.com/cover.jpg';

beforeEach(() => { online = false; requests = 0; mock.timers.enable({ apis: ['setTimeout'] }); });
afterEach(() => mock.timers.reset());

describe('list covers', () => {
    const el = () => ({ isConnected: true, src: URL });

    it('shows the placeholder, then the cover once the network is back', async () => {
        const img = el();
        retryImage(img, URL, 'data:blue');
        assert.equal(img.src, 'data:blue');
        await pass(6);
        assert.equal(img.src, 'data:blue');
        online = true;
        await pass(10);
        assert.equal(img.src, URL);
    });
    it('gives up in the end', async () => {
        retryImage(el(), URL, 'data:blue');
        await pass(300);
        assert.equal(requests, IMAGE_RETRY_AFTER.length);
    });
    it('leaves an element alone that is gone or shows something else', async () => {
        const gone = el(), other = el();
        retryImage(gone, URL, 'data:blue');
        retryImage(other, URL, 'data:blue');
        gone.isConnected = false;
        other.src = 'https://example.com/photo.jpg';
        online = true;
        await pass(10);
        assert.equal(gone.src, 'data:blue');
        assert.equal(other.src, 'https://example.com/photo.jpg');
    });
});

describe('PLAYING artwork', () => {
    const el = () => ({ style: {}, src: '', getAttribute: () => '' });
    let error;
    beforeEach(() => { error = console.error; console.error = () => {}; });
    afterEach(() => { console.error = error; });

    it('comes back with the network', async () => {
        const img = el();
        window.ArtworkManager.displayArtwork(img, URL);
        await settle();
        assert.match(img.src, /^data:/);
        online = true;
        await pass(4);
        assert.equal(img.src, URL);
    });
    it('does not return after the track has changed', async () => {
        const img = el();
        window.ArtworkManager.displayArtwork(img, 'https://example.com/old.jpg');
        await settle();
        window.ArtworkManager.displayArtwork(img, null);
        online = true;
        await pass(10);
        assert.match(img.src, /^data:/);
    });
});
