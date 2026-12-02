/**
 * A playlist seen other ways than in its own order: by artist, and the songs of
 * one artist or one album in it (softarc/spotify.html). Indices are the songs'
 * places in the playlist, which is what playing from one needs.
 */
const SpotifyBrowse = (() => {
    const UNKNOWN = 'Unknown artist';

    /** The first of a song's artists; older lists have only the joined names. */
    function mainArtist(track) {
        const first = track.artists && track.artists[0];
        if (first && first.name) return { id: first.id || null, name: first.name };
        return { id: null, name: track.artist || UNKNOWN };
    }

    const artistKey = (track) => {
        const a = mainArtist(track);
        return a.id || a.name.toLowerCase();
    };
    const albumKey = (track) => track.album_id || `${track.album}\u0000${artistKey(track)}`;

    // "The Beatles" among the Bs
    const sortName = (name) => name.replace(/^the\s+/i, '');
    const byName = (a, b) => sortName(a).localeCompare(sortName(b), undefined, { sensitivity: 'base' });

    /** Cards for the songs at `indices`, named as the list names them. */
    function songItems(tracks, indices, nameOf, videos) {
        const songs = indices.map(i => tracks[i]);
        return indices.map((i, at) => {
            const item = nameOf ? nameOf(tracks[i], at, songs) : { id: tracks[i].id, name: tracks[i].name };
            return {
                ...item,
                id: tracks[i].id,
                image: item.image || tracks[i].image,
                video: !!(videos && videos.has(tracks[i].id)),
                playIndex: i,
            };
        });
    }

    /** One card for each artist, A to Z, with how many of the songs are theirs. */
    function artistItems(tracks) {
        const groups = new Map();
        tracks.forEach((track, i) => {
            const key = artistKey(track);
            if (!groups.has(key)) groups.set(key, { key, artist: mainArtist(track), songs: [] });
            groups.get(key).songs.push(i);
        });
        return [...groups.values()]
            .sort((a, b) => byName(a.artist.name, b.artist.name))
            .map(g => ({
                id: `artist:${g.key}`,
                name: `${g.artist.name}\n${g.songs.length} ${g.songs.length === 1 ? 'song' : 'songs'}`,
                image: tracks[g.songs[0]].image,
                folder: true,
                artistId: g.artist.id,
                artistName: g.artist.name,
                songs: g.songs,
            }));
    }

    const same = (tracks, key, of) => tracks.reduce((all, t, i) => (key(t) === of ? [...all, i] : all), []);

    /** The songs by the same (first) artist as `track`, in the playlist's order. */
    const byArtist = (tracks, track) => same(tracks, artistKey, artistKey(track));

    /** The songs from the same album as `track`. */
    const onAlbum = (tracks, track) => same(tracks, albumKey, albumKey(track));

    /** From Spotify's sizes, the smallest still sharp at 128 px. */
    function photoOf(images) {
        const sharp = (images || []).filter(i => (i.width || 0) >= 160);
        const pick = sharp.length ? sharp[sharp.length - 1] : (images || [])[0];
        return pick ? pick.url : null;
    }

    return { mainArtist, songItems, artistItems, byArtist, onAlbum, photoOf };
})();

if (typeof window !== 'undefined') window.SpotifyBrowse = SpotifyBrowse;
if (typeof module !== 'undefined' && module.exports) module.exports = { SpotifyBrowse };
