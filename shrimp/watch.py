"""poe.watch item prices for the Items tab: uniques (by links), Foulborn variants, vestigial modifiers, bases by
influence + item level - and corrupted-implicit prices read from live trade listings (poe.watch does not track
corrupted items).

Endpoints (the ones poe.watch's own pages call, public JSON):
  /get2?category=<weapon|armour|accessory|jewel|flask>&league=L   uniques with price, 7-day history, live listings
  /get?category=bases&league=L                                   bases by influence and item level (large: ~11 MB)
  /vestigial-mods?league=L                                       each vestigial modifier with the uniques carrying it
Prices are in chaos (mean of recent listings). Responses are cached on disk; one request per category per hour.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time

import requests

from .config import APP_ID, CONTACT, TMP, VERSION, log

API = "https://api.poe.watch"
CACHE_DIR = os.path.join(TMP, "watch")
UNIQUE_CATS = ("weapon", "armour", "accessory", "jewel", "flask")
CAT_LABELS = {"weapon": "Weapons", "armour": "Armour", "accessory": "Accessories", "jewel": "Jewels",
              "flask": "Flasks"}
MAX_AGE = {"bases": 6 * 3600, "vestigial": 3600}
DEFAULT_AGE = 3600
INFLUENCES = ("shaper", "elder", "crusader", "hunter", "redeemer", "warlord")
_HTTP = requests.Session()
_HTTP.headers.update({"User-Agent": f"{APP_ID}/{VERSION} ({CONTACT})", "Accept": "application/json"})
_VARIANT = re.compile(r"^(.*?)\s*\(([^()]+)\)\s*$")


# -- records (pure) -----------------------------------------------------------------------------------------------------
def split_name(name):
    """'Foulborn Xoph's Inception (Fast Ignite)' -> ("Xoph's Inception", "Fast Ignite", True)."""
    name = (name or "").strip()
    variant = ""
    m = _VARIANT.match(name)
    if m:
        name, variant = m.group(1), m.group(2)
    foul = name.startswith("Foulborn ")
    return (name[len("Foulborn "):] if foul else name), variant, foul


# poe.watch "group" -> the game's item Class (what loot filters test). Ambiguous groups (daggers / rune daggers,
# staves / warstaves, "twomelee") are left out on purpose: no class is better than a wrong one.
_CLASS = {"amulet": "Amulets", "amulets": "Amulets", "belt": "Belts", "belts": "Belts", "ring": "Rings", "rings": "Rings",
          "bodyarmours": "Body Armours", "chest": "Body Armours", "boots": "Boots", "gloves": "Gloves",
          "helmet": "Helmets", "helmets": "Helmets", "hats": "Helmets", "quiver": "Quivers", "quivers": "Quivers",
          "shield": "Shields", "shields": "Shields", "flasks": None, "jewels": None,
          "bow": "Bows", "bows": "Bows", "claws": "Claws", "fishingrods": "Fishing Rods",
          "onehandaxes": "One Hand Axes", "onehandmaces": "One Hand Maces", "onehandswords": "One Hand Swords",
          "onesword": "One Hand Swords", "rapiers": "Thrusting One Hand Swords", "scepters": "Sceptres",
          "sceptre": "Sceptres", "twohandaxes": "Two Hand Axes", "twohandmaces": "Two Hand Maces",
          "twohandswords": "Two Hand Swords", "twosword": "Two Hand Swords", "wand": "Wands", "wands": "Wands"}


def item_class(group):
    """The game's item Class for a poe.watch group, or None when it cannot be told."""
    return _CLASS.get((group or "").lower())


def norm(r, cat=""):
    base, variant, foul = split_name(r.get("name"))
    hist = r.get("history") or r.get("sevenDaysHistory")
    series = [float(x) for x in hist] if isinstance(hist, list) and len(hist) >= 2 and all(
        isinstance(x, (int, float)) for x in hist) else None
    infl = [x for x in (r.get("influences") or "").split(",") if x]
    return {"id": r.get("id"), "name": r.get("name") or "", "unique": base, "variant": variant, "foulborn": foul,
            "cat": cat, "group": r.get("group") or "", "chaos": float(r.get("mean") or 0),
            "divine": float(r.get("divine") or 0), "change": r.get("change"), "series": series,
            "listings": r.get("activeListingCount") if r.get("activeListingCount") is not None else r.get("daily"),
            "low": bool(r.get("lowConfidence")), "links": int(r.get("linkCount") or 0), "icon": r.get("icon") or "",
            "implicits": list(r.get("implicits") or []), "explicits": list(r.get("explicits") or []),
            "influences": infl, "ilvl": int(r.get("itemLevel") or 0),
            "width": int(r.get("width") or 1), "height": int(r.get("height") or 1)}


