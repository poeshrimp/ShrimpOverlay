"""Map rolling regex: pick the map modifiers you want and the ones you will not run, get the string to paste into the
stash / map device search box.

The game's search is case-insensitive regex over the whole item text; a quoted term is one condition, terms are ANDed,
'!' negates a term and '|' is OR inside one. Each distinct map modifier line (all tiers share one wording; tier 17 mods combine
several lines) gets the shortest fragment of its text that appears in no other map modifier line and no other line a
map shows (name, properties, description) - computed by `shortest_token` when the data file is built (tools/build_map_mods.py) and checked by tests.
The modifier texts are game facts (from the RePoE game-data export); nothing here comes from other regex tools.
"""
from __future__ import annotations

import json
import os
import re
import sys

MAX_LEN = 250                     # the game's search box limit
ALLOWED = re.compile(r"^[a-z' ]+$")

# other lines a map's text contains - a token must not hit these either
NOISE = ("Rarity: Rare", "Rarity: Magic", "Rarity: Normal", "Rarity: Unique", "Item Class: Maps", "Map Tier:",
         "Item Quantity:", "Item Rarity:", "Monster Pack Size:", "Quality:", "More Scarabs:", "More Currency:",
         "More Maps:", "More Divination Cards:", "Item Level:", "Corrupted", "Unidentified",
         "Area is influenced by the Originator's Memories", "Area is influenced by the Shaper",
         "Area is influenced by the Elder", "Area is haunted by Maven", "(augmented)",
         "Travel to this Map by using it in a personal Map Device. Maps can only be used once.",
         "Can be used in a personal Map Device.",
         # implicits a rolled map can carry whose wording RePoE leaves to the stat translations
         "#% increased Quantity of Items found in this Area", "#% increased Rarity of Items found in this Area",
         "#% increased Pack size", "#% increased Explicit Modifier magnitudes", "Players in Area are #% Delirious",
         "Area is infested with Fungal Growths", "Natural inhabitants of this area have been removed",
         "Map contains Al-Hezmin's Citadel", "Map contains Baran's Citadel", "Map contains Drox's Citadel",
         "Map contains Veritania's Citadel", "Map is occupied by The Enslaver", "Map is occupied by The Eradicator",
         "Map is occupied by The Constrictor", "Map is occupied by The Purifier")


def template(line):
    """'Monsters reflect 18% of Physical Damage' -> 'Monsters reflect #% of Physical Damage'."""
    t = re.sub(r"[+-]?\(?[+-]?[\d.]+(?:-[+-]?[\d.]+)?\)?", "#", line)
    return re.sub(r"[+-]#", "#", t).strip()


def _candidates(text):
    low = text.lower()
    n = len(low)
    for size in range(3, 24):                     # 2-letter tokens hit too much unknown map text
        seen = set()
        for i in range(n - size + 1):
            tok = low[i:i + size]
            if tok in seen or tok[0] == " " or tok[-1] == " " or not ALLOWED.match(tok):
                continue
            seen.add(tok)
            yield tok


def shortest_token(own_lines, other_lines):
    """Shortest fragment of own_lines (any of them) found in none of other_lines; None if there is none."""
    others = [o.lower() for o in other_lines]
    best = None
    for line in own_lines:
        for tok in _candidates(line):
            if best is not None and len(tok) > len(best):
                break
            if not any(tok in o for o in others):
                if best is None or len(tok) < len(best) or (len(tok) == len(best) and tok < best):
                    best = tok
                break
    return best


def _matches(token, line):
    return re.search(token if ".*" in token else re.escape(token), line.lower()) is not None


def pair_token(own_line, other_lines, max_part=6):
    """Fallback when no single fragment is unique: 'a.*b' with a before b in own_line, shortest first."""
    low = own_line.lower()
    others = [o.lower() for o in other_lines]
    parts = []
    for size in range(3, max_part + 1):
        for i in range(len(low) - size + 1):
            tok = low[i:i + size]
            if tok[0] != " " and tok[-1] != " " and ALLOWED.match(tok):
                parts.append((i, tok))
    best = None
    for i, a in parts:
        for j, b in parts:
            if j < i + len(a):
                continue
            cand = f"{a}.*{b}"
            if best is not None and len(cand) >= len(best):
                continue
            rx = re.compile(re.escape(a) + ".*" + re.escape(b))
            if not any(rx.search(o) for o in others):
                best = cand
    return best


def at_least(n):
    """Regex for a whole number >= n (0..999): at_least(75) -> '(7[5-9]|[89]\\d|\\d{3})'."""
    n = max(0, int(n))
    if n >= 1000:
        return r"\d{4}"
    parts = []
    s = str(n)
    if len(s) == 1:
        parts.append(f"[{n}-9]" if n < 9 else "9")
        parts += [r"[1-9]\d", r"\d{3}"]
    elif len(s) == 2:
        t, u = int(s[0]), int(s[1])
        parts.append(f"{t}[{u}-9]" if u else f"{t}\\d")
        if t < 9:
            parts.append(f"[{t + 1}-9]\\d" if t + 1 < 9 else "9\\d")
        parts.append(r"\d{3}")
    else:
        h, t, u = int(s[0]), int(s[1]), int(s[2])
        parts.append(f"{h}{t}[{u}-9]" if u else f"{h}{t}\\d")
        if t < 9:
            parts.append(f"{h}[{t + 1}-9]\\d" if t + 1 < 9 else f"{h}9\\d")
        if h < 9:
            parts.append(f"[{h + 1}-9]\\d\\d" if h + 1 < 9 else "9\\d\\d")
    if n == 0:
        return r"\d+"
    return "(" + "|".join(parts) + ")"


