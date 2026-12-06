"""Live searches: Shrimp builds the trade search, keeps it, and opens it on the trade site in live mode in your
browser - the site then shows (and chimes for) each new listing that matches.

Why the browser: the trade site only streams live results to a logged-in session. Taking the session cookie into a
tool is what GGG asks players not to do, so the overlay never touches it; the browser you are logged in with runs
the live search. Shrimp's part is the search itself (map regex picks, "atlas drops" minimums, the filters of a price
check, a maximum price) and keeping the ones you use (Live tab). Opening one costs one search request, made when you
click - nothing runs in the background, and nothing is ever bought or whispered for you.

Builders return a trade query body ({"query": ..., "sort": ...}); `with_price` sets the maximum price.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.parse
import uuid

from .config import TMP, log
from .statmatch import norm_stat

PATH = os.path.join(TMP, "livesearches.json")
CURRENCIES = (("equiv", "chaos equivalent"), ("chaos", "chaos"), ("divine", "divine"))
STATUSES = (("online", "online"), ("securable", "instant buyout"), ("available", "online + away"))

# 3.30 maps have no Item Quantity: their "Atlas Drops: +58%" is the site's map filter "map_bonus" (checked against
# the site's filter list; a map_iiq minimum found no maps at all)
MAP_PROPS = (("map_bonus", "Atlas Drops"), ("map_iir", "Item Rarity"), ("map_packsize", "Pack Size"))
# a map's "atlas drops" and delirium, as the trade site's stats (checked against the catalogue before use)
MAP_DROPS = (("pseudo.pseudo_map_more_map_drops", "More Maps"),
             ("pseudo.pseudo_map_more_currency_drops", "More Currency"),
             ("pseudo.pseudo_map_more_scarab_drops", "More Scarabs"),
             ("pseudo.pseudo_map_more_card_drops", "More Div Cards"))
# "Players in Area are #% Delirious": since 3.30 a Delirium Orb reforges a rare map with it at a random 5-50%
DELIRIOUS = "explicit.stat_1715784068"
REWARD_PREFIX = "explicit.delirium_reward_"           # "Delirium Reward Type: Currency" ... (the orb's type)
# special map kinds: Originator maps (the "tier 16.5" ones) carry this implicit; Nightmare Map is its own base
ORIGINATOR = "implicit.stat_2696470877"              # "Area is Influenced by the Originator's Memories"
SPECIALS = (("", "any map"), ("originator", "Originator (T16.5)"), ("no_originator", "not Originator"),
            ("nightmare", "Nightmare Map"))
REGEX_MINS = {"quantity": "map_bonus", "rarity": "map_iir", "pack": "map_packsize"}   # Regex tab -> map filters
JEWEL_KINDS = (("jewel", "Any jewel"), ("jewel.base", "Regular jewel"), ("jewel.abyss", "Abyss jewel"),
               ("jewel.cluster", "Cluster jewel"))
LIVE_LIMIT = 20                     # the trade site runs about this many live searches at once (per account)


def _body(status="online"):
    return {"query": {"status": {"option": status}, "stats": [], "filters": {}}, "sort": {"price": "asc"}}


def _filters(body, group):
    return body["query"]["filters"].setdefault(group, {"filters": {}})["filters"]


def _minmax(lo=None, hi=None):
    v = {}
    if lo not in (None, ""):
        v["min"] = lo
    if hi not in (None, ""):
        v["max"] = hi
    return v


def _num(v):
    try:
        f = float(str(v).strip().rstrip("%").replace(",", "."))
    except (TypeError, ValueError):
        return None
    return int(f) if f.is_integer() else f


def with_price(body, price_max=None, currency="equiv"):
    """The maximum price (in `currency`; 'equiv' = the trade site's chaos-equivalent). None removes it."""
    tf = _filters(body, "trade_filters")
    p = _num(price_max)
    if p is None or p <= 0:
        tf.pop("price", None)
    else:
        tf["price"] = {"max": p}
        if currency in ("chaos", "divine"):
            tf["price"]["option"] = currency
    return body


def _range(v):
    if isinstance(v, (tuple, list)):
        return _minmax(_num(v[0]), _num(v[1]))
    return _minmax(_num(v))


def add_stats(body, mins=None, want=(), avoid=(), want_all=True):
    """mins: {stat id: minimum, (min, max) or None} (all must be there); want: stat ids (all, or at least one when
    want_all is False); avoid: stat ids that must not be there."""
    stats = body["query"]["stats"]
    req = [{"id": sid, "value": _range(v), "disabled": False} for sid, v in (mins or {}).items()]
    want = [w for w in want if w not in (mins or {})]
    if want and want_all:
        req += [{"id": sid, "value": {}, "disabled": False} for sid in want]
    if req:
        stats.append({"type": "and", "filters": req})
    if want and not want_all:
        stats.append({"type": "count", "value": {"min": 1},
                      "filters": [{"id": sid, "value": {}, "disabled": False} for sid in want]})
    if avoid:
        stats.append({"type": "not", "filters": [{"id": sid, "value": {}, "disabled": False} for sid in avoid]})
    return body


def map_query(tier=(None, None), props=None, drops=None, want=(), avoid=(), want_all=True, blighted="",
              corrupted=None, status="online", delirious=(None, None), reward=None, special=""):
    """Maps: tier range, quantity / rarity / pack size minimums (`props`: {"map_bonus": 80}; "Atlas Drops"), atlas-drop minimums
    (`drops`: {stat id: min}), modifiers wanted / avoided (stat ids). blighted: '' / 'blighted' / 'uber' / 'no'.
    delirious: (min, max) %; reward: a "Delirium Reward Type" stat id; special: one of SPECIALS."""
    b = _body(status)
    if special == "nightmare":
        b["query"]["type"] = "Nightmare Map"
    _filters(b, "type_filters")["category"] = {"option": "map"}
    mf = _filters(b, "map_filters")
    t = _minmax(_num(tier[0]), _num(tier[1]))
    if t:
        mf["map_tier"] = t
    props = dict(props or {})
    if "delirious" in props:                              # the Regex tab's range, when no range was given here
        rng = props.pop("delirious")
        if not _range(delirious):
            delirious = rng
    for key, v in props.items():
        key = "map_bonus" if key == "map_iiq" else key    # older saved searches: maps have no Item Quantity now
        n = _num(v)
        if n:
            mf[key] = {"min": n}
    if blighted == "blighted":
        mf["map_blighted"] = {"option": "true"}
    elif blighted == "uber":
        mf["map_uberblighted"] = {"option": "true"}
    elif blighted == "no":
        mf["map_blighted"] = {"option": "false"}
        mf["map_uberblighted"] = {"option": "false"}
    if not mf:
        del b["query"]["filters"]["map_filters"]
    if corrupted in (True, False):
        _filters(b, "misc_filters")["corrupted"] = {"option": "true" if corrupted else "false"}
    drops = {k: v for k, v in (drops or {}).items() if _num(v)}
    if _range(delirious):
        drops[DELIRIOUS] = tuple(delirious)
    if reward:
        drops[reward] = None
    if special == "originator":
        drops[ORIGINATOR] = None
    elif special == "no_originator":
        avoid = list(avoid) + [ORIGINATOR]
    return add_stats(b, drops, want, avoid, want_all)


def warrant_query(entry, status="online", mods=()):
    """One mercenary's warrant (the trade site's item list names each: type + 'mercenary_warrant'), with the skills /
    supports it must have (mercenary.skill_* / mercenary.support_* stat ids)."""
    b = _body(status)
    if entry.get("disc"):
        b["query"]["type"] = {"option": entry["type"], "discriminator": entry["disc"]}
    else:
        b["query"]["type"] = entry.get("type") or "Mercenary Warrant"
    return add_stats(b, want=list(mods))


# warrant market scan: the cheapest instant-buyout warrants of one mercenary against its dearest ones under a cap
# (instant buyout, because a price there can actually be paid; the cap, because asking prices run to joke values)
SCAN_N = 20
SCAN_CAP_DIV = 200
SCAN_PATH = os.path.join(TMP, "warrant_scans.json")
SCAN_TTL = 24 * 3600


def mod_stars(dear, cheap):
    """Which skills / supports are more common on the dear listings than on the cheap ones.
    dear / cheap: listings with "merc" [(id, text, kind)]. -> [{"id", "text", "kind", "stars" 0-3, "dear", "cheap"}],
    starred first. A mod on (nearly) every warrant of that mercenary gets no star: it is part of the build."""
    def count(ls):
        c = {}
        for l in ls:
            for sid, text, kind in {(m[0], m[1], m[2]) for m in l.get("merc") or ()}:
                c.setdefault(sid, [text, kind, 0])[2] += 1
        return c
    d, c = count(dear), count(cheap)
    nd, nc = max(1, len(dear)), max(1, len(cheap))
    out = []
    for sid in set(d) | set(c):
        text, kind = (d.get(sid) or c.get(sid))[:2]
        fd, fc = (d.get(sid) or [0, 0, 0])[2] / nd, (c.get(sid) or [0, 0, 0])[2] / nc
        lift = (fd + 0.05) / (fc + 0.05)
        stars = 3 if lift >= 4 and fd >= 0.2 else 2 if lift >= 2.5 and fd >= 0.15 else 1 if lift >= 1.6 and fd >= 0.1 else 0
        out.append({"id": sid, "text": text, "kind": kind, "stars": stars,
                    "dear": (d.get(sid) or [0, 0, 0])[2], "cheap": (c.get(sid) or [0, 0, 0])[2]})
    out.sort(key=lambda r: (-r["stars"], -r["dear"], r["kind"] != "skill", r["text"]))
    return out


def scan_warrant(league, entry, search_fetch=None, cap_div=SCAN_CAP_DIV, n=SCAN_N):
    """Two searches (cheapest and dearest-under-the-cap instant buyouts) for one mercenary -> {"mods", "n_dear",
    "n_cheap", "dear_range", "cheap_range"}. Only when the user asks (one click = these few requests)."""
    from . import trade
    sf = search_fetch or trade.search_and_fetch
    cheap = sf(league, warrant_query(entry, "securable"), n)
    hi = with_price(warrant_query(entry, "securable"), cap_div, "divine")
    hi["sort"] = {"price": "desc"}
    dear = sf(league, hi, n)

    def rng(ls):
        return [(l["amount"], l["currency"]) for l in ls[:1]] + [(l["amount"], l["currency"]) for l in ls[-1:]]
    ch, de = cheap.get("listings") or [], dear.get("listings") or []
    return {"mods": mod_stars(de, ch), "n_dear": len(de), "n_cheap": len(ch), "cheap_range": rng(ch),
            "dear_range": rng(de), "total": cheap.get("total")}


class ScanCache:
    """Warrant scans kept for a day per league + mercenary (a small JSON file)."""

    def __init__(self, path=SCAN_PATH, now=time.time):
        self.path, self.now = path, now
        try:
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)
        except Exception:
            self.data = {}

    def get(self, league, mtype):
        e = self.data.get(f"{league}|{mtype}")
        return e["scan"] if e and self.now() - e.get("ts", 0) < SCAN_TTL else None

    def put(self, league, mtype, scan):
        self.data[f"{league}|{mtype}"] = {"ts": self.now(), "scan": scan}
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, separators=(",", ":"))
        except Exception as exc:
            log.info("warrant scan not saved: %s", exc)