def uniques(records, cats=None, min_chaos=0.0, query="", include_low=False, foulborn=None):
    """Unique rows, most valuable first. foulborn: None = all, True = only Foulborn, False = none."""
    q = (query or "").lower()
    out = [r for r in records
           if (not cats or r["cat"] in cats) and r["chaos"] >= min_chaos and (include_low or not r["low"])
           and (foulborn is None or r["foulborn"] == foulborn) and (not q or q in r["name"].lower())]
    out.sort(key=lambda r: -r["chaos"])
    return out


def plain_uniques(records, cats=None, min_chaos=0.0, query="", include_low=False):
    """One row per unique (not Foulborn, not linked): its cheapest variant's record plus how many variants exist -
    corruptions are searched by the unique's real name, which poe.watch's variant names ("(Diamond)") are not."""
    q = (query or "").lower()
    by = {}
    for r in records:
        if r["foulborn"] or r["links"] or (r["low"] and not include_low) or (cats and r["cat"] not in cats):
            continue
        if q and q not in r["unique"].lower():
            continue
        g = by.setdefault(r["unique"], [])
        g.append(r)
    out = []
    for name, grp in by.items():
        cheapest = min(grp, key=lambda r: r["chaos"])
        if cheapest["chaos"] < min_chaos:
            continue
        out.append({**cheapest, "variants": len(grp)})
    out.sort(key=lambda r: -r["chaos"])
    return out


def label(r):
    bits = [f"{r['links']}L"] if r.get("links") else []
    return r["name"] + (f"  ({', '.join(bits)})" if bits else "")


def normal_price(records, unique):
    """Price of the plain (not Foulborn, unlinked when there is a choice) version of a unique, or None."""
    plain = [r for r in records if r["unique"] == unique and not r["foulborn"] and not r["low"]]
    if not plain:
        plain = [r for r in records if r["unique"] == unique and not r["foulborn"]]
    if not plain:
        return None
    unlinked = [r for r in plain if not r["links"]] or plain
    return min(r["chaos"] for r in unlinked)


def foulborn(records, cats=None, min_chaos=0.0, query="", include_low=False):
    """Foulborn variants with how much more (or less) they are worth than the normal unique."""
    rows = []
    for r in uniques(records, cats, min_chaos, query, include_low, foulborn=True):
        base = normal_price(records, r["unique"])
        rows.append({**r, "normal": base, "ratio": (r["chaos"] / base) if base else None})
    return rows


def vestigial(mods, min_chaos=0.0, query="", include_low=False):
    """-> [{"mod", "items" (most valuable first), "best", "n"}], the modifiers whose best item is worth most first."""
    q = (query or "").lower()
    out = []
    for m in mods or ():
        items = [dict(it) for it in m.get("items") or () if (include_low or not it.get("lowConfidence"))
                 and float(it.get("mean") or 0) >= min_chaos]
        tmpl = m.get("template") or ""
        if not items or (q and q not in tmpl.lower() and not any(q in (it.get("name") or "").lower()
                                                                  for it in items)):
            continue
        items.sort(key=lambda it: -float(it.get("mean") or 0))
        out.append({"mod": tmpl, "items": items, "best": float(items[0].get("mean") or 0), "n": len(items)})
    out.sort(key=lambda m: -m["best"])
    return out


def bases(records, influence="any", min_ilvl=0, min_chaos=0.0, query="", include_low=False):
    """influence: 'any', 'none', 'double' (two influences) or one influence name."""
    q = (query or "").lower()
    out = []
    for r in records:
        inf = r["influences"]
        if influence == "none" and inf or influence == "double" and len(inf) < 2:
            continue
        if influence in INFLUENCES and influence not in inf:
            continue
        if r["ilvl"] < min_ilvl or r["chaos"] < min_chaos or (r["low"] and not include_low):
            continue
        if q and q not in r["name"].lower():
            continue
        out.append(r)
    out.sort(key=lambda r: -r["chaos"])
    return out


