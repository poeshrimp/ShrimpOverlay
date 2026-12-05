"""Divination card explorer data: which maps drop which cards, how often, and what that is worth.

Sources (both community projects, cached on disk, everything degrades to the last good copy when offline):
  * Maps of Exile (github.com/deathbeam/maps-of-exile, site/src/data): every card's drop areas, stack, reward and a
    reference weight; every map with its level range and layout / density / boss ratings; the total drop-pool weight.
  * wraeclast.cards: community-observed drop weights for the current league (used when enough cards were seen).

Value per map = sum over the cards that can drop there of  price x weight / pool weight, shown "per 1,000 cards"
(how much 1,000 card drops would be worth on average from cards that are specific to that map). Cards that drop
everywhere add the same to every map, so they are listed but do not rank maps. A card whose price looks like an
outlier for how common it is (far above its weight class) is left out of the value, and marked; you can flip any
card in or out by hand.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time

import requests

from .config import APP_ID, CONTACT, TMP, VERSION, log
from .ninja import key

MOE = "https://raw.githubusercontent.com/deathbeam/maps-of-exile/main/site/src/data/"
WC = "https://wraeclast.cards"
CACHE = os.path.join(TMP, "divcards_cache.json")
MAX_AGE = 2 * 86400
MIN_OBSERVED = 250_000            # a league's community weights are used only after this many cards were recorded
PER = 1000                        # values are shown per 1,000 card drops
MAP_TYPES = ("map", "unique map", "special map")
COMMON_WEIGHT = 200               # outlier checks look only at common cards: a rare card being dear is the point
_HTTP = requests.Session()
_HTTP.headers.update({"User-Agent": f"{APP_ID}/{VERSION} ({CONTACT})"})
_LOCK = threading.Lock()


# -- building the model (pure) -----------------------------------------------------------------------------------------
def pick_league(index):
    """The current (non-historical) PoE1 league with enough observations, from wraeclast.cards' index."""
    leagues = (((index or {}).get("games") or {}).get("poe1") or {}).get("leagues") or []
    best = None
    for lg in leagues:
        if lg.get("historical") or (lg.get("observed_total") or 0) < MIN_OBSERVED or not lg.get("url"):
            continue
        if best is None or (lg.get("observed_total") or 0) > (best.get("observed_total") or 0):
            best = lg
    return best


def map_name(m):
    n = m.get("name") or ""
    return n[:-4] if n.endswith(" Map") else n


def build(moe_cards, moe_maps, moe_globals, wc_cards=None, wc_league=None):
    """-> {"cards": {key: card}, "maps": {name: map}, "pool": int, "league": str|None}."""
    maps, area_to_map = {}, {}
    for m in moe_maps or []:
        if m.get("type") not in MAP_TYPES:
            continue
        name = map_name(m)
        r = m.get("rating") or {}
        maps[name] = {"name": name, "type": m.get("type"), "levels": list(m.get("levels") or []),
                      "rating": {k: r[k] for k in ("layout", "density", "boss") if isinstance(r.get(k), (int, float))},
                      "atlas": bool(m.get("atlas")), "cards": [],
                      # for the Atlas tab: layout facts, the boss note, neighbours on the atlas
                      "tags": {k: v for k, v in (m.get("tags") or {}).items() if v is True},
                      "boss_note": ((m.get("info") or {}).get("boss") or "").strip(),
                      "connected": [map_name({"name": c}) for c in m.get("connected") or []],
                      "image": m.get("image") or ""}
        for i in m.get("ids") or []:
            area_to_map[i] = name
    community = {}
    for c in wc_cards or []:
        w = c.get("community_estimated_weight") or 0
        if w and w > 0 and c.get("name"):
            community[key(c["name"])] = float(w)
    cards = {}
    for c in moe_cards or []:
        name = c.get("name")
        if not name:
            continue
        k = key(name)
        drop = c.get("drop") or {}
        areas = sorted({area_to_map[a] for a in drop.get("areas") or [] if a in area_to_map})
        w_moe = float(c.get("weight") or 0)
        w = community.get(k) or w_moe
        art = c.get("art") if str(c.get("art") or "").startswith("https://") else None
        cards[k] = {"name": name, "stack": c.get("stack"), "reward": c.get("reward") or "", "art": art,
                    "weight": w, "weight_src": "league" if k in community else ("reference" if w_moe else ""),
                    "maps": areas, "anywhere": not drop.get("areas") and not drop.get("monsters"),
                    "monsters": list(drop.get("monsters") or []), "min_level": drop.get("min_level"),
                    "text": drop.get("text") or ""}
        for a in areas:
            maps[a]["cards"].append(k)
    pool = int((moe_globals or {}).get("droppool_weight") or 0)
    return {"cards": cards, "maps": maps, "pool": pool, "league": (wc_league or {}).get("name")}


