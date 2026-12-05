"""The game's real item graphics: downloaded once from the same CDN poe.ninja / the trade site use,
cached on disk, resized and handed to Tk. Nothing is drawn or invented - if an image is not available
yet the UI shows a neutral placeholder and swaps the real icon in when it arrives."""
from __future__ import annotations

import hashlib
import io
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

from .config import TMP, VERSION, APP_ID, CONTACT, log

CDN = "https://web.poecdn.com"
CACHE_DIR = os.path.join(TMP, "icons")
os.makedirs(CACHE_DIR, exist_ok=True)


def sprite(url, x, y, w, h):
    """An icon inside a sprite sheet: the sheet's url with the box in the fragment (photo() crops it)."""
    return f"{url}#crop={int(x)},{int(y)},{int(w)},{int(h)}"


def sheet_url(url):
    return url.split("#crop=", 1)[0] if url else url


def crop_box(url):
    m = re.search(r"#crop=(\d+),(\d+),(\d+),(\d+)$", url or "")
    return tuple(int(v) for v in m.groups()) if m else None


def normalize(u):
    """Absolute https URL from the many shapes the APIs use ('/gen/image/..', '//host/..', full URL)."""
    if not u or not isinstance(u, str):
        return None
    u = u.strip()
    if u.startswith("//"):
        return "https:" + u
    if u.startswith("/"):
        return CDN + u
    if re.match(r"^https?://", u):
        return u
    return CDN + "/" + u


# The small picture a divination card has in your inventory (the same for every card). The image server keeps it at a
# plain path (checked: 200, 78x78); a "gen/image" address the trade data may carry is accepted too (set_card_icon).
# poe.ninja gives cards no icon of their own, so this is what every card row shows.
CARD_ICON_PATH = "/image/Art/2DItems/Divination/InventoryIcon.png"
DEFAULT_CARD_ICON = CDN + CARD_ICON_PATH
_card_icon = DEFAULT_CARD_ICON


def is_card_icon(url) -> bool:
    """True when `url` is the divination-card inventory icon: the plain image path, or a trade-CDN 'gen/image'
    address whose encoded path is that icon."""
    import base64
    if (url or "").endswith(CARD_ICON_PATH):
        return True
    m = re.search(r"/gen/image/([A-Za-z0-9_\-]+)/", url or "")
    if not m:
        return False
    seg = m.group(1)
    try:
        raw = base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4)).decode("utf-8", "ignore")
    except Exception:
        return False
    return "Divination/InventoryIcon" in raw


def set_card_icon(url):
    """Remember the real card inventory icon (learned from live data)."""
    global _card_icon
    u = normalize(url)
    if u and is_card_icon(u):
        _card_icon = u
    return _card_icon


def card_icon() -> str:
    return _card_icon


def card_art_url(name: str, art: str | None = None):
    """Full divination-card artwork. poe.ninja gives `artFilename`; otherwise it is the card name in
    CamelCase without punctuation (The Doctor -> TheDoctor)."""
    if art:
        a = art if art.lower().endswith(".png") else art + ".png"
        return f"{CDN}/image/divination-card/{a}"
    words = [w for w in re.split(r"[^A-Za-z0-9]+", (name or "").replace("'", "").replace("\u2019", "")) if w]
    if not words:
        return None
    return f"{CDN}/image/divination-card/{''.join(w[:1].upper() + w[1:] for w in words)}.png"