def at_most(n):
    r"""Regex for a whole number 0..n (0..999), meant right after a fixed anchor: at_most(34) -> '(\d|[12]\d|3[0-4])'."""
    n = max(0, min(999, int(n)))
    s = str(n)
    if len(s) == 1:
        return f"[0-{n}]" if n else "0"
    parts = [r"\d"]
    if len(s) == 2:
        t, u = int(s[0]), int(s[1])
        if t > 1:
            parts.append(rf"[1-{t - 1}]\d" if t > 2 else r"1\d")
        parts.append(f"{t}[0-{u}]" if u else f"{t}0")
    else:
        h, t, u = int(s[0]), int(s[1]), int(s[2])
        parts.append(r"[1-9]\d")
        if h > 1:
            parts.append(rf"[1-{h - 1}]\d\d" if h > 2 else r"1\d\d")
        if t:
            parts.append(rf"{h}[0-{t - 1}]\d" if t > 1 else rf"{h}0\d")
        parts.append(f"{h}{t}[0-{u}]" if u else f"{h}{t}0")
    return "(" + "|".join(parts) + ")"


# property thresholds: label, the fragment that starts the property line, how the value is written
PROPERTIES = (("quantity", "Item Quantity", "m q"), ("rarity", "Item Rarity", "m r"), ("pack", "Monster Pack Size", "ze:"))
# "Players in Area are 34% Delirious": a Delirium Orb rolls the share (5-50% per orb in 3.30), so a range is useful
DELIRIOUS = (("deli_min", "Delirious ≥"), ("deli_max", "≤"))
MIN_KEYS = tuple(p[0] for p in PROPERTIES) + tuple(d[0] for d in DELIRIOUS)


def build(families, avoid=(), want=(), want_all=False, mins=None):
    """families: {id: {"token": ...}}; avoid / want: family ids; mins: {"quantity": 80, ...}.
    -> (regex, problems) where problems lists anything the string cannot express."""
    problems = []
    terms = []
    bad = [families[i]["token"] for i in avoid if i in families]
    if bad:
        terms.append('"!' + "|".join(bad) + '"')
    good = [families[i]["token"] for i in want if i in families]
    if good:
        if want_all:
            terms += [f'"{t}"' for t in good]
        else:
            terms.append('"' + "|".join(good) + '"')
    for key, _label, frag in PROPERTIES:
        v = (mins or {}).get(key)
        if v:
            terms.append(f'"{frag}.*{at_least(v)}%"')
    lo, hi = (mins or {}).get("deli_min"), (mins or {}).get("deli_max")
    if lo:
        terms.append(f'"are {at_least(lo)}% d"')
    if hi:
        terms.append(f'"are {at_most(hi)}% d"')
    if lo and hi and lo > hi:
        problems.append(f"Delirious {lo}% - {hi}%: the minimum is above the maximum")
    out = " ".join(terms)
    if len(out) > MAX_LEN:
        problems.append(f"{len(out)} characters - the game takes {MAX_LEN}; drop a few modifiers")
    return out, problems


def data_path():
    base = getattr(sys, "_MEIPASS", None) or os.path.join(os.path.dirname(__file__), "..")
    return os.path.join(base, "assets", "data", "map_mods.json")


_DATA = None


def families(path=None):
    """{id: {"id", "text", "kind", "t17", "token"}} - one per modifier line - from the bundled data file (cached)."""
    global _DATA
    if _DATA is None or path:
        try:
            with open(path or data_path(), encoding="utf-8") as f:
                rows = json.load(f).get("families", [])
        except (OSError, ValueError):
            rows = []
        data = {r["id"]: r for r in rows if r.get("token")}
        if path:
            return data
        _DATA = data
    return _DATA


STATES = ("", "avoid", "want")                 # a click cycles a modifier through these


class Selection:
    """What the user picked in the Regex tab: modifier id -> "avoid" / "want", any-or-all, property minimums.
    `to_cfg` / `from_cfg` keep it (and named presets) in the config as plain JSON."""

    def __init__(self, fams=None):
        self.fams = fams if fams is not None else families()
        self.marks = {}
        self.want_all = False
        self.mins = {}

    def cycle(self, fid):
        nxt = STATES[(STATES.index(self.marks.get(fid, "")) + 1) % len(STATES)]
        if nxt:
            self.marks[fid] = nxt
        else:
            self.marks.pop(fid, None)
        return nxt

    def set_min(self, key, value):
        try:
            v = int(str(value).strip().rstrip("%") or 0)
        except ValueError:
            v = 0
        if v > 0:
            self.mins[key] = v
        else:
            self.mins.pop(key, None)

    def ids(self, state):
        return sorted(i for i, s in self.marks.items() if s == state and i in self.fams)

    def regex(self):
        return build(self.fams, self.ids("avoid"), self.ids("want"), self.want_all, self.mins)

    def clear(self):
        self.marks, self.mins = {}, {}

    def to_cfg(self):
        return {"avoid": self.ids("avoid"), "want": self.ids("want"), "want_all": self.want_all, "mins": dict(self.mins)}

    def from_cfg(self, d):
        d = d or {}
        self.marks = {i: "avoid" for i in d.get("avoid", ()) if i in self.fams}
        self.marks.update({i: "want" for i in d.get("want", ()) if i in self.fams})
        self.want_all = bool(d.get("want_all"))
        self.mins = {k: int(v) for k, v in (d.get("mins") or {}).items() if k in MIN_KEYS
                     and str(v).isdigit() and int(v) > 0}
        return self


def search(fams, query):
    """Families whose text contains every word of query, in data order."""
    words = query.lower().split()
    return [f for f in fams.values() if all(w in f["text"].lower() for w in words)]
