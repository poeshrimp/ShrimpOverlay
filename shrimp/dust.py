"""Thaumaturgic Dust from disenchanting uniques (Faustus, Kingsmarch): which uniques give the most dust for their price.

The base values are game facts (the game's VillageUniqueDisenchantValues table), kept in assets/data/dust_values.json.
  dust = base x 125 x (20 - (84 - item level clamped to 65..84)) x (100 + 2 x quality + 50 x influences) / 100
so item level 84+ gives the full 20 steps. Prices and inventory sizes come from poe.watch (the Items tab's data).
"""
from __future__ import annotations

import json
import os
import sys

_TABLE = None


def table_path():
    base = getattr(sys, "_MEIPASS", None) or os.path.join(os.path.dirname(__file__), "..")
    return os.path.join(base, "assets", "data", "dust_values.json")


def table(path=None):
    """{unique name: base value}."""
    global _TABLE
    if _TABLE is None or path:
        try:
            with open(path or table_path(), encoding="utf-8") as f:
                vals = json.load(f).get("values", {})
        except (OSError, ValueError):
            vals = {}
        if path:
            return vals
        _TABLE = vals
    return _TABLE


def dust(base, ilvl=84, quality=0, influences=0):
    lvl = min(max(int(ilvl or 84), 65), 84)
    return round(base * 125 * (20 - (84 - lvl)) * (100 + 2 * (quality or 0) + 50 * (influences or 0)) / 100)


def base_value(name, values=None):
    """Base value for a unique's name; Foulborn copies disenchant like the normal unique."""
    values = table() if values is None else values
    if name in values:
        return values[name]
    for pre in ("Foulborn ", "Imbued "):
        if name.startswith(pre) and name[len(pre):] in values:
            return values[name[len(pre):]]
    return None


def rows(records, values=None, cats=None, max_chaos=None, query="", sort="per_chaos"):
    """Join poe.watch plain uniques (one per unique, cheapest variant) with the dust table.
    -> [{"rec", "name", "chaos", "dust", "per_chaos", "slots", "per_slot"}]
    sort: 'per_chaos' (dust per chaos), 'per_slot' (dust per chaos per inventory slot) or 'dust'."""
    values = table() if values is None else values
    q = (query or "").lower()
    out = []
    for r in records:
        b = base_value(r["unique"], values)
        if b is None or (cats and r["cat"] not in cats) or (q and q not in r["unique"].lower()):
            continue
        chaos = max(r["chaos"], 1.0)                   # nothing sells below a chaos; keeps the ratios sane
        if max_chaos is not None and r["chaos"] > max_chaos:
            continue
        d = dust(b)
        slots = max(int(r.get("width") or 1) * int(r.get("height") or 1), 1)
        out.append({"rec": r, "name": r["unique"], "chaos": r["chaos"], "dust": d, "per_chaos": d / chaos,
                    "slots": slots, "per_slot": d / chaos / slots})
    key = {"per_chaos": "per_chaos", "per_slot": "per_slot", "dust": "dust"}.get(sort, "per_chaos")
    out.sort(key=lambda x: -x[key])
    return out


INFLUENCES = ("shaper", "elder", "crusader", "redeemer", "hunter", "warlord")


def for_item(parsed, values=None):
    """Dust a price-checked unique gives, from its own item level, quality and influences; None for anything else
    or a unique the table does not know."""
    if (parsed.get("rarity") or "").lower() != "unique" or not parsed.get("name"):
        return None
    b = base_value(parsed["name"], values)
    if b is None:
        return None
    flags = parsed.get("flags") or ()
    return dust(b, parsed.get("item_level") or 84, parsed.get("quality") or 0, sum(1 for f in INFLUENCES if f in flags))