class IconStore:
    """photo() must be called on the Tk thread; downloads run on a small thread pool."""

    def __init__(self, post):
        self.post = post                       # post(fn, *args) -> runs on the Tk thread
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="icons")
        self._mem = {}
        self._waiting = {}                     # url -> [callbacks]
        self._decoding = {}                    # key -> [callbacks] while a cached file is decoded off the Tk thread
        self._inflight = set()
        self._bad = {}                         # url -> time of failure
        self._lock = threading.Lock()
        self._http = requests.Session()
        self._http.headers.update({"User-Agent": f"{APP_ID}/{VERSION} ({CONTACT})"})

    # -- disk cache ----------------------------------------------------------------------------------
    @staticmethod
    def path_for(url: str) -> str:
        return os.path.join(CACHE_DIR, hashlib.sha1(url.encode()).hexdigest()[:20] + ".png")

    def failed(self, url) -> bool:
        """True when downloading this icon failed recently (the UI then shows a fallback instead of a blank)."""
        u = sheet_url(normalize(url))
        return bool(u) and time.time() - self._bad.get(u, 0) < 600

    def has(self, url) -> bool:
        return bool(url) and os.path.exists(self.path_for(sheet_url(normalize(url))))

    # -- public --------------------------------------------------------------------------------------------
    def photo(self, url, size=28, on_ready=None, cover=False, lazy=False):
        """PhotoImage for `url` fitted into size (int = max side, or (w, h)); None until downloaded.
        cover=True fills the whole size and crops the middle (card-art strips).
        lazy=True (lists): a file already on disk is decoded and scaled on a worker thread too (~4 ms each on the
        Tk thread was a visible stutter for a tab of 50 icons); None now, `on_ready` once it is in memory."""
        url = normalize(url)
        if not url:
            return None
        key = (url, size if isinstance(size, tuple) else (size, size)) + (("cover",) if cover else ())
        ph = self._mem.get(key)
        if ph is not None:
            return ph
        url = sheet_url(url)                   # a sprite ("...#crop=x,y,w,h"): the sheet is downloaded once
        path = self.path_for(url)
        if os.path.exists(path):
            if lazy and on_ready:
                self._decode_later(path, key, on_ready)
                return None
            ph = self._load(path, key)
            if ph is not None:
                return ph
        if on_ready:
            with self._lock:
                self._waiting.setdefault(url, []).append(on_ready)
        self._fetch(url)
        return None

    @staticmethod
    def _prepare(path, key):
        """Decode and scale a cached file (plain PIL: safe on any thread)."""
        from PIL import Image
        img = Image.open(path).convert("RGBA")
        box = crop_box(key[0])
        if box:
            x, y, cw, ch = box
            img = img.crop((x, y, x + cw, y + ch))
        w, h = key[1]
        if len(key) > 2 and key[2] == "cover":
            r = max(w / img.width, h / img.height)
            img = img.resize((max(w, int(img.width * r + 0.5)), max(h, int(img.height * r + 0.5))), Image.LANCZOS)
            x0, y0 = (img.width - w) // 2, (img.height - h) // 2
            img = img.crop((x0, y0, x0 + w, y0 + h))
        else:
            r = min(w / img.width, h / img.height)
            if r != 1:
                img = img.resize((max(1, int(img.width * r)), max(1, int(img.height * r))), Image.LANCZOS)
        return img

    def _remember(self, key, img):
        """PIL image -> PhotoImage in the memory cache (Tk thread only)."""
        from .ui import fx
        ph = fx.to_photo(img)
        if ph is not None:
            if len(self._mem) > 600:
                self._mem.clear()
            self._mem[key] = ph
        return ph

    def _load(self, path, key):
        try:
            return self._remember(key, self._prepare(path, key))
        except Exception as exc:
            log.debug("icon load failed %s: %s", path, exc)
            return None

    def _decode_later(self, path, key, on_ready):
        with self._lock:
            waiting = self._decoding.get(key)
            if waiting is not None:
                if on_ready not in waiting:
                    waiting.append(on_ready)
                return
            self._decoding[key] = [on_ready]

        def work():
            try:
                img = self._prepare(path, key)
            except Exception as exc:
                log.debug("icon decode failed %s: %s", path, exc)
                img = None
            self.post(self._decoded, key, img)
        self._pool.submit(work)

    def _decoded(self, key, img):
        if img is not None and key not in self._mem:
            self._remember(key, img)
        with self._lock:
            waiting = self._decoding.pop(key, [])
        for cb in waiting:
            cb()

    def _fetch(self, url):
        with self._lock:
            if url in self._inflight or time.time() - self._bad.get(url, 0) < 300:
                return
            self._inflight.add(url)
        self._pool.submit(self._download, url)

    def _download(self, url):
        ok = False
        try:
            for attempt in range(2):
                r = self._http.get(url, timeout=(6, 15))
                if r.status_code == 200 and r.content[:4] == b"\x89PNG":
                    with open(self.path_for(url), "wb") as f:
                        f.write(r.content)
                    ok = True
                    break
                if r.status_code == 200 and r.content[:4] == b"RIFF" and r.content[8:12] == b"WEBP":
                    from PIL import Image                  # sprite sheets (atlas tree art) come as WebP
                    Image.open(io.BytesIO(r.content)).save(self.path_for(url), "PNG")
                    ok = True
                    break
                if r.status_code in (403, 404):
                    break
                time.sleep(0.4)
        except Exception as exc:
            log.debug("icon download failed %s: %s", url, exc)
        with self._lock:
            self._inflight.discard(url)
            if not ok:
                self._bad[url] = time.time()
            waiting = self._waiting.pop(url, [])
        for cb in waiting:                     # also on failure: the view can switch to a fallback picture
            self.post(cb)