# -- corrupted implicits from live listings --------------------------------------------------------------------------------
def _template(text):
    t = re.sub(r"\(([\d.]+)-([\d.]+)\)", "#", text or "")          # "+(25-40) to ..." and "+32 to ..." -> "# to ..."
    t = re.sub(r"\d+(\.\d+)?", "#", t)
    return re.sub(r"[+-]#", "#", t).strip().lower()


def _display(template_text, rolls):
    """'#% increased Attack Speed' + the rolls seen [12, 14] -> '12-14% increased Attack Speed'."""
    if not rolls:
        return template_text
    lo, hi = min(rolls), max(rolls)
    val = f"{lo:g}" if lo == hi else f"{lo:g}-{hi:g}"
    return template_text.replace("#", val, 1)


def corruption_summary(listings, normal_implicits, to_chaos):
    """Group corrupted listings of one unique by each implicit the corruption gave them (numbers ignored, so every
    roll of '#% increased Attack Speed' is one group; a double-corrupted item counts in both of its groups).
    -> [{"implicit", "key" (text without numbers), "n", "floor", "median", "listings"}], groups by their cheapest listing, dearest first;
    'no new implicit' = corrupted with the normal implicit (e.g. only sockets or nothing changed)."""
    normal = {_template(t) for t in normal_implicits or ()}
    groups = {}
    for l in listings:
        c = to_chaos(l)
        if c is None:
            continue
        imps = [m["text"] for m in (l.get("item") or {}).get("mods", []) if m.get("kind") == "implicit"]
        new = [t for t in imps if _template(t) not in normal] or [None]
        for t in new:
            key = _template(t) if t else "no new implicit"
            g = groups.setdefault(key, {"implicit": key, "key": key, "n": 0, "floor": None, "listings": [], "_rolls": [],
                                        "_text": t})
            g["n"] += 1
            g["floor"] = c if g["floor"] is None else min(g["floor"], c)
            g["listings"].append((c, l))
            if t:
                nums = re.findall(r"\d+(?:\.\d+)?", t)
                if len(nums) == 1:
                    g["_rolls"].append(float(nums[0]))
    out = []
    for g in groups.values():
        if g["_text"]:
            tmpl = re.sub(r"\d+(\.\d+)?", "#", g["_text"], count=1) if len(g["_rolls"]) == g["n"] else g["_text"]
            g["implicit"] = _display(tmpl, g["_rolls"]) if len(g["_rolls"]) == g["n"] else g["_text"]
        prices = sorted(p for p, _ in g["listings"])
        g["median"], g["top"] = prices[len(prices) // 2], prices[-1]
        out.append({k: v for k, v in g.items() if not k.startswith("_")})
    out.sort(key=lambda g: -(g["floor"] or 0))
    return out


IMPLICIT_COUNT = "pseudo.pseudo_number_of_implicit_mods"   # the trade site's "# Implicit Modifiers"
SCAN_MODES = ("cheap", "dear", "double")


def corrupted_query(name, base_type, online=True, mode="cheap", max_chaos=None):
    """Corrupted copies of a unique. mode "cheap" = cheapest first; "dear" = dearest first (with max_chaos the
    joke asks - 999 mirrors - stay out on the trade site's side); "double" = two or more implicits (a double
    corruption gives two), cheapest first."""
    q = {"status": {"option": "available" if online else "any"}, "name": name,
         "filters": {"misc_filters": {"filters": {"corrupted": {"option": "true"}}}}}
    if base_type:
        q["type"] = base_type
    if mode == "double":
        q["stats"] = [{"type": "and", "filters": [{"id": IMPLICIT_COUNT, "value": {"min": 2}}]}]
    if mode == "dear" and max_chaos:
        q["filters"]["trade_filters"] = {"filters": {"price": {"max": int(max_chaos)}}}
    return {"query": q, "sort": {"price": "desc" if mode == "dear" else "asc"}}


def double_summary(listings, normal_implicits, to_chaos):
    """Group double-corrupted listings by their pair of new implicits (numbers ignored, order ignored).
    -> [{"implicit": "A + B", "parts": [A, B], "key", "n", "floor", "median", "top", "listings"}], dearest floor first."""
    normal = {_template(t) for t in normal_implicits or ()}
    groups = {}
    for l in listings:
        c = to_chaos(l)
        if c is None:
            continue
        imps = [m["text"] for m in (l.get("item") or {}).get("mods", []) if m.get("kind") == "implicit"]
        new = [t for t in imps if _template(t) not in normal]
        if len(new) < 2:
            continue                                       # a unique with two implicits of its own, not a double
        new.sort(key=_template)
        key = " + ".join(_template(t) for t in new)
        g = groups.setdefault(key, {"key": key, "parts": [], "n": 0, "floor": None, "listings": [], "_rolls": {}})
        g["n"] += 1
        g["floor"] = c if g["floor"] is None else min(g["floor"], c)
        g["listings"].append((c, l))
        for t in new:
            g["_rolls"].setdefault(_template(t), []).append(t)
    out = []
    for g in groups.values():
        parts = []
        for tmpl, texts in g.pop("_rolls").items():
            rolls = [float(x) for t in texts for x in re.findall(r"\d+(?:\.\d+)?", t)[:1]]
            one = all(len(re.findall(r"\d+(?:\.\d+)?", t)) == 1 for t in texts)
            parts.append(_display(re.sub(r"\d+(\.\d+)?", "#", texts[0], count=1), rolls) if one and rolls else texts[0])
        g["parts"], g["implicit"] = parts, " + ".join(parts)
        prices = sorted(p for p, _ in g["listings"])
        g["median"], g["top"] = prices[len(prices) // 2], prices[-1]
        out.append(g)
    out.sort(key=lambda g: -(g["floor"] or 0))
    return out


# -- loading ----------------------------------------------------------------------------------------------------------------
class WatchStore:
    def __init__(self, fetch=None, now=time.time):
        self.data = {}           # key -> normalised list
        self.updated = {}
        self.errors = {}
        self._busy = set()
        self._lock = threading.Lock()
        self._fetch = fetch or self._get
        self.now = now

    @staticmethod
    def _url(key, league):
        lg = requests.utils.quote(league)
        if key == "bases":
            return f"{API}/get?category=bases&league={lg}"
        if key == "vestigial":
            return f"{API}/vestigial-mods?league={lg}"
        return f"{API}/get2?category={key}&league={lg}"

    @staticmethod
    def _get(url):
        r = _HTTP.get(url, timeout=(8, 60))
        r.raise_for_status()
        return r.json()

    def _path(self, key, league):
        return os.path.join(CACHE_DIR, f"{re.sub(r'[^A-Za-z0-9]+', '_', league).lower()}__{key}.json")

    def load(self, key, league, force=False):
        """Fetch (or read from the disk cache) one category -> normalised records (vestigial: raw list)."""
        path = self._path(key, league)
        age = MAX_AGE.get(key, DEFAULT_AGE)
        raw = None
        if not force and os.path.isfile(path) and self.now() - os.path.getmtime(path) < age:
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
            except (OSError, ValueError):
                raw = None
        if raw is None:
            try:
                raw = self._fetch(self._url(key, league))
                if not isinstance(raw, list):
                    raise ValueError("unexpected answer")
                os.makedirs(CACHE_DIR, exist_ok=True)
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(raw, f)
                os.replace(tmp, path)
                self.errors.pop(key, None)
            except Exception as exc:
                log.info("poe.watch %s failed: %s", key, exc)
                self.errors[key] = str(exc)
                if os.path.isfile(path):                      # offline: an old copy beats nothing
                    with open(path, encoding="utf-8") as f:
                        raw = json.load(f)
                else:
                    return None
        recs = raw if key == "vestigial" else [norm(r, key) for r in raw if isinstance(r, dict)]
        with self._lock:
            self.data[key] = recs
            self.updated[key] = os.path.getmtime(path) if os.path.isfile(path) else self.now()
        return recs

    def records(self, keys):
        out = []
        for k in keys:
            out += self.data.get(k) or []
        return out

    def missing(self, keys):
        return [k for k in keys if k not in self.data]

    def load_async(self, keys, league, done, force=False):
        todo = [k for k in keys if (force or k not in self.data) and k not in self._busy]
        if not todo:
            return False
        self._busy.update(todo)

        def run():
            try:
                for k in todo:
                    try:
                        self.load(k, league, force)
                    finally:
                        self._busy.discard(k)
                    done()
            finally:
                done()
        threading.Thread(target=run, daemon=True, name="poe.watch").start()
        return True

    def busy(self):
        return bool(self._busy)