_JEWEL_MODS = None


def jewel_mods(kind="jewel"):
    """[{"id", "text", "kinds", "affix"}] - the modifiers a jewel kind can roll (assets/data/jewel_mods.json, game data
    matched to trade stats). kind: a JEWEL_KINDS key; "jewel" (any) lists them all."""
    global _JEWEL_MODS
    if _JEWEL_MODS is None:
        import sys
        base = getattr(sys, "_MEIPASS", None) or os.path.join(os.path.dirname(__file__), "..")
        try:
            with open(os.path.join(base, "assets", "data", "jewel_mods.json"), encoding="utf-8") as f:
                _JEWEL_MODS = json.load(f).get("mods", [])
        except (OSError, ValueError):
            _JEWEL_MODS = []
    want = {"jewel.base": "jewel", "jewel.abyss": "abyss", "jewel.cluster": "cluster"}.get(kind)
    return [m for m in _JEWEL_MODS if want is None or want in m["kinds"]]


def jewel_query(kind="jewel", mins=None, rarity="", status="online"):
    b = _body(status)
    tf = _filters(b, "type_filters")
    tf["category"] = {"option": kind or "jewel"}
    if rarity in ("rare", "magic", "unique", "nonunique"):
        tf["rarity"] = {"option": rarity}
    return add_stats(b, mins)


