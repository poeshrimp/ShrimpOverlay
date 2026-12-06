"""RePoE game data, reduced to what the overlay uses.

The raw RePoE files are huge (mods.json is tens of MB). We download them once,
distil a ~1-2 MB compact file (cached), and delete nothing the user needs. Used to
(a) classify a matched mod as prefix / suffix and (b) show how close a roll is to
the best possible roll. The GGG trade-stat catalogue stays the authority for ids.
"""
from __future__ import annotations

import json
import os
import re
import tempfile

import requests

from .config import TMP, VERSION, APP_ID, CONTACT, log
from .statmatch import norm_stat

REPOE_BASE = "https://repoe-fork.github.io"
RAW_FILES = ("stat_translations.json", "mods.json", "base_items.json")
COMPACT = os.path.join(TMP, "repoe_compact.json")
COMPACT_VERSION = 4
_HTTP = requests.Session()
_HTTP.headers.update({"User-Agent": f"{APP_ID}/{VERSION} ({CONTACT})", "Accept": "application/json"})


def _download(filename: str):
    r = _HTTP.get(f"{REPOE_BASE}/{filename}", timeout=(10, 120))
    r.raise_for_status()
    if "text/html" in r.headers.get("Content-Type", "").lower() or not r.content:
        raise ValueError(f"RePoE returned non-JSON for {filename}")
    return r.json()


_MARKUP = re.compile(r"\[([^\]|]+)(?:\|([^\]]+))?\]")


def _negates(variant) -> bool:
    """Does this wording show the stat's value with the sign flipped ('6% reduced X' = -6 on 'increased X')?"""
    hs = (variant or {}).get("index_handlers") or []
    first = hs[0] if hs and isinstance(hs[0], list) else hs
    return any(h in ("negate", "negate_and_double") for h in first or () if isinstance(h, str))


def build_compact(raw: dict) -> dict:
    """norm_template -> [game stat ids]; stat id -> kinds + roll ranges; aliases: every in-game wording (also the
    negative ones: 'reduced', '-20% to amount of ...', lines that wrap) -> the trade site's stat for it."""
    tmpl = {}
    aliases = {}
    for entry in raw.get("stat_translations", []) or []:
        if not isinstance(entry, dict):
            continue
        ids = entry.get("ids") or []
        english = entry.get("English") or []
        if isinstance(english, dict):
            english = [english]
        trade = []
        for t in entry.get("trade_stats") or []:
            tid = (t or {}).get("id") or ""
            if "." in tid and tid.split(".", 1)[1] not in trade:
                trade.append(tid.split(".", 1)[1])            # 'explicit.stat_123' -> 'stat_123' (any group)
        for variant in english:
            s = (variant or {}).get("string") if isinstance(variant, dict) else None
            if not s or not ids:
                continue
            s = _MARKUP.sub(lambda m: m.group(2) or m.group(1), s)   # '[ElementalThorns|Elemental Thorns]' as shown
            n = norm_stat(re.sub(r"\{\d+(?::[^}]*)?\}", "#", s))
            if n:
                tmpl.setdefault(n, [])
                for sid in ids:
                    if sid not in tmpl[n]:
                        tmpl[n].append(sid)
                neg, multi = _negates(variant), "\n" in s
                aliases.setdefault(n, [])                     # [] = the game says it, the trade site has no stat
                for suf in trade:
                    rec = aliases.setdefault(n, [])
                    if not any(a[0] == suf for a in rec):
                        rec.append([suf, neg, multi])
    stats = {}
    mods = raw.get("mods", {})
    implicits = {}
    base_items = raw.get("base_items", {})
    if isinstance(base_items, dict) and isinstance(mods, dict):
        for b in base_items.values():
            if not isinstance(b, dict) or not b.get("name"):
                continue
            ids = []
            for mid in b.get("implicit_mods") or []:
                for st in (mods.get(mid) or {}).get("stats") or []:
                    if st.get("id"):
                        ids.append(st["id"])
            if ids:
                implicits[b["name"].lower()] = ids
    if isinstance(mods, dict):
        for mod in mods.values():
            if not isinstance(mod, dict):
                continue
            gen = str(mod.get("generation_type", "")).lower()
            if gen not in ("prefix", "suffix"):
                continue
            if str(mod.get("domain", "")).lower() not in ("item", "flask", "crafted", "abyss_jewel",
                                                           "affliction_jewel", "misc"):
                continue
            weights = mod.get("spawn_weights") or []
            if weights and not any((w or {}).get("weight", 0) > 0 for w in weights):
                continue
            for st in mod.get("stats") or []:
                sid = st.get("id")
                if not sid:
                    continue
                rec = stats.setdefault(sid, {"p": 0, "s": 0, "max": None, "r": []})
                rec["p" if gen == "prefix" else "s"] += 1
                mx, mn = st.get("max"), st.get("min")
                if isinstance(mx, (int, float)) and len(mod.get("stats") or []) == 1:
                    rec["max"] = mx if rec["max"] is None else max(rec["max"], mx)
                    if isinstance(mn, (int, float)):
                        pair = [mn, mx, mod.get("required_level") or 0, mod.get("name") or ""]
                        if not any(r[0] == mn and r[1] == mx for r in rec["r"]) and len(rec["r"]) < 60:
                            rec["r"].append(pair)
    return {"v": COMPACT_VERSION, "templates": tmpl, "stats": stats, "implicits": implicits, "aliases": aliases}


