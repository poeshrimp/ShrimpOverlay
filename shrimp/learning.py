"""Learns which filters you keep ticked, per kind of item, and starts ticking them for you (the "lightbulb").

The idea follows Scalpel's adaptive defaults (src/main/learning): every price check that ends in a search is one
observation - for each modifier row, was it ticked when you searched? Observations are kept at several levels, from
general to specific:

    everything  >  rare Gloves  >  rare Gloves, armour/ES base  >  ... with Hunter influence
    (uniques: everything > that unique by name)

Each level's rate becomes the prior of the next (empirical-Bayes shrinkage), so one odd check does not flip anything, a
habit you show on gloves carries a little to boots, and the most specific level you have enough checks for decides.
Old habits fade (7-week half-life: builds and leagues change). A row whose default tick this changes gets
`learned=True`; the Price tab marks it with a small bulb, so a learned default is never silent.

Nothing leaves the PC: the counts live in %LOCALAPPDATA%\\ShrimpOverlay-POE1\\learning.json.
"""
from __future__ import annotations

import json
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
        self.pending = None           # (context, {row key: ticked}) of the check on screen, committed later
        self._load()

    # -- storage ------------------------------------------------------------------------------------------------
    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if data.get("v") == VERSION:
                self.counters = data.get("counters") or {}
        except FileNotFoundError:
            pass
        except Exception as exc:
            log.info("learning data unreadable, starting fresh: %s", exc)

    def save(self):
        tmp = self.path + ".tmp"
        try:
            with self.lock:
                blob = json.dumps({"v": VERSION, "counters": self.counters}, separators=(",", ":"))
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
        ticks = {}
        for r in state.get("rows") or ():
            k = row_key(r)
            if k:
                ticks[k] = bool(r.get("enabled"))
        if ticks:
            self.pending = (context(state), ticks)

    def commit(self):
        """Fold the pending check into the counts (called when the next check starts and at quit)."""
        pend, self.pending = self.pending, None
        if not pend:
            return False
        ctx, ticks = pend
        now = self.now()
        with self.lock:
            for level in ctx:
                bucket = self.counters.setdefault(level, {})
                for k, on in ticks.items():
                    on_w, seen_w, ts = bucket.get(k) or (0.0, 0.0, now)
                    f = _decay(now - ts)
                    bucket[k] = [on_w * f + (1.0 if on else 0.0), seen_w * f + 1.0, now]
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
