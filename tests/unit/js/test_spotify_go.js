/**
 * Tests for GO in the Spotify page's list: it opens a playlist, then plays it.
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const PAGE = fs.readFileSync(path.join(__dirname, '../../../web/softarc/spotify.html'), 'utf8');

describe('GO in the Spotify list', () => {
    const body = PAGE.match(/class SpotifyArcList extends SmoothArcList \{[\s\S]*?\n        \}\n/)[0];

    function make(props) {
        const did = [];
        class SmoothArcList {
            async sendGoWebhook() { did.push('play'); }
            async enterChildView() { did.push('open'); this.viewMode = 'child'; }
            checkForSelectionClick() {}
        }
        const C = vm.runInNewContext(`const SHUFFLE_ITEM_ID = 'shuffle-toggle'; (${body})`, { SmoothArcList, Math, loadSpotifyVideos: async () => {}, BROWSE_SETTINGS: [], browseSetting: () => true, SpotifyBrowse: require('../../../web/softarc/spotify-browse.js').SpotifyBrowse });
        const list = Object.create(C.prototype);
        const parentData = [{ id: 'a', tracks: [{}] }, { id: 'b', tracks: [] }];
        Object.assign(list, { viewMode: 'parent', config: { parentKey: 'tracks' },
            parentData, items: parentData, currentIndex: 0 }, props);
        return { list, did };
    }

    it('opens a playlist, then plays it', async () => {
        const { list, did } = make();
        await list.sendGoWebhook();
        assert.deepEqual(did, ['open']);
        assert.ok(list.playsWholeParent());
        await list.sendGoWebhook();
        assert.deepEqual(did, ['open', 'play']);
    });

    it('plays the chosen track once the wheel has turned', async () => {
        const { list } = make();
        await list.sendGoWebhook();
        list.currentIndex = 1;
        list.checkForSelectionClick();
        list.currentIndex = 0;
        list.checkForSelectionClick();
        assert.ok(!list.playsWholeParent());
    });

    it('does nothing while a playlist is opening', async () => {
        const { list, did } = make({ isAnimating: true });
        await list.sendGoWebhook();
        assert.deepEqual(did, []);
    });

    it('plays a playlist that has no tracks to show', async () => {
        const { list, did } = make({ currentIndex: 1 });
        await list.sendGoWebhook();
        assert.deepEqual(did, ['play']);
    });

    it('opens the selected one, not one left from before', async () => {
        const { list } = make({ selectedParent: { id: 'old' } });
        await list.sendGoWebhook();
        assert.equal(list.selectedParent, null);
    });
});
