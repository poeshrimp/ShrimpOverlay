"""Learns which filters you keep ticked, per kind of item, and starts ticking them for you (the "lightbulb").

Every price check that ends in a search is one observation - for each modifier row, was it ticked when you
searched? Observations are kept at several levels, from
general to specific:

    everything  >  rare Gloves  >  rare Gloves, armour/ES base  >  ... with Hunter influence
    (uniques: everything > that unique by name)

Each level's rate becomes the prior of the next (empirical-Bayes shrinkage), so one odd check does not flip anything, a
habit you show on gloves carries a little to boots, and the most specific level you have enough checks for decides.
Old habits fade (7-week half-life: builds and leagues change). A row whose default tick this changes gets
`learned=True`; the Price tab marks it with a small bulb, so a learned default is never silent.

Minimums too: how far below the item's own roll you set them when you search ("I always search 20% under",
"exact rolls on this unique"). Kept as a looseness - a fraction of the roll, or for a unique's ranged line a fraction of
its range - per level as above and per modifier, shrunk the same way toward the shipped 10%. A minimum this changes
gets `learned_min=True` (the same bulb).

Nothing leaves the PC: the counts live in %LOCALAPPDATA%\\ShrimpOverlay-POE1\\learning.json.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time

from .config import TMP, log
from .statmatch import norm_stat

PATH = os.path.join(TMP, "learning.json")
VERSION = 1
HALF_LIFE = 7 * 7 * 86400            # seconds
PRIOR_STRENGTH = 2.0
PRIOR_ON, PRIOR_OFF = 0.6, 0.4       # what the shipped default is worth, in "observations"
MODES = {                            # (checks of this kind needed, tick at >= rate, untick at <= rate)
    "normal": (2, 0.55, 0.45),
    "careful": (5, 0.70, 0.30),
}
TWO_HAND = {"Bows", "Staves", "Warstaves", "Two Hand Swords", "Two Hand Axes", "Two Hand Maces"}
CASTER = {"Wands", "Sceptres", "Staves", "Warstaves"}
WEAPONS = TWO_HAND | CASTER | {"Claws", "Daggers", "Rune Daggers", "One Hand Swords", "Thrusting One Hand Swords",
                               "One Hand Axes", "One Hand Maces", "Fishing Rods"}
INFLUENCES = ("shaper", "elder", "crusader", "redeemer", "hunter", "warlord", "exarch", "eater")


def row_key(row):
    """What a row is, independent of form (explicit / fractured / crafted ids differ, the habit is the same)."""
    if row.get("kind") == "pseudo":
        return "p:" + (row.get("id") or "")
    if row.get("kind") == "stat":
        return "s:" + norm_stat(row.get("text") or "")
    return None                       # weapon DPS / defences have their own defaults


DEFAULT_LOOSE = 0.10                 # shipped: 90% of a rare's roll, a unique's roll minus 10% of its range
MAX_LOOSE = {"v": 0.9, "r": 1.0}
COARSE_BELOW = 10                    # rolls under this are too coarse for the overall looseness
EXACT_BELOW = 0.025                  # a learned looseness under this is "exact"


def loose_key(row):
    if row.get("kind") == "equip":
        return "e:" + (row.get("equip") or row.get("text") or "")
    return row_key(row)


def _loose_kind(row):
    """("v" | "r", lo, hi) for a row whose minimum is a habit, else None. "r" = a unique's line with a real range
    (its minimum is a fraction of the range, the way unique minimums are made); a perfect roll is searched as is."""
    v, mn = row.get("value"), row.get("min_default")
    if v is None or v <= 0 or mn is None or row.get("max") is not None or row.get("fixed") or row.get("open_affix") \
            or row.get("kind") not in ("stat", "pseudo", "equip") or not loose_key(row):
        return None
    if mn >= v:
        return None                   # pinned to the roll by an item rule (cluster sockets, timeless seed, perfect roll)
    rng = row.get("range")
    if row.get("unique") and rng and rng[2] > rng[1]:
        return "r", rng[1], rng[2]
    return "v", 0.0, 0.0


def looseness(row):
    """(kind, fraction) of how far below the roll the row's current minimum is, or None."""
    k = _loose_kind(row)
    mn = row.get("min")
    if not k or mn is None:
        return None
    kind, lo, hi = k
    v = row["value"]
    frac = (v - mn) / (hi - lo) if kind == "r" else (v - mn) / v
    return kind, max(0.0, min(MAX_LOOSE[kind], frac))


