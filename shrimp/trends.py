"""Market trends from poe.ninja: which items moved most, and how the loot of each league mechanic is moving.

Only poe.ninja's own numbers are used. Every item carries a 7-point daily price series (ninja.build_series), so
  24h change = last point / the one before - 1,  7d change = last / first - 1.
Mechanics are judged by their *loot's market*, never by drops per hour (no honest source exists for that): the
price-weighted change of the items the mechanic yields, its most valuable drops, and a price-weighted index series.
"""
from __future__ import annotations

import re

MIN_LISTINGS = 20              # stash items listed fewer times than this: one trade can move the price
MIN_TRADED = 10                # exchange items: fewer units than this traded (poe.ninja volume / price) = too thin

# (key, label, [(ninja type, name regex or None for the whole category)]) - what each mechanic drops that poe.ninja
# prices. A mechanic with no priced items in the current league is simply not shown.
MECHANICS = (
    ("harvest", "Harvest", [("Currency", r"Crystallised Lifeforce")]),
    ("expedition", "Expedition", [("Artifact", None), ("Currency", r"^(Exotic Coinage|Astragali|Burial Medallion|"
                                                                    r"Scrap Metal)$")]),
    ("delirium", "Delirium", [("DeliriumOrb", None), ("Fragment", r"^Simulacrum")]),
    ("ritual", "Ritual", [("Omen", None), ("Fragment", r"^Ritual (Splinter|Vessel)$")]),
    ("blight", "Blight", [("Oil", None), ("BlightedMap", None)]),
    ("essence", "Essence", [("Essence", None)]),
    ("delve", "Delve", [("Fossil", None), ("Resonator", None)]),
    ("legion", "Legion", [("Fragment", r"^Timeless ")]),
    ("breach", "Breach", [("Fragment", r"Breachstone|^Splinter of |^Blessing of "),
                          ("Currency", r"^Splinter of |^Blessing of ")]),
    ("eldritch", "Eldritch altars", [("Currency", r"Eldritch (Ember|Ichor)$|^Eldritch (Chaos|Exalted) Orb$|"
                                                  r"^Eldritch Orb of Annulment$")]),
    ("bestiary", "Bestiary", [("Beast", None)]),
    ("heist", "Heist", [("Currency", r"^Rogue's Marker$")]),
    ("necropolis", "Necropolis", [("AllflameEmber", None)]),
    ("settlers", "Kalguur (runegrafts)", [("Runegraft", None)]),
    ("ancestors", "Ancestors (tattoos)", [("Tattoo", None)]),
    ("bosses", "Boss fragments", [("Fragment", r"^Fragment of |Crest$|^The Maven's Writ$|^Reality Fragment$|"
                                               r"^(Echo|Memory) of |^(Cosmic|Decaying|Blazing|Awakening|Devouring|"
                                               r"Synthesising|Reverent|Lonely|Traumatic) Fragment$")]),
)


def change_24h(series):
    if not series or len(series) < 2 or not series[-2]:
        return None
    return (series[-1] / series[-2] - 1) * 100


def change_7d(it):
    s = it.get("series")
    if s and len(s) >= 2 and s[0]:
        return (s[-1] / s[0] - 1) * 100
    return it.get("change")


def liquid(it):
    """Enough market behind the price that a move means something? Exchange prices carry poe.ninja's traded volume
    (in chaos), stash prices a listing count."""
    vol = it.get("volume")
    if vol is not None:
        return bool(it.get("chaos")) and vol / it["chaos"] >= MIN_TRADED
    n = it.get("listings")
    return n is None or n >= MIN_LISTINGS


def label(it):
    """Name plus what tells variants apart (gem level / quality, links, corrupted, map tier)."""
    bits = []
    if it.get("gem_level"):
        bits.append(f"{it['gem_level']}/{it.get('gem_quality') or 0}")
    if it.get("links"):
        bits.append(f"{it['links']}L")
    if it.get("tier"):
        bits.append(f"T{it['tier']}")
    if it.get("corrupted"):
        bits.append("corr.")
    return it["name"] + (f"  ({', '.join(bits)})" if bits else "")


def movers(lists, period="24h", direction="up", min_chaos=5.0, types=None, limit=150):
    """Biggest risers (direction 'up') or fallers ('down') -> [{"item", "type", "change"}], biggest move first.
    Items with too few listings (one sale moves them) and items below min_chaos are left out."""
    out = []
    for typ, items in lists.items():
        if types and typ not in types:
            continue
        for it in items or ():
            if (it.get("chaos") or 0) < min_chaos:
                continue
            if not liquid(it):
                continue
            ch = change_24h(it.get("series")) if period == "24h" else change_7d(it)
            if ch is None or (ch <= 0 if direction == "up" else ch >= 0):
                continue
            out.append({"item": it, "type": typ, "change": ch})
    out.sort(key=lambda r: -abs(r["change"]))
    return out[:limit]


def _members(lists, rules):
    seen, out = set(), []
    for typ, rx in rules:
        pat = re.compile(rx) if rx else None
        for it in lists.get(typ) or ():
            if pat and not pat.search(it["name"]):
                continue
            k = label(it)                       # the same item listed in two categories counts once
            if k not in seen:
                seen.add(k)
                out.append(dict(it, _type=typ))
    return out


def _index_series(items):
    """Price-weighted average of each item's series scaled to today = 100 -> how the basket moved over 7 days."""
    full = [it for it in items if it.get("series") and len(it["series"]) >= 2 and it["series"][-1]]
    if not full:
        return None
    n = min(len(it["series"]) for it in full)
    tot = sum(it["chaos"] for it in full) or 1.0
    return [sum(it["chaos"] * it["series"][-n + i] / it["series"][-1] for it in full) / tot * 100 for i in range(n)]


def mechanics(lists, min_chaos=0.01, sort="7d"):
    """-> [{"key", "label", "items" (most valuable first), "n", "top_value", "change_24h", "change_7d", "series"}].
    sort: '7d' / '24h' (rising first) or 'value' (sum of its five most valuable drops)."""
    out = []
    for k, lbl, rules in MECHANICS:
        items = [it for it in _members(lists, rules) if (it.get("chaos") or 0) >= min_chaos]
        if not items:
            continue
        items.sort(key=lambda i: -i["chaos"])
        series = _index_series(items)                   # the 24h / 7d figures are read off the same index the
        out.append({"key": k, "label": lbl, "items": items, "n": len(items),     # graph draws, so they agree
                    "top_value": sum(i["chaos"] for i in items[:5]),
                    "change_24h": change_24h(series),
                    "change_7d": change_7d({"series": series}) if series else None,
                    "series": series})
    keyf = {"value": lambda m: -m["top_value"],
            "24h": lambda m: -(m["change_24h"] if m["change_24h"] is not None else -1e9),
            "7d": lambda m: -(m["change_7d"] if m["change_7d"] is not None else -1e9)}[sort]
    out.sort(key=keyf)
    return out
