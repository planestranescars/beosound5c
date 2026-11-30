/**
 * The colours the glow behind PLAYING takes from a cover.
 *
 * Run with: node --test tests/unit/js/test_cover_glow.js
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { pick } = require(path.join(__dirname, '../../../web/js/cover-glow.js'));

const px = (...parts) => parts.flatMap(([n, c]) => Array(n).fill([...c, 255]).flat());
const brightest = (c) => Math.max(...c);

describe('pick', () => {
    it('prefers the vivid colour to a larger black area', () => {
        const [a] = pick(px([120, [4, 4, 5]], [24, [200, 40, 30]]));
        assert.ok(a[0] > a[1] * 2 && a[0] > a[2] * 2, a.join());
    });
    it('finds a second colour', () => {
        const [a, b] = pick(px([80, [200, 60, 30]], [60, [30, 70, 190]]));
        assert.ok(a[0] > a[2]);
        assert.ok(b[2] > b[0]);
    });
    it('glows equally bright for dark and light covers', () => {
        for (const c of [[90, 30, 20], [250, 120, 90]]) {
            assert.equal(brightest(pick(px([144, c]))[0]), 120);
        }
    });
    it('keeps a grey cover grey, and a black one dark', () => {
        const [g] = pick(px([144, [128, 128, 128]]));
        assert.ok(Math.max(...g) - Math.min(...g) < 3);
        assert.ok(brightest(pick(px([144, [2, 2, 2]]))[0]) < 10);
    });
    it('copes with nothing', () => assert.equal(pick([]), null));
});
