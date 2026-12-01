/**
 * Keeping a music video in step with the track: the arithmetic only.
 * canvas-panel.js owns the <video> element and does what this says.
 *
 * The video comes from YouTube and the audio from elsewhere, so this can
 * only work when both are the same recording. Length is the test for that:
 * a video with an added intro or a different edit runs noticeably longer or
 * shorter. It still follows the music, from the same start, as well as that
 * goes. One that is far longer or shorter is something else (a whole work, a
 * concert) and doesn't fit.
 */
(function () {
    'use strict';

    const MAX_LENGTH_DIFF_S = 30;  // further apart than this: something else
    const EXACT_S = 1;             // closer than this: surely the same cut
    const CLOSE_ENOUGH_S = 0.15;   // position readings are no better than this
    const SEEK_BEYOND_S = 0.6;     // too far to catch up by changing speed
    const MAX_RATE_CHANGE = 0.08;

    /**
     * Where the video should be, in seconds, or null if it can't be synced.
     * pos: ElapsedTime.position(). offsetMs: positive = video further ahead.
     */
    function target(pos, videoDurationS, offsetMs) {
        if (!pos || !pos.durationMs || !Number.isFinite(videoDurationS)) return null;
        if (!fits(pos, videoDurationS)) return null;
        const t = (pos.positionMs + (offsetMs || 0)) / 1000;
        if (t >= videoDurationS) return null;
        return Math.max(0, t);
    }

    /** Can it be a video of this track? Unknown lengths: perhaps. */
    function fits(pos, videoDurationS) {
        if (!pos || !pos.durationMs || !Number.isFinite(videoDurationS)) return true;
        return Math.abs(videoDurationS - pos.durationMs / 1000) <= MAX_LENGTH_DIFF_S;
    }

    /** Is it as long as the track? null: not known yet. */
    function exact(pos, videoDurationS) {
        if (!pos || !pos.durationMs || !Number.isFinite(videoDurationS)) return null;
        return Math.abs(videoDurationS - pos.durationMs / 1000) <= EXACT_S;
    }

    /** How to get from currentS to targetS: { seek } or { rate }. */
    function correction(currentS, targetS) {
        const behind = targetS - currentS;
        if (Math.abs(behind) > SEEK_BEYOND_S) return { seek: true, rate: 1 };
        if (Math.abs(behind) < CLOSE_ENOUGH_S) return { seek: false, rate: 1 };
        const change = Math.max(-MAX_RATE_CHANGE, Math.min(MAX_RATE_CHANGE, behind / 4));
        return { seek: false, rate: 1 + change };
    }

    const api = { target, fits, exact, correction };
    if (typeof module !== 'undefined' && module.exports) {
        module.exports = api;          // Node.js environment (unit tests)
    } else {
        window.VideoSync = api;
    }
})();
