"""Corruptions: which implicit a Vaal Orb can add to a unique, how likely each one is, and what corrupted copies with it
sell for.

Odds: the game's spawn weights from the RePoE export (assets/data/corruptions.json, tools/build_corruptions.py). For
a base, each corruption implicit's weight is the weight of the first tag in its list that the base has (the game's
rule); an implicit needs the item level it lists. The chance shown is the share of that weight among all implicits
the base can get - i.e. the odds *given* the Vaal Orb adds an implicit. How often a Vaal Orb adds one at all is not
published (vaal.py says so).

Prices: the corruption scan (engine.scan_corruptions -> watch.corruption_summary), matched by the implicit's text with
the numbers taken out. An implicit nobody lists has no price - it is shown as such, never guessed.
"""
from __future__ import annotations

import json
import os
import re
import sys

from .watch import _template

DEFAULT_ILVL = 84                   # most uniques drop at 84+; said in the panel when the item level is unknown
_DATA = None


def data_path():
    base = getattr(sys, "_MEIPASS", None) or os.path.join(os.path.dirname(__file__), "..")
    return os.path.join(base, "assets", "data", "corruptions.json")


def load(path=None):
    global _DATA
    if _DATA is None or path:
        try:
            with open(path or data_path(), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {"mods": [], "bases": {}}
        if path:
            return d
        _DATA = d
    return _DATA


def weight(mod, tags):
    tags = set(tags)
    for tag, w in mod["w"]:
        if tag in tags:
            return w
    return 0


def tidy(text):
    """'(25-20)% reduced ...' (the export writes falling ranges high-low) -> '(20-25)% reduced ...'."""
    def fix(m):
        a, b = float(m.group(1)), float(m.group(2))
        lo, hi = (a, b) if a <= b else (b, a)
        return f"({lo:g}-{hi:g})"
    return re.sub(r"\((-?[\d.]+)-(-?[\d.]+)\)", fix, text)


def outcomes(base, ilvl=None, data=None):
    """The implicits a Vaal Orb can add to `base` -> [{"text", "key", "weight", "chance", "tiers"}], likeliest first;
    tiers of one implicit (same text without numbers) are one row, their ranges joined. [] for an unknown base."""
    d = data or load()
    tags = d["bases"].get(base or "")
    if not tags:
        return []
    lvl = ilvl or DEFAULT_ILVL
    rows = {}
    for m in d["mods"]:
        w = weight(m, tags)
        if w <= 0 or m["level"] > lvl:
            continue
        key = _template(m["text"])
        r = rows.setdefault(key, {"key": key, "weight": 0, "texts": []})
        r["weight"] += w
        r["texts"].append(tidy(m["text"]))
    total = sum(r["weight"] for r in rows.values())
    out = []
    for r in rows.values():
        out.append({"key": r["key"], "text": " | ".join(dict.fromkeys(r["texts"])), "weight": r["weight"],
                    "chance": r["weight"] / total if total else 0, "tiers": len(r["texts"])})
    out.sort(key=lambda r: (-r["chance"], r["text"]))
    return out


def table(base, ilvl, rows, price_now=None, data=None):
    """Join the odds with a corruption scan. rows: watch.corruption_summary output.
    -> {"outcomes": [{... outcomes(), "n", "floor", "median", "vs"}], "value", "coverage", "best", "unmatched"}
    value = chance-weighted median price over the priced implicits (None when under half the odds are priced);
    coverage = the share of the odds that has a price; vs = median / price_now; unmatched = scanned implicits the
    game data does not list for this base (older versions, double corruptions ...)."""
    outs = outcomes(base, ilvl, data)
    by_key = {}
    for r in rows or ():
        if r.get("implicit") != "no new implicit":
            by_key.setdefault(r.get("key") or _template(r["implicit"]), r)
    priced_w = val = 0.0
    for o in outs:
        r = by_key.get(o["key"])
        o["n"] = r["n"] if r else 0
        o["floor"] = r["floor"] if r else None
        o["median"] = r["median"] if r else None
        o["vs"] = (o["median"] / price_now) if (r and price_now) else None
        if o["median"] is not None:
            priced_w += o["chance"]
            val += o["chance"] * o["median"]
    value = val / priced_w if priced_w >= 0.5 else None
    known = {o["key"] for o in outs}
    unmatched = [r for k, r in by_key.items() if k not in known]
    best = sorted((o for o in outs if o["median"] is not None), key=lambda o: -o["median"])[:3]
    return {"outcomes": outs, "value": value, "coverage": priced_w, "best": best, "unmatched": unmatched,
            "ilvl_known": bool(ilvl)}
