"""A video's proper thumbnail: the app itself only offers a tiny one."""

import asyncio
import logging
import os
import re
import urllib.parse

import aiohttp

log = logging.getLogger('beo-source-youtube')

YTDLP = ("/usr/local/bin/yt-dlp", "/usr/bin/yt-dlp")
SEARCH_TIMEOUT = 12
LENGTH_S = 2            # a video of that length and title is the one
MAX_BYTES = 4_000_000
PICTURES = ("maxresdefault", "hq720", "sddefault", "hqdefault")


def plain(title: str) -> str:
    return re.sub(r"\W+", " ", title).strip().casefold()


def match(lines: str, title: str, duration_s: float) -> str | None:
    """The id of the search result with this title and length."""
    for line in lines.splitlines():
        video, _, rest = line.partition("|")
        length, _, found = rest.partition("|")
        try:
            close = abs(float(length) - duration_s) <= LENGTH_S
        except ValueError:
            continue
        if close and re.fullmatch(r"[\w-]{11}", video) and plain(found) == plain(title):
            return video
    return None


async def video_id(title: str, channel: str, duration_s: float) -> str | None:
    binary = next((b for b in YTDLP if os.path.exists(b)), None)
    if not binary or not title or not duration_s:
        return None
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec(
            binary, "--flat-playlist", "--no-warnings",
            "--print", "%(id)s|%(duration)s|%(title)s",
            f"ytsearch5:{title} {channel}".replace("\n", " "),
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL)
        out, _ = await asyncio.wait_for(proc.communicate(), SEARCH_TIMEOUT)
        return match(out.decode("utf-8", "replace"), title, duration_s)
    except (OSError, asyncio.TimeoutError) as e:
        log.info("No thumbnail search: %s", type(e).__name__)
        return None
    finally:
        if proc and proc.returncode is None:
            proc.kill()
            await proc.wait()


async def picture(session, video: str) -> tuple[bytes, str] | None:
    for name in PICTURES:
        url = f"https://i.ytimg.com/vi/{urllib.parse.quote(video)}/{name}.jpg"
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=6)) as resp:
                kind = resp.headers.get("Content-Type", "")
                if resp.status == 200 and kind.startswith("image/"):
                    data = bytearray()
                    async for piece in resp.content.iter_chunked(65536):
                        data += piece
                        if len(data) > MAX_BYTES:
                            break
                    else:
                        return bytes(data), kind
        except (aiohttp.ClientError, asyncio.TimeoutError):
            continue
    return None


def app_picture(art_file: str) -> tuple[bytes, str] | None:
    """The app's own little picture, if it is a file of its own."""
    path = urllib.parse.unquote(urllib.parse.urlsplit(art_file).path)
    runtime = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/nonexistent"), "app")
    if not art_file.startswith("file://") or not os.path.realpath(path).startswith(runtime + "/"):
        return None
    try:
        with open(path, "rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError:
        return None
    if data.startswith(b"\x89PNG"):
        return data, "image/png"
    return (data, "image/jpeg") if data.startswith(b"\xff\xd8") else None