def from_price_check(body, status="online"):
    """A price check's exact search as a live search (its own price filter dropped; the live one is set later)."""
    b = json.loads(json.dumps(body))
    b["query"]["status"] = {"option": status}
    tf = b["query"].get("filters", {}).get("trade_filters", {}).get("filters", {})
    for k in ("price", "indexed", "collapse"):          # "listed within" / one-per-seller mean nothing for new listings
        tf.pop(k, None)
    b["sort"] = {"price": "asc"}
    return b


def stats_for_texts(texts, entries):
    """Map-mod texts (Regex tab) -> trade stat ids, by normalised text; texts the catalogue does not know are left out
    (they are reported, not guessed). entries: StatIndex.entries."""
    by_norm = {}
    for group in ("Explicit", "Implicit"):                # a map's own modifiers first
        for e in entries or ():
            if e.get("group") == group and e.get("norm"):
                by_norm.setdefault(e["norm"], e["id"])
    found, missing = [], []
    for t in texts:
        sid = by_norm.get(norm_stat(t))
        (found if sid else missing).append(sid or t)
    return found, missing


def from_regex(selection, entries):
    """The Regex tab's picks as map-search parts: (want ids, avoid ids, want_all, props, texts it could not map).
    props may carry "delirious": (min, max) from the tab's Delirious range."""
    fams = selection.fams
    want_t = [fams[i]["text"] for i in selection.ids("want") if i in fams]
    avoid_t = [fams[i]["text"] for i in selection.ids("avoid") if i in fams]
    want, m1 = stats_for_texts(want_t, entries)
    avoid, m2 = stats_for_texts(avoid_t, entries)
    mins = selection.mins or {}
    props = {REGEX_MINS[k]: v for k, v in mins.items() if k in REGEX_MINS}
    if mins.get("deli_min") or mins.get("deli_max"):
        props["delirious"] = (mins.get("deli_min"), mins.get("deli_max"))
    return want, avoid, selection.want_all, props, m1 + m2