def _save(data):
    fd, tmp = tempfile.mkstemp(suffix=".tmp", dir=TMP)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"))
        os.replace(tmp, COMPACT)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def add_aliases(data: dict) -> dict:
    """A cache from before 1.13.6 has no 'aliases': add them from stat_translations alone (one 7 MB file, not
    the whole ~30 MB set again)."""
    if "aliases" in data:
        return data
    try:
        data["aliases"] = build_compact({"stat_translations": _download("stat_translations.json")})["aliases"]
        _save(data)
        log.info("RePoE game wordings added: %d", len(data["aliases"]))
    except Exception as exc:
        log.info("RePoE game wordings unavailable: %s", exc)
    return data


def load_game_data(force: bool = False) -> dict:
    if not force and os.path.exists(COMPACT):
        try:
            with open(COMPACT, encoding="utf-8") as f:
                data = json.load(f)
            if data.get("v") == COMPACT_VERSION:
                return add_aliases(data)
        except Exception:
            pass
    raw = {"stat_translations": _download("stat_translations.json"),
           "mods": _download("mods.json")}
    try:
        raw["base_items"] = _download("base_items.json")
    except Exception as exc:
        log.info("base_items unavailable (implicit hints reduced): %s", exc)
    data = build_compact(raw)
    _save(data)
    log.info("RePoE compact data built: %d templates, %d stats",
             len(data["templates"]), len(data["stats"]))
    return data


def enrich(match: dict, game: dict | None) -> dict:
    """Add 'affix' ('prefix'/'suffix'/None) and 'roll_pct' to a matched mod."""
    out = {"affix": None, "roll_pct": None}
    if not game:
        return out
    ids = game.get("templates", {}).get(match.get("norm", ""), [])
    kinds = {"prefix": 0, "suffix": 0}
    best_max = None
    for sid in ids:
        rec = game.get("stats", {}).get(sid)
        if not rec:
            continue
        kinds["prefix"] += rec["p"]
        kinds["suffix"] += rec["s"]
        if rec.get("max") is not None and len(ids) == 1:
            best_max = rec["max"]
    if kinds["prefix"] and not kinds["suffix"]:
        out["affix"] = "prefix"
    elif kinds["suffix"] and not kinds["prefix"]:
        out["affix"] = "suffix"
    t = tier_for(game, match.get("norm", ""), match.get("value"))
    if t:
        out["tier_text"] = (f'"{t[0]}" ' if t[0] else "") + f"{t[1]:g}\u2013{t[2]:g}"
    v = match.get("value")
    if best_max and v is not None and best_max > 0 and 0 < v <= best_max * 1.05:
        out["roll_pct"] = round(min(1.0, v / best_max) * 100)
    return out


def _inverse(game):
    inv = game.get("_inv")
    if inv is None:
        inv = {}
        for norm, ids in game.get("templates", {}).items():
            for sid in ids:
                inv.setdefault(sid, norm)
        game["_inv"] = inv
    return inv


def implicit_norms(game, base_type) -> set:
    """Normalised stat texts of the implicit(s) a base type always has."""
    if not game or not base_type:
        return set()
    inv = _inverse(game)
    return {inv[s] for s in game.get("implicits", {}).get((base_type or "").lower(), []) if s in inv}


def max_roll(game, norm):
    """Highest roll any prefix/suffix of this stat can have (None if unknown/ambiguous)."""
    if not game:
        return None
    ids = game.get("templates", {}).get(norm, [])
    if len(ids) != 1:
        return None
    return (game.get("stats", {}).get(ids[0]) or {}).get("max")


def ranges_for(game, norm):
    """[(lo, hi, required_level, mod_name)] of every roll tier of a single-stat modifier."""
    if not game:
        return []
    ids = game.get("templates", {}).get(norm, [])
    if len(ids) != 1:
        return []
    return [tuple(r) for r in (game.get("stats", {}).get(ids[0]) or {}).get("r", [])]


def value_range(game, norm):
    """(lowest, highest) roll any tier allows, or None when unknown."""
    rs = ranges_for(game, norm)
    if not rs:
        return None
    return min(r[0] for r in rs), max(r[1] for r in rs)


def tier_for(game, norm, value):
    """('name', lo, hi) of the roll tier containing `value` (tier names are base-independent
    in the data, so no tier NUMBER is claimed - Alt in-game shows the exact one)."""
    if value is None:
        return None
    hits = [r for r in ranges_for(game, norm) if r[0] - 1e-9 <= value <= r[1] + 1e-9]
    if not hits:
        return None
    hit = max(hits, key=lambda r: r[2])               # highest required level that fits
    return hit[3], hit[0], hit[1]


def compact_ready() -> bool:
    try:
        with open(COMPACT, encoding="utf-8") as f:
            return json.load(f).get("v") == COMPACT_VERSION
    except Exception:
        return False


def build_in_subprocess(timeout: int = 600):
    """Build the compact cache in its own low-priority process (own GIL, own memory)."""
    import subprocess
    import sys
    if getattr(sys, "frozen", False):               # packaged exe: no `-m` available, do it in-process
        load_game_data()
        return
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    flags = 0
    if sys.platform == "win32":
        flags = 0x00004000 | 0x08000000                # BELOW_NORMAL_PRIORITY | CREATE_NO_WINDOW
    p = subprocess.Popen([sys.executable, "-m", "shrimp.prep"], cwd=root, creationflags=flags,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p.wait(timeout=timeout)