def loose_min(row, kind, frac):
    """The minimum `frac` below the roll, rounded the way the shipped minimums are."""
    v = row["value"]
    if kind == "r":
        lo, hi = row["range"][1], row["range"][2]
        m = max(lo, v - frac * (hi - lo))
    else:
        m = v * (1 - frac)
    return float(math.floor(m)) if float(v).is_integer() else round(m, 2)


def context(state) -> list:
    """Level keys, general first."""
    p = state.get("parsed") or {}
    rarity = state.get("rarity") or ""
    cls = p.get("item_class") or state.get("category") or ""
    if rarity == "unique":
        return ["g", "u|" + (state.get("display_name") or "")]
    props = {k.lower() for k in (p.get("props") or {})}
    if cls in WEAPONS:
        axis = ("2h" if cls in TWO_HAND else "1h") + (":caster" if cls in CASTER else ":attack")
    elif p.get("is_armour"):
        axis = "/".join(a for a, k in (("str", "armour"), ("dex", "evasion rating"), ("int", "energy shield"))
                        if k in props) or "-"
    elif cls == "Jewels":
        base = (p.get("base") or "").lower()
        axis = "cluster" if "cluster" in base else ("abyss" if base.endswith("eye jewel") else "regular")
    else:
        axis = "-"
    infl = ",".join(i for i in INFLUENCES if i in (p.get("flags") or ())) or "-"
    k1 = f"{rarity}|{cls}"
    return ["g", k1, f"{k1}|{axis}", f"{k1}|{axis}|{infl}"]


def _decay(dt):
    return 0.5 ** (max(dt, 0) / HALF_LIFE)


