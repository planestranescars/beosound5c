/**
 * Light from the cover: a faint glow in the artwork's own colours behind
 * PLAYING. Computed once per track from a tiny copy of the artwork; two plain
 * gradients do the rest, so it costs nothing while it stands still. In the
 * "cinema" layout, light from the cover's right edge instead.
 */
(function () {
    'use strict';

    const SIZE = 12;            // the artwork is looked at this small
    const LIGHT = 120;          // how bright the glow's colours are made
    // The cover's right edge: the last 2 columns of 48 light the dark beside it
    const STRIP_W = 2, STRIP_H = 48, ROWS = 12;
    // ("cinema"): dim at the edge, gone well before the wheel
    const SPILL = 'linear-gradient(to right, rgba(0,0,0,.62), rgba(0,0,0,.71) 34px, ' +
        'rgba(0,0,0,.8) 72px, rgba(0,0,0,.88) 112px, rgba(0,0,0,.945) 152px, rgba(0,0,0,.98) 192px, #000 240px), linear-gradient(to top, #000, transparent 150px), ';
    const BRIGHT = 120;         // brighter edges are dimmed to this: white is fog
    let layers = null, washes = null, front = 0, shownUrl = null, wantedUrl = null;

    /** The two colours to glow in: [r, g, b] each, from RGBA pixels. */
    function pick(pixels) {
        const buckets = new Map();
        for (let i = 0; i + 3 < pixels.length; i += 4) {
            const r = pixels[i], g = pixels[i + 1], b = pixels[i + 2];
            const max = Math.max(r, g, b), min = Math.min(r, g, b);
            // Vivid counts for more; near black and white for almost nothing
            const weight = 0.04 + (max - min) / 255 * Math.min(1, max / 90);
            let hue = 12;       // greys
            if (max - min > 18) {
                const d = max - min;
                const h = max === r ? ((g - b) / d + 6) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
                hue = Math.floor(h * 2);
            }
            const at = buckets.get(hue) || { w: 0, r: 0, g: 0, b: 0, hue };
            at.w += weight; at.r += r * weight; at.g += g * weight; at.b += b * weight;
            buckets.set(hue, at);
        }
        const sorted = [...buckets.values()].sort((a, b) => b.w - a.w);
        if (!sorted.length) return null;
        const first = sorted[0];
        const second = sorted.find(b => b !== first && b.w > first.w * 0.15) || first;
        return [first, second].map(at => {
            const c = [at.r / at.w, at.g / at.w, at.b / at.w];
            const k = LIGHT / Math.max(40, ...c);
            return c.map(v => Math.round(Math.min(255, v * k)));
        });
    }

    /** The colours down the cover's right edge, from a strip's RGBA pixels. */
    function edge(pixels, width = STRIP_W, height = STRIP_H, rows = ROWS) {
        const raw = Array.from({ length: rows }, () => [0, 0, 0]);
        const each = height / rows;
        for (let y = 0; y < height; y++) {
            const row = raw[Math.floor(y / each)];
            for (let x = 0; x < width; x++) {
                for (let c = 0; c < 3; c++) row[c] += pixels[(y * width + x) * 4 + c] / (width * each);
            }
        }
        // Light mixes: each with its neighbours
        return raw.map((row, i) => row.map((v, c) => Math.round(
            ((raw[i - 1] || row)[c] + 2 * v + (raw[i + 1] || row)[c]) / 4)))
            .map(row => row.map(v => Math.round(v * Math.min(1, BRIGHT / Math.max(1, ...row)))));
    }

    function ensure() {
        if (layers) return true;
        const menu = document.getElementById('mainMenu');
        if (!menu) return false;
        const glow = document.createElement('div');
        glow.id = 'cover-glow';
        glow.innerHTML = '<div></div><div></div>';
        menu.prepend(glow);
        layers = [...glow.children];
        const wash = document.createElement('div');
        wash.id = 'cover-wash';
        wash.innerHTML = '<div></div><div></div>';
        menu.prepend(wash);
        washes = [...wash.children];
        return true;
    }

    function show(colours, edges) {
        if (!ensure()) return;
        layers[front].classList.remove('lit');
        washes[front].classList.remove('lit');
        if (!colours) return;
        front = 1 - front;
        const [a, b] = colours.map(c => c.join(', '));
        layers[front].style.background =
            `radial-gradient(46% 52% at 45% 46%, rgba(${a}, 0.42), transparent 100%), ` +
            `radial-gradient(40% 44% at 68% 70%, rgba(${b}, 0.34), transparent 100%)`;
        layers[front].classList.add('lit');
        washes[front].style.background = SPILL + `linear-gradient(${edges.map(c => `rgb(${c.join(', ')})`).join(', ')})`;
        washes[front].classList.add('lit');
    }

    function update(url) {
        wantedUrl = url || null;
        if (wantedUrl === shownUrl) return;
        if (!wantedUrl) { shownUrl = null; show(null); return; }
        const img = new window.Image();
        // Readable pixels need this; a server that refuses just means no glow.
        img.crossOrigin = 'anonymous';
        img.onload = () => {
            if (wantedUrl !== url) return;
            let colours = null, edges = null;
            try {
                const canvas = document.createElement('canvas');
                canvas.width = canvas.height = SIZE;
                const ctx = canvas.getContext('2d');
                ctx.drawImage(img, 0, 0, SIZE, SIZE);
                colours = pick(ctx.getImageData(0, 0, SIZE, SIZE).data);
                canvas.width = canvas.height = STRIP_H;   // whole: not every image can be cropped
                ctx.drawImage(img, 0, 0, STRIP_H, STRIP_H);
                edges = edge(ctx.getImageData(STRIP_H - STRIP_W, 0, STRIP_W, STRIP_H).data);
            } catch (e) { colours = null; /* not readable */ }
            shownUrl = url;
            show(colours, edges);
        };
        img.onerror = () => { if (wantedUrl === url) { shownUrl = url; show(null); } };
        img.src = url;
    }

    if (typeof module !== 'undefined' && module.exports) {
        module.exports = { pick, edge };
        return;
    }
    window.CoverGlow = { pick, update };
    document.addEventListener('bs5c:media-update', (e) => update(e.detail?.data?.artwork));
})();