def maps_from_regex(selection):
    """The Regex tab's tier / special-map icons as map-search settings:
    -> {"tier": (lo, hi) or None, "blighted": "" | "blighted" | "uber", "special": "" | "nightmare", "notes": [...]}.
    The trade site takes one tier range, so picked tiers with gaps are searched as lowest..highest (said in notes)."""
    tiers = sorted(getattr(selection, "tiers", ()) or ())
    sp = set(getattr(selection, "specials", ()) or ())
    notes = []
    tier = (tiers[0], tiers[-1]) if tiers else None
    if tiers and tiers[-1] - tiers[0] + 1 != len(tiers):
        notes.append(f"tiers {', '.join(map(str, tiers))} searched as T{tiers[0]}-{tiers[-1]}")
    blighted = ""
    if "blighted" in sp and "ravaged" in sp:
        notes.append("Blighted and Blight-ravaged together: searched as any map (one blight filter only)")
    elif "blighted" in sp:
        blighted = "blighted"
    elif "ravaged" in sp:
        blighted = "uber"
    special = "nightmare" if "nightmare" in sp else ""
    if "guardian" in sp:
        notes.append("Shaper Guardian maps have no map filter here, left out")
    return {"tier": tier, "blighted": blighted, "special": special, "notes": notes}


def reward_types(entries):
    """[(stat id, "Currency"), ...] - the Delirium reward types the trade site's stat list has, by name."""
    out = []
    for e in entries or ():
        if e.get("id", "").startswith(REWARD_PREFIX) and ":" in e.get("text", ""):
            out.append((e["id"], e["text"].split(":", 1)[1].strip()))
    return sorted(set(out), key=lambda x: x[1])


