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

describe('edge', () => {
    const { edge } = require(path.join(__dirname, '../../../web/js/cover-glow.js'));
    const strip = (colour) => Array.from({ length: 48 * 2 }, (_, i) => [...colour(Math.floor(i / 2)), 255]).flat();

    it('is black beside a black border', () => {
        for (const c of edge(strip(() => [3, 3, 4]))) assert.ok(brightest(c) < 6);
    });
    it('follows the edge from top to bottom', () => {
        const e = edge(strip(y => y < 24 ? [60, 110, 200] : [60, 140, 40]));
        assert.equal(e.length, 12);
        assert.ok(e[0][2] > e[0][0] * 2 && e[11][1] > e[11][2] * 2);
    });
    it('is dim beside white', () => {
        for (const c of edge(strip(() => [250, 248, 240]))) assert.ok(brightest(c) <= 120);
    });
    it('mixes neighbouring rows', () => {
        const e = edge(strip(y => y < 24 ? [100, 0, 0] : [0, 0, 0]));
        assert.ok(e[5][0] > e[6][0] && e[6][0] > 0 && e[5][0] < 100);
    });
});
