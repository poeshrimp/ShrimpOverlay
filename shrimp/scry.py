"""Which map is worth scrying? Combines poewiki card drop restrictions (Cargo API)
with live poe.ninja card prices.

Only cards that drop from *specific areas* can be attributed to a map, so the score is
"value of the cards that are restricted to this map". Cards that drop everywhere are
listed separately. Data is cached for a week; everything degrades gracefully offline.
"""
from __future__ import annotations

import json
import os
import re
import time

import requests

from .config import TMP, VERSION, APP_ID, CONTACT, log
from .ninja import key

WIKI = "https://www.poewiki.net/w/api.php"
CACHE = os.path.join(TMP, "scry_cache.json")
MAX_AGE = 7 * 86400
_HTTP = requests.Session()
_HTTP.headers.update({"User-Agent": f"{APP_ID}/{VERSION} ({CONTACT})"})

GRADES = ["S", "A", "B", "C", "D"]
GRADE_COLORS = {"S": "#f5c451", "A": "#34d399", "B": "#5ec8ff", "C": "#a3adc2", "D": "#fb7185", "-": "#5b6578"}


def _cargo(tables, fields, where, limit=500, offset=0):
    r = _HTTP.get(WIKI, params={"action": "cargoquery", "format": "json", "tables": tables,
                                "fields": fields, "where": where, "limit": limit, "offset": offset},
                  timeout=(8, 30))
    r.raise_for_status()
    js = r.json()
    if "error" in js:
        raise RuntimeError(str(js["error"])[:200])
    return [row["title"] for row in js.get("cargoquery", [])]


def _split_ids(s):
    return [x.strip() for x in re.split(r"[,;]", s or "") if x.strip()]


def _clean_wiki(s):
    """Wiki markup -> plain text ([[A|b]] -> b, <br> -> space, tags removed)."""
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s or "")
    s = re.sub(r"<br\s*/?>", " ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _monster_name(m):
    m = m.strip()
    if "/" in m:
        m = m.rsplit("/", 1)[-1]
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", m).strip()


def wiki_url(name):
    import urllib.parse
    return "https://www.poewiki.net/wiki/" + urllib.parse.quote((name or "").replace(" ", "_"))


_FIELD_TIERS = [
    "items.name=name,items.drop_areas=areas,items.stack_size=stack,items.drop_monsters=mon,"
    "items.drop_text=dtext,items.drop_level=dlvl,items.drop_level_maximum=dmax",
    "items.name=name,items.drop_areas=areas,items.stack_size=stack,items.drop_monsters=mon,items.drop_text=dtext",
    "items.name=name,items.drop_areas=areas,items.stack_size=stack",
    "items.name=name,items.drop_areas=areas",
]


def fetch_card_drops():
    """-> {card: {"areas": [..], "stack": int|None, "monsters": [..], "text": str, "min_level", "max_level"}}"""
    rows = None
    for where in ('items.class_id="DivinationCard"', 'items.class="Divination Cards"'):
        for fields in _FIELD_TIERS:
            try:
                rows, off = [], 0
                while True:
                    chunk = _cargo("items", fields, where, 500, off)
                    rows += chunk
                    if len(chunk) < 500 or off > 3000:
                        break
                    off += 500
                if rows:
                    break
            except Exception as exc:
                log.info("wiki card query failed (%s): %s", where, exc)
                rows = None
        if rows:
            break
    if not rows:
        raise RuntimeError("poewiki returned no divination cards")

    area_ids = set()
    for r in rows:
        area_ids.update(_split_ids(r.get("areas")))
    names = {}
    ids = sorted(area_ids)
    for i in range(0, len(ids), 40):
        cond = " OR ".join(f'areas.id="{a}"' for a in ids[i:i + 40])
        try:
            for r in _cargo("areas", "areas.id=aid,areas.name=aname", cond, 500):
                names[r["aid"]] = r["aname"]
        except Exception as exc:
            log.info("wiki area lookup failed: %s", exc)
        time.sleep(0.2)

    def _int(v):
        try:
            return int(v) if v not in (None, "") else None
        except ValueError:
            return None
    out = {}
    for r in rows:
        out[r["name"]] = {
            "areas": [names.get(a, a) for a in _split_ids(r.get("areas"))],
            "stack": _int(r.get("stack")),
            "monsters": [_monster_name(m) for m in _split_ids(r.get("mon"))][:12],
            "text": _clean_wiki(r.get("dtext")),
            "min_level": _int(r.get("dlvl")), "max_level": _int(r.get("dmax"))}
    return out


def load_drops(force=False):
    if not force and os.path.exists(CACHE):
        try:
            with open(CACHE, encoding="utf-8") as f:
                js = json.load(f)
            if js.get("v") == 2 and time.time() - js.get("ts", 0) < MAX_AGE and js.get("cards"):
                return js["cards"], None
        except Exception:
            pass
    try:
        cards = fetch_card_drops()
        with open(CACHE, "w", encoding="utf-8") as f:
            json.dump({"v": 2, "ts": time.time(), "cards": cards}, f)
        return cards, None
    except Exception as exc:
        log.warning("scry drops unavailable: %s", exc)
        try:                                   # stale cache beats nothing
            with open(CACHE, encoding="utf-8") as f:
                return json.load(f).get("cards", {}), f"using cached data ({exc})"
        except Exception:
            return {}, str(exc)


def build_map_table(drops: dict, card_prices: dict, min_value: float = 5.0):
    """drops: card->{areas,stack}; card_prices: key(name)->ninja item.
    -> (maps: list sorted by total value, anywhere: list of valuable unrestricted cards)"""
    per_map = {}
    anywhere = []
    for card, info in drops.items():
        it = card_prices.get(key(card))
        if not it or it["chaos"] < min_value:
            continue
        row = {"name": card, "chaos": it["chaos"], "change": it.get("change"),
               "series": it.get("series"), "stack": info.get("stack") or it.get("stack"),
               "reward": it.get("reward", "")}
        if not info["areas"]:
            anywhere.append(row)
        for area in info["areas"]:
            per_map.setdefault(area, []).append(row)
    maps = []
    for area, cards in per_map.items():
        cards.sort(key=lambda c: -c["chaos"])
        maps.append({"map": area, "cards": cards, "total": sum(c["chaos"] for c in cards),
                     "top": cards[0], "count": len(cards)})
    maps.sort(key=lambda m: -m["total"])
    totals = sorted(m["total"] for m in maps)
    for m in maps:
        pct = (totals.index(m["total"]) + 1) / len(totals) if totals else 0
        m["grade"] = "S" if pct >= 0.95 else "A" if pct >= 0.80 else "B" if pct >= 0.55 else \
            "C" if pct >= 0.30 else "D"
    anywhere.sort(key=lambda c: -c["chaos"])
    return maps, anywhere
