/**
 * YouTube Source Preset
 *
 * The phone chooses (cast), so there is nothing to browse: the view says whether
 * the BeoSound waits for a phone or plays, and what. The router forwards the
 * buttons to beo-source-youtube; PLAYING is the default one.
 */
(() => {
    const url = () => `${window.AppConfig?.youtubeServiceUrl || 'http://localhost:8784'}`;
    let timer = null, lastRender = null;

    const esc = s => String(s ?? '').replace(/[&<>"]/g, c => (
        { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

    function html(status) {
        if (!status || status.play_state === 'gone') {
            return `<div class="airplay-headline">YouTube is not running</div>
                    <div class="airplay-sub">Start VacuumTube on this computer</div>`;
        }
        if (status.play_state === 'available') {
            return `<div class="airplay-headline">Waiting for a phone</div>
                    <div class="airplay-sub">Tap Cast in the YouTube app<br>and choose this BeoSound</div>`;
        }
        return `<div class="airplay-headline">${esc(status.title) || 'YouTube'}</div>
                <div class="airplay-sub">${esc(status.channel)}</div>
                <div class="airplay-from">${status.play_state === 'playing' ? 'Playing' : 'Paused'}</div>`;
    }

    async function refresh() {
        let status = null;
        try {
            const resp = await fetch(url() + '/status');
            if (resp.ok) status = await resp.json();
        } catch { /* the service is gone */ }
        const el = document.getElementById('youtube-status');
        const next = html(status);
        if (!el || next === lastRender) return;
        lastRender = next;
        el.innerHTML = next;
    }

    async function toggle() {
        try {
            await fetch(url() + '/command', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ command: 'toggle' }) });
        } catch { /* refresh() shows it */ }
        setTimeout(refresh, 600);
    }

    window.SourcePresets = window.SourcePresets || {};
    window.SourcePresets.youtube = {
        controller: {
            get isActive() { return true; },
            updateMetadata() {},
            handleButton(button) {
                // On PLAYING the router has GO.
                if (button !== 'go' || !document.getElementById('youtube-status')) return false;
                toggle();
                return true;
            },
        },
        item: { title: 'YOUTUBE', path: 'menu/youtube' },
        after: 'menu/playing',
        view: { title: 'YOUTUBE', content: '<div id="youtube-status" class="airplay-status"></div>' },
        onAdd() {},
        onMount() {
            lastRender = null;
            refresh();
            clearInterval(timer);
            timer = setInterval(refresh, 3000);
        },
        onRemove() {
            clearInterval(timer);
            timer = null;
        },
    };
})();
