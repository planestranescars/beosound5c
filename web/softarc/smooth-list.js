/**
 * Lists that move like the laser pointer: a spring that flows from one step of
 * the wheel to the next. Cards are made once and only moved.
 *
 * Load after script.js. SmoothArcList is an ArcList with its drawing and its
 * movement replaced; what the wheel and the buttons do is ArcList's.
 */

/** The position that follows the wheel. Times in seconds, distances in cards. */
class ListMotion {
    constructor(at = 0) {
        this.place(at);
    }

    /** Put it somewhere, still. */
    place(at) {
        this.at = at;
        this.speed = 0;
        this.target = at;
        this.sinceStep = 1;  // since the wheel last moved the target
        this.interval = 0.1; // between its steps
    }

    /** One frame on towards the target; returns the new position. */
    step(target, dt) {
        this.sinceStep += dt;
        if (target !== this.target) {
            this.interval = Math.min(0.14, Math.max(0.06, this.sinceStep));
            this.sinceStep = 0;
            this.target = target;
        }
        this._spring(target, 2 / this.interval, dt);
        return this.at;
    }

    // Critically damped, exact for any dt
    _spring(goal, omega, dt) {
        const away = this.at - goal;
        const push = (this.speed + omega * away) * dt, fade = Math.exp(-omega * dt);
        this.at = goal + (away + push) * fade;
        this.speed = (this.speed - omega * push) * fade;
        if (Math.abs(this.at - goal) < 0.0005 && Math.abs(this.speed) < 0.005) {
            this.at = goal;
            this.speed = 0;
        }
    }
}

const SmoothArcBase = typeof ArcList === 'undefined' ? class {} : ArcList;

class SmoothArcList extends SmoothArcBase {
    startAnimation() {
        this.container.classList.add('smooth-list');
        const motion = this._motion || (this._motion = new ListMotion());
        let last = null, drawn = this.currentIndex;

        const animate = (now) => {
            const dt = last === null ? 0 : Math.min(0.05, Math.max(0, (now - last) / 1000));
            last = now;
            // Another list, or put somewhere else
            if (this.currentIndex !== motion.at) motion.place(this.currentIndex);
            this.currentIndex = motion.step(this.targetIndex, dt);

            this.checkForSelectionClick();
            if (this.currentIndex !== drawn && !this.isAnimating
                    && !this.container.classList.contains('transitioning-to-parent')) {
                drawn = this.currentIndex;
                this._draw(false);
            }
            this.animationFrame = requestAnimationFrame(animate);
        };
        this.animationFrame = requestAnimationFrame(animate);
    }

    /** Draw the whole list, whatever state its cards are in. */
    render() {
        if (this.isAnimating) return;
        this._draw(true);
    }

    /** One more each side than can be seen, so pictures are there in time. */
    getVisibleItems() {
        return ArcMath.getVisibleItems(this.currentIndex, this.items, {
            middleIndex: this.MIDDLE_INDEX + 1,
            ...this.config.arc,
        });
    }

    _draw(afresh) {
        const child = this.viewMode === 'child';
        const cards = new Map();
        for (const el of this.container.querySelectorAll('.arc-item:not(.breadcrumb)')) {
            const isChild = el.dataset.childItem === 'true';
            if (isChild === child && el.smoothKey) cards.set(el.smoothKey, el);
            // The playlists stay, hidden, behind an opened one
            else if (isChild || !child) el.remove();
        }

        for (const item of this.getVisibleItems()) {
            // Not the id alone: a playlist can have a song twice
            const key = `${item.index} ${item.id}`;
            let el = cards.get(key);
            if (el) {
                cards.delete(key);
            } else {
                el = this._makeCard(item, child);
                el.smoothKey = key;
                this.container.appendChild(el);
            }
            if (afresh) this._resetCard(el, item, child);
            this._placeCard(el, item);
        }
        for (const el of cards.values()) el.remove();
        this._showCounter();
    }

    _makeCard(item, child) {
        const el = document.createElement('div');
        el.dataset.itemId = item.id;
        if (child) el.dataset.childItem = 'true';
        el.nameEl = document.createElement('div');
        el.nameEl.textContent = item.name;
        const picture = this.createImageElement(item);
        if (picture.loading) picture.loading = 'eager';
        el.append(el.nameEl, picture);
        this._resetCard(el, item, child);
        return el;
    }

    _resetCard(el, item, child) {
        el.className = 'arc-item';
        el.style.cssText = '';
        el.nameEl.className = 'item-name';
        el.nameEl.style.cssText = '';
        el.isCentre = undefined;
        const parts = item[this.config.parentKey];
        if (child || !parts || parts.length === 0) el.classList.add('leaf');
    }

    _placeCard(el, item) {
        el.style.transform = `translate(${item.x.toFixed(2)}px, ${item.y.toFixed(2)}px) scale(${item.scale.toFixed(4)})`;
        // The name grows on its way in: the same lines, larger
        const away = Math.min(1, Math.abs(item.relativePosition));
        el.nameEl.style.transform = `scale(${(1 - away * 0.222).toFixed(4)})`;
        const centre = item.isSelected;
        if (el.isCentre !== centre) {
            el.isCentre = centre;
            el.classList.toggle('selected', centre);
            el.nameEl.classList.toggle('selected', centre);
            el.nameEl.classList.toggle('unselected', !centre);
        }
    }

    _showCounter() {
        const text = `${Math.round(this.currentIndex) + 1} ${this.items.length}`;
        if (text === this._counterText) return;
        this._counterText = text;
        this.updateCounter();
    }

    updateCounter() {
        this.currentItemDisplay.textContent = Math.round(this.currentIndex) + 1;
        this.totalItemsDisplay.textContent = this.items.length;
    }
}

if (typeof module !== 'undefined' && module.exports) module.exports = { ListMotion, SmoothArcList };
