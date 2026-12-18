"""Fetch only Spotify thumbnail URLs for visible tracks. No artwork files are stored."""
from concurrent.futures import ThreadPoolExecutor, wait
from collections import OrderedDict
from threading import Lock
from time import monotonic
from html import escape
import json
import os
import re
from urllib.request import urlopen
from urllib.parse import urlencode
from zlib import crc32

import streamlit as st


@st.cache_resource
def resources():
    # おすすめ20曲のジャケットを一度に取りに行く（5だと4回に分かれて待ち時間が長くなる）
    return ThreadPoolExecutor(max_workers=20), OrderedDict(), Lock()


def lookup(tid):
    query = urlencode({"url": f"https://open.spotify.com/track/{tid}"})
    try:
        with urlopen("https://open.spotify.com/oembed?" + query, timeout=3) as response:
            image = json.loads(response.read(32768)).get("thumbnail_url", "")
        if re.fullmatch(r"https://(?:i\.scdn\.co|image-cdn-[a-z0-9-]+\.spotifycdn\.com)/image/[a-zA-Z0-9]+", image):
            return image
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return ""


def batch(ids):
    if not ids:
        return {}
    pool, cache, lock = resources()
    # Share in-flight requests between the page and sidebar. Retry failures quickly.
    with lock:
        jobs = {}
        for tid in ids:
            started, job = cache.get(tid, (0, None))
            success = job and job.done() and not job.exception() and job.result()
            if job is None or monotonic() - started > (1800 if success else 12):
                job = pool.submit(lookup, tid)
                cache[tid] = (monotonic(), job)
            cache.move_to_end(tid)
            jobs[job] = tid
        while len(cache) > 512:
            cache.popitem(last=False)
    done, _ = wait(jobs, timeout=4)
    return {jobs[j]: j.result() for j in done if not j.exception() and j.result()}


def artwork(ids):
    if st.session_state.get("catalog_upload_bytes") is not None or os.getenv("SPOTIFY_DATASET_PATH"):
        return {}
    ids = tuple(dict.fromkeys(str(x) for x in ids if re.fullmatch("[A-Za-z0-9]{22}", str(x))))[:20]
    return batch(ids) if ids else {}


def byline():
    return ('<a class="credit" href="https://open.spotify.com/" target="_blank" rel="noopener">'
            '<img alt="Spotify" width="78" src="https://storage.googleapis.com/pr-newsroom-wp/1/2018/11/Spotify_Logo_RGB_White.png"></a>')


def tile(song, covers, big=False):
    tid = str(song["track_id"])
    title = escape(str(song["track_name"]))
    artist = escape(str(song["artists"]).replace(";", " · "))
    image = covers.get(tid)
    hue = crc32(tid.encode()) % 360
    cover = f'<i class="jacket" style="--h:{hue}"></i>'
    if image:
        cover = (f'<a class="jacket" href="https://open.spotify.com/track/{tid}" target="_blank" '
                 f'rel="noopener" aria-label="{title} をSpotifyで開く" style="--h:{hue}">'
                 f'<img src="{image}" alt="" loading="lazy" referrerpolicy="no-referrer"></a>')
    kind = "album" if big else "single"
    return (f'<div class="{kind}">{cover}<div class="meta" title="{title} / {artist}">'
            f'<b>{title}</b><small>{artist}</small></div></div>')
