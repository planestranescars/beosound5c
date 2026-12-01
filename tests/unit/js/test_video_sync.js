/**
 * Tests for music video sync arithmetic (web/js/video-sync.js).
 *
 * Run with: node --test tests/unit/js/test_video_sync.js
 */

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const sync = require('../../../web/js/video-sync.js');

const at = (positionMs, durationMs = 200_000) => ({ positionMs, durationMs, playing: true });

describe('target', () => {
    it('follows the track', () => assert.equal(sync.target(at(60_000), 201, 0), 60));
    it('applies the offset either way, never below zero', () => {
        assert.equal(sync.target(at(60_000), 201, 500), 60.5);
        assert.equal(sync.target(at(100), 201, -500), 0);
    });
    it('follows a different edit from the same start', () => {
        assert.equal(sync.target(at(60_000), 225, 0), 60);
        assert.equal(sync.target(at(60_000), 180, 0), 60);
    });
    it('refuses something else: a whole work, a concert', () => {
        assert.equal(sync.target(at(60_000), 913, 0), null);
        assert.equal(sync.fits(at(60_000), 913), false);
        assert.equal(sync.fits(at(60_000), 225), true);
        assert.equal(sync.fits(null, 913), true);
    });
    it('refuses when a position or duration is unknown', () => {
        assert.equal(sync.target(null, 200, 0), null);
        assert.equal(sync.target(at(1_000, 0), 200, 0), null);
        assert.equal(sync.target(at(1_000), NaN, 0), null);
        assert.equal(sync.target(at(1_000), Infinity, 0), null);
    });
    it('stops at the end of the video', () => assert.equal(sync.target(at(199_000), 198, 0), null));
});

describe('correction', () => {
    it('leaves a close match alone', () =>
        assert.deepEqual(sync.correction(10, 10.1), { seek: false, rate: 1 }));
    it('speeds up when behind and slows down when ahead, within limits', () => {
        assert.equal(sync.correction(10, 10.55).rate, 1.08);
        assert.equal(sync.correction(10.55, 10).rate, 0.92);
        assert.ok(Math.abs(sync.correction(10, 10.2).rate - 1.05) < 1e-9);
    });
    it('seeks when far off', () => assert.equal(sync.correction(10, 10.8).seek, true));
});