def suggest_max(chaos, pct=0.8):
    """A maximum price that only lets 'cheaper than usual' through (e.g. 80% of poe.ninja / the price check)."""
    if not chaos or chaos <= 0:
        return None
    v = chaos * pct
    return float(int(v)) if v >= 10 else round(v, 1)


def live_url(site_url):
    """The trade site's page for a search, in live mode."""
    return site_url.rstrip("/") + "/live"


def open_live(league, body, request=None, open_url=None, live=True):
    """Post the search (one request), then open it in the browser - live (new listings stream in) or as a plain
    search. -> the URL opened."""
    from . import trade
    import webbrowser
    request = request or trade.request
    r = request("POST", f"{trade.API}/search/{urllib.parse.quote(league)}", data=json.dumps(body))
    data = trade._json_or_error(r, "search")
    sid = data.get("id")
    if not sid:
        raise trade.TradeError("the trade site returned no search id")
    url = trade.web_url(league, sid)
    url = live_url(url) if live else url
    (open_url or webbrowser.open)(url)
    return url


def seller_query(body, account, status="securable"):
    """A search narrowed to one seller's listings (e.g. to buy a listed item: the trade site's own "Travel to
    Hideout" / whisper buttons then do the rest)."""
    b = json.loads(json.dumps(body))
    b["query"]["status"] = {"option": status}
    tf = b["query"].setdefault("filters", {}).setdefault("trade_filters", {"filters": {}}).setdefault("filters", {})
    tf.pop("collapse", None)
    tf["account"] = {"input": account}
    b["sort"] = {"price": "asc"}
    return b


def summary(entry):
    """One line for the Saved list: what it searches and up to what price."""
    bits = [entry.get("what") or ""]
    p = (entry["body"]["query"].get("filters", {}).get("trade_filters", {}).get("filters", {}).get("price") or {})
    if p.get("max"):
        bits.append(f"up to {p['max']:g}" + {"divine": " div", "chaos": "c"}.get(p.get("option"), "c"))
    return "  ·  ".join(b for b in bits if b)


class Store:
    """Saved live searches (a small JSON file in the data folder)."""

    def __init__(self, path=PATH, now=time.time):
        self.path, self.now = path, now
        self.lock = threading.Lock()
        self.items = []
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            self.items = [x for x in data.get("items", []) if isinstance(x, dict) and x.get("body")]
        except FileNotFoundError:
            pass
        except Exception as exc:
            log.info("saved live searches unreadable: %s", exc)

    def save(self):
        tmp = self.path + ".tmp"
        try:
            with self.lock:
                blob = json.dumps({"v": 1, "items": self.items}, separators=(",", ":"))
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(blob)
            os.replace(tmp, self.path)
        except Exception as exc:
            log.info("live searches not saved: %s", exc)

    def add(self, kind, name, body, what="", league=""):
        e = {"id": uuid.uuid4().hex[:10], "kind": kind, "name": name or kind.title(), "body": body, "what": what,
             "league": league, "created": self.now(), "opened": None}
        with self.lock:
            self.items.insert(0, e)
        self.save()
        return e

    def remove(self, eid):
        with self.lock:
            self.items = [x for x in self.items if x["id"] != eid]
        self.save()

    def get(self, eid):
        return next((x for x in self.items if x["id"] == eid), None)

    def touch(self, eid):
        e = self.get(eid)
        if e:
            e["opened"] = self.now()
            self.save()