def auto_outliers(priced):
    """Common cards priced far above others just as common (thin or manipulated listings): price > Q3 + 3 x IQR within
    a weight class (log2 buckets, weight >= COMMON_WEIGHT), needing at least 4 priced cards in the class. Rare cards
    are never flagged. `priced`: [(key, weight, chaos)] -> set of keys."""
    buckets = {}
    for k, w, chaos in priced:
        if w and w >= COMMON_WEIGHT and chaos:
            buckets.setdefault(int(math.log2(w)), []).append((k, chaos))
    out = set()
    for items in buckets.values():
        if len(items) < 4:
            continue
        vals = sorted(c for _, c in items)
        q1, q3 = _quantile(vals, 0.25), _quantile(vals, 0.75)
        cap = q3 + 3 * (q3 - q1)
        out.update(k for k, c in items if c > cap)
    return out


def _quantile(vals, q):
    pos = (len(vals) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (pos - lo)


def explore(model, prices, flags=None, min_level=None, hidden=frozenset()):
    """Rank maps by the value of their cards.

    prices: {card key: chaos}. flags: {card key: "out" | "in"} (a manual choice beats the automatic rules).
    hidden: card keys your loot filter hides - you would not pick them up, so they do not count unless flagged "in".
    -> {"maps": [map rows, best first], "cards": [card rows, dearest first], "outliers": set of keys}"""
    flags = flags or {}
    pool = model.get("pool") or 0
    cards = model.get("cards") or {}
    auto = auto_outliers([(k, c["weight"], prices.get(k)) for k, c in cards.items()])
    excluded = {k for k in cards if ((k in auto or k in hidden) and flags.get(k) != "in") or flags.get(k) == "out"}
    rows = {}
    for k, c in cards.items():
        chaos = prices.get(k)
        rate = (c["weight"] / pool) if pool and c["weight"] else 0.0
        ev = chaos * rate * PER if chaos and rate else 0.0
        rows[k] = {**c, "key": k, "chaos": chaos, "rate": rate, "ev": ev, "auto_outlier": k in auto or k in hidden,
                   "filter_hidden": k in hidden,
                   "excluded": k in excluded, "flag": flags.get(k)}
    maps = []
    for m in (model.get("maps") or {}).values():
        if min_level and m["levels"] and max(m["levels"]) < min_level:
            continue
        own = sorted((rows[k] for k in m["cards"] if k in rows), key=lambda r: (-r["ev"], -(r["chaos"] or 0)))
        priced = [r for r in own if r["chaos"]]
        if not priced:
            continue
        total = sum(r["ev"] for r in priced if not r["excluded"])
        maps.append({**m, "ev": total, "card_rows": own, "n_priced": len(priced),
                     "n_excluded": sum(1 for r in priced if r["excluded"]),
                     "best": max((r["chaos"] for r in priced if not r["excluded"]), default=0.0)})
    maps.sort(key=lambda m: (-m["ev"], m["name"]))
    top = maps[0]["ev"] if maps else 0.0
    for m in maps:
        m["share"] = (m["ev"] / top) if top else 0.0
    card_rows = sorted(rows.values(), key=lambda r: (-(r["chaos"] or 0), r["name"]))
    return {"maps": maps, "cards": card_rows, "outliers": auto}


def ev_color(share):
    """The colour bar left of a map row: red (little) -> amber -> green (best), like a heat scale."""
    s = min(max(share, 0.0), 1.0)
    if s < 0.5:
        a, b, t = (200, 64, 52), (214, 160, 58), s / 0.5
    else:
        a, b, t = (214, 160, 58), (64, 186, 96), (s - 0.5) / 0.5
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# -- downloading / caching -----------------------------------------------------------------------------------------------
def _get_json(url):
    r = _HTTP.get(url, timeout=(8, 30))
    r.raise_for_status()
    return r.json()


def download():
    raw = {"moe_cards": _get_json(MOE + "cards.json"), "moe_maps": _get_json(MOE + "maps.json"),
           "moe_globals": _get_json(MOE + "globals.json"), "wc_cards": None, "wc_league": None}
    try:
        lg = pick_league(_get_json(WC + "/data/drop-rates/index.json"))
        if lg:
            data = _get_json(WC + lg["url"])
            raw["wc_cards"], raw["wc_league"] = data.get("cards") or [], {"name": lg.get("name"),
                                                                           "observed": lg.get("observed_total")}
    except Exception as exc:                       # league weights are a refinement; the reference weights still work
        log.info("wraeclast.cards weights unavailable: %s", exc)
    return raw


def load(force=False, path=CACHE, fetch=download, now=time.time):
    """-> (model or None, error text or None). Uses the cache while it is fresh, the stale cache when offline."""
    with _LOCK:
        cached = None
        try:
            with open(path, encoding="utf-8") as f:
                cached = json.load(f)
        except FileNotFoundError:
            pass
        except Exception as exc:
            log.info("div card cache unreadable: %s", exc)
        if cached and not force and now() - cached.get("ts", 0) < MAX_AGE:
            return build(**cached["raw"]), None
        try:
            raw = fetch()
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"ts": now(), "raw": raw}, f, separators=(",", ":"))
            os.replace(tmp, path)
            return build(**raw), None
        except Exception as exc:
            log.warning("div card data download failed: %s", exc)
            if cached:
                return build(**cached["raw"]), f"offline - using data from {time.strftime('%d %b', time.localtime(cached.get('ts', 0)))}"
            return None, str(exc)[:160]