class Learner:
    def __init__(self, path=PATH, now=time.time):
        self.path, self.now = path, now
        self.lock = threading.Lock()
        self.counters = {}            # level key -> row key -> [ticked weight, seen weight, last ts]
        self.pending = None           # (context, {row key: ticked}, {loose key: (kind, frac)}) of the check on screen
        self._load()

    # -- storage ------------------------------------------------------------------------------------------------
    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if data.get("v") == VERSION:
                self.counters = data.get("counters") or {}
                if not data.get("loose2"):           # minimums counted before 1.13.7 drifted looser: start them again
                    for bucket in self.counters.values():
                        for k in [k for k in bucket if k.startswith("m:")]:
                            del bucket[k]
        except FileNotFoundError:
            pass
        except Exception as exc:
            log.info("learning data unreadable, starting fresh: %s", exc)

    def save(self):
        tmp = self.path + ".tmp"
        try:
            with self.lock:
                blob = json.dumps({"v": VERSION, "loose2": True, "counters": self.counters}, separators=(",", ":"))
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(blob)
            os.replace(tmp, self.path)
        except Exception as exc:
            log.info("learning data not saved: %s", exc)

    def reset(self):
        with self.lock:
            self.counters, self.pending = {}, None
        self.save()

    # -- observing ----------------------------------------------------------------------------------------------------
    def observe(self, state):
        """A search ran with these ticks. Only the LAST search of a check counts (you refine, then you search)."""
        ticks, loose = {}, {}
        uniq = state.get("rarity") == "unique"
        for r in state.get("rows") or ():
            k = row_key(r)
            if k:
                ticks[k] = bool(r.get("enabled"))
            if r.get("enabled"):
                lo = looseness(dict(r, unique=uniq))
                if lo and r.get("min") == r.get("min_default"):
                    # left as offered: you kept the looseness it was made with, not the rounded-down result
                    # (counting that one made each search a little looser than the last: 19 -> 15 on a +24 roll)
                    lo = (lo[0], r.get("loose_frac", DEFAULT_LOOSE))
                if lo:
                    # a small roll ('4 Life per hit': minimum 3 or 2 = 25% or 50%) cannot say how loose you search
                    # in general; it still counts for that modifier alone
                    coarse = lo[0] == "v" and abs(r.get("value") or 0) < COARSE_BELOW
                    loose[loose_key(r)] = (*lo, coarse)
        if ticks or loose:
            self.pending = (context(state), ticks, loose)

    def commit(self):
        """Fold the pending check into the counts (called when the next check starts and at quit)."""
        pend, self.pending = self.pending, None
        if not pend:
            return False
        ctx, ticks, loose = pend if len(pend) == 3 else (*pend, {})
        obs = {k: (1.0 if on else 0.0) for k, on in ticks.items()}
        for kind in ("v", "r"):                           # per modifier, and the check's average as one observation
            fr = [rec[1] for rec in loose.values() if rec[0] == kind and not (rec[2:] and rec[2])]
            if fr:
                obs[f"m:{kind}:*"] = sum(fr) / len(fr)
        for lk, rec in loose.items():
            obs[f"m:{rec[0]}:{lk}"] = rec[1]
        now = self.now()
        with self.lock:
            for level in ctx:
                bucket = self.counters.setdefault(level, {})
                for k, x in obs.items():
                    on_w, seen_w, ts = bucket.get(k) or (0.0, 0.0, now)
                    f = _decay(now - ts)
                    bucket[k] = [on_w * f + x, seen_w * f + 1.0, now]
        return True

    # -- deciding -----------------------------------------------------------------------------------------------------
    def decide(self, ctx, key, default_on, mode="normal"):
        """True / False when the habit is clear enough for `mode`, else None (keep the shipped default)."""
        need, hi, lo = MODES.get(mode, MODES["normal"])
        now = self.now()
        rate = PRIOR_ON if default_on else PRIOR_OFF
        specific = 0.0
        with self.lock:
            for level in ctx:
                rec = (self.counters.get(level) or {}).get(key)
                if not rec:
                    continue
                f = _decay(now - rec[2])
                on_w, seen_w = rec[0] * f, rec[1] * f
                if seen_w <= 0:
                    continue
                rate = (PRIOR_STRENGTH * rate + on_w) / (PRIOR_STRENGTH + seen_w)
                if level != "g":
                    specific = max(specific, seen_w)
        if round(specific) < need:
            return None
        if rate >= hi:
            return True
        if rate <= lo:
            return False
        return None

    def decide_loose(self, ctx, lkey, kind, mode="normal"):
        """The looseness you use for this modifier on this kind of item, or None while there is too little to go on.
        General levels first (everything, then rare Gloves ...), then the same chain for this modifier alone."""
        need = MODES.get(mode, MODES["normal"])[0]
        now = self.now()
        mean, specific = DEFAULT_LOOSE, 0.0
        with self.lock:
            for key in (f"m:{kind}:*", f"m:{kind}:{lkey}"):
                for level in ctx:
                    rec = (self.counters.get(level) or {}).get(key)
                    if not rec:
                        continue
                    f = _decay(now - rec[2])
                    tot, w = rec[0] * f, rec[1] * f
                    if w <= 0:
                        continue
                    mean = (PRIOR_STRENGTH * mean + tot) / (PRIOR_STRENGTH + w)
                    if level != "g":
                        specific = max(specific, w)
        if round(specific) < need:
            return None
        if mean < EXACT_BELOW:
            return 0.0                                    # the shrinkage never quite reaches 0: you search exact rolls
        return max(0.0, min(MAX_LOOSE[kind], mean))

    def apply_minimums(self, state, mode="normal"):
        """Set each minimum the way you usually loosen this kind of item; changed rows get `learned_min=True`."""
        if mode not in MODES:
            return 0
        ctx = context(state)
        uniq = state.get("rarity") == "unique"
        changed = 0
        for r in state.get("rows") or ():
            k = _loose_kind(dict(r, unique=uniq))
            if not k:
                continue
            frac = self.decide_loose(ctx, loose_key(r), k[0], mode)
            if frac is None:
                continue
            m = loose_min(dict(r, unique=uniq), k[0], frac)
            r["loose_frac"] = frac
            if m != r.get("min_default"):
                r["min"] = r["min_default"] = m
                r["learned_min"] = True
                changed += 1
        return changed

    def apply(self, state, mode="normal"):
        """Tick / untick rows by habit; a row that changed gets `learned=True`. Returns how many changed."""
        if mode not in MODES:
            return 0
        ctx = context(state)
        changed = 0
        for r in state.get("rows") or ():
            k = row_key(r)
            if not k or r.get("folded"):
                continue
            want = self.decide(ctx, k, bool(r.get("enabled")), mode)
            if want is not None and want != bool(r.get("enabled")):
                r["enabled"], r["learned"] = want, True
                changed += 1
        return changed
