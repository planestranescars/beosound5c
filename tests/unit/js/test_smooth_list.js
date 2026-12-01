/**
 * Tests for the lists' movement and drawing (web/softarc/smooth-list.js).
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');

global.window = {};
global.ArcMath = require('../../../web/js/arc-utils.js').ArcMath;
const { ListMotion, SmoothArcList } = require('../../../web/softarc/smooth-list.js');

const FRAME = 1 / 60;

/** Turn the wheel: [[cards, seconds until the next step], ...]; every frame's position. */
function turn(steps, after = 2, start = 3) {
    const motion = new ListMotion(start);
    const seen = [];
    let target = start, carry = 0;
    const run = (seconds) => {
        for (carry += seconds; carry > 0; carry -= FRAME) seen.push(motion.step(target, FRAME));
    };
    for (const [cards, wait] of steps) { target += cards; run(wait); }
    const stopped = seen.length;
    run(after);
    return { seen, stopped, end: seen.at(-1), target };
}

describe('moving with the wheel', () => {
    it('flows between the steps of a steady turn', () => {
        for (const [cards, wait] of [[0.1, 0.09], [0.25, 0.045], [1, 0.025]]) {
            const { seen, stopped } = turn(Array(30).fill([cards, wait]));
            const moves = seen.slice(20, stopped).map((x, i, all) => x - (all[i - 1] ?? x)).slice(1);
            const mean = moves.reduce((a, b) => a + b) / moves.length;
            assert.ok(Math.min(...moves) > mean * 0.4, `stands still at ${cards}`);
            assert.ok(Math.max(...moves) < mean * 1.7, `jumps at ${cards}`);
        }
    });

    it('does not depend on the frame rate', () => {
        const ends = [1 / 30, 1 / 60, 1 / 144].map(dt => {
            const m = new ListMotion(0);
            m.step(4, dt);
            for (let t = dt; t < 0.2 - 1e-9; t += dt) m.step(4, dt);
            return m.at;
        });
        assert.ok(Math.max(...ends) - Math.min(...ends) < 0.1, ends.join());
    });
});

describe('drawing', () => {
    class El {
        constructor() {
            this.dataset = {}; this.style = {}; this.children = []; this._c = new Set();
            this.classList = { add: c => this._c.add(c), contains: c => this._c.has(c),
                toggle: (c, on) => on ? this._c.add(c) : this._c.delete(c) };
        }
        set className(v) { this._c = new Set(v.split(' ')); }
        append(...c) { this.children.push(...c); }
        appendChild(c) { this.children.push(c); c.parent = this; }
        remove() { this.parent.children = this.parent.children.filter(c => c !== this); }
        querySelectorAll() { return this.children.filter(c => !c._c.has('breadcrumb')); }
    }

    function makeList(items) {
        global.document = { createElement: () => new El() };
        const list = Object.create(SmoothArcList.prototype);
        let pictures = 0;
        Object.assign(list, { items, currentIndex: 5, viewMode: 'child', MIDDLE_INDEX: 4,
            container: new El(), config: { parentKey: 'tracks' },
            currentItemDisplay: {}, totalItemsDisplay: {},
            createImageElement: () => { pictures++; return new El(); } });
        return { list, pictures: () => pictures };
    }
    const songs = Array.from({ length: 30 }, (_, i) => ({ id: `t${i}`, name: `${i}` }));

    it('moves the cards it has, and makes one for each that comes', () => {
        const { list, pictures } = makeList(songs);
        list.render();
        const first = pictures(), cards = [...list.container.children];
        for (list.currentIndex = 5; list.currentIndex < 5.45; list.currentIndex += 0.01) list._draw(false);
        assert.deepEqual(list.container.children, cards);
        for (; list.currentIndex < 8.4; list.currentIndex += 0.01) list._draw(false);
        assert.equal(pictures(), first + 3);
        assert.equal(list.container.children.length, 11);
    });

    it('draws both of a song that is there twice', () => {
        const { list } = makeList([...songs.slice(0, 5), ...songs.slice(0, 5)]);
        list.render();
        assert.equal(list.container.children.length, 10);
    });

    it('selects one card, the nearest', () => {
        const { list } = makeList(songs);
        for (list.currentIndex = 5; list.currentIndex < 7; list.currentIndex += 0.07) {
            list._draw(false);
            const on = list.container.children.filter(c => c.classList.contains('selected'));
            assert.equal(on.length, 1);
            assert.equal(on[0].dataset.itemId, `t${Math.round(list.currentIndex)}`);
        }
    });

    it('keeps the playlists behind an opened one, and the one on the left', () => {
        const { list } = makeList(songs);
        list.viewMode = 'parent';
        list.render();
        const before = list.container.children.length;
        list.container.children[0].classList.add('breadcrumb');
        list.viewMode = 'child';
        list.render();
        assert.equal(list.container.children.length, before + 11);
    });
});
