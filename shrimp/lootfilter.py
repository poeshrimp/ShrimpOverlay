"""Loot filter styles: how an item would look on the ground, so the Div card explorer can show cards the way your
filter shows them (white background + blue text = top tier in NeverSink / FilterBlade filters, ...).

Where the styles come from, best first:
  1. your own filter - the one the game has selected (production_Config.ini `item_filter`): a local .filter, or the
     copy the game saves in OnlineFilters whenever it loads an online (FilterBlade) filter - nothing to download;
  2. NeverSink's current filter from GitHub (the base FilterBlade builds every filter from; MIT licence);
  3. nothing: the caller falls back to tiers by price.

Only what is needed to style a single item by class + base type is evaluated: a block applies when all of its
conditions are Class / BaseType (and they match); blocks with other conditions (stack size, item level, ...) are
skipped, because a lone card in the explorer has none of those. First matching block wins, as in the game; `Continue`
blocks pass their style on to the next match.
"""
from __future__ import annotations

import os
import re
import threading
import time

import requests

from .config import APP_ID, CONTACT, TMP, VERSION, log

NEVERSINK = ("https://raw.githubusercontent.com/NeverSinkDev/NeverSink-Filter/master/"
             "NeverSink%27s%20filter%20-%201-REGULAR.filter")
NS_CACHE = os.path.join(TMP, "neversink.filter")
NS_MAX_AGE = 2 * 86400
STYLE_KEYS = {"SetTextColor": "text", "SetBackgroundColor": "bg", "SetBorderColor": "border", "SetFontSize": "size"}
DEFAULT_STYLE = {"text": (200, 200, 200), "bg": (0, 0, 0), "border": None, "size": 32}
_LOCK = threading.Lock()
_TOKEN = re.compile(r'"([^"]*)"|(\S+)')


# -- parsing (pure) ----------------------------------------------------------------------------------------------------
def _tokens(s):
    return [a if a or b == "" else b for a, b in ((m.group(1), m.group(2)) for m in _TOKEN.finditer(s))]


def parse(text):
    """-> [block]: {"show": bool, "conds": [(name, op, [values])], "style": {...}, "continue": bool, "tier": str,
    "type": str (NeverSink's $type->...), "lines": [the block's own lines, header first]}."""
    blocks, cur = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        body, _, comment = line.partition("#")
        toks = _tokens(body)
        if not toks:
            continue
        head = toks[0]
        if head in ("Show", "Hide", "Minimal"):
            m = re.search(r"\$tier->(\S+)", comment)
            ty = re.search(r"\$type->(\S+)", comment)
            cur = {"show": head != "Hide", "conds": [], "style": {}, "continue": False,
                   "tier": m.group(1) if m else "", "type": ty.group(1) if ty else "", "lines": [line]}
            blocks.append(cur)
            continue
        if cur is None:
            continue
        cur["lines"].append(line)
        if head in STYLE_KEYS:
            try:
                nums = [int(t) for t in toks[1:]]
            except ValueError:
                continue
            if head == "SetFontSize":
                if nums:
                    cur["style"]["size"] = nums[0]
            elif len(nums) >= 3:
                cur["style"][STYLE_KEYS[head]] = tuple(nums[:3])
        elif head == "Continue":
            cur["continue"] = True
        elif head[0].isupper() and not head.startswith(("Play", "Minimap", "Disable", "Enable", "Custom")):
            rest = toks[1:]
            op = "="
            if rest and rest[0] in ("==", "=", "!=", "!", "<", ">", "<=", ">="):
                op, rest = rest[0], rest[1:]
            elif rest and re.fullmatch(r"(==|!=|<=|>=|<|>|=)\d+", rest[0] or ""):
                op = re.match(r"[=!<>]+", rest[0]).group(0)
                rest = [rest[0][len(op):]] + rest[1:]
            cur["conds"].append((head, op, rest))
    return blocks


def _match_list(op, values, item):
    item_l = item.lower()
    if op == "==":
        return any(v.lower() == item_l for v in values)
    if op in ("!=", "!"):
        return not any(v.lower() in item_l for v in values)
    return any(v.lower() in item_l for v in values)       # "=" / bare: substring, as the game does


RARITY_RANK = {"normal": 0, "magic": 1, "rare": 2, "unique": 3}
NUMERIC = {"ItemLevel": "ilvl", "StackSize": "stack", "Quality": "quality", "LinkedSockets": "links",
           "Sockets": "sockets", "DropLevel": "drop_level", "AreaLevel": "area_level", "GemLevel": "gem_level",
           "MapTier": "map_tier"}
BOOLEAN = {"Corrupted": "corrupted", "Identified": "identified", "Mirrored": "mirrored", "Fractured": "fractured",
           "Synthesised": "synthesised", "Foulborn": "foulborn", "Mutated": "foulborn"}


def _cmp(op, a, b):
    return {"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b, "!=": a != b, "!": a != b}.get(op, a == b)


def judge(name, op, values, ctx):
    """Does condition (name, op, values) hold for the item in ctx? None = cannot tell (the item lacks that fact)."""
    if name == "Class":
        return _match_list(op, values, ctx.get("class") or "") if ctx.get("class") else None
    if name == "BaseType":
        return _match_list(op, values, ctx.get("base") or "") if ctx.get("base") else None
    if name == "Rarity":
        r = (ctx.get("rarity") or "").lower()
        if r not in RARITY_RANK:
            return None
        ranks = [RARITY_RANK[v.lower()] for v in values if v.lower() in RARITY_RANK]
        if not ranks:
            return None
        if op in ("=", "=="):
            return RARITY_RANK[r] in ranks
        return any(_cmp(op, RARITY_RANK[r], x) for x in ranks)
    if name in NUMERIC:
        v = ctx.get(NUMERIC[name])
        if v is None:
            return None
        try:
            nums = [int(x) for x in values]
        except ValueError:
            return None
        return any(_cmp(op if op not in ("=",) else "==", int(v), x) for x in nums) if nums else None
    if name in BOOLEAN:
        v = ctx.get(BOOLEAN[name])
        if v is None or not values:
            return None
        want = values[0].lower() == "true"
        return bool(v) == want if op not in ("!=", "!") else bool(v) != want
    return None


def match_block(b, ctx):
    """True when every condition of block b holds for ctx; a condition the item cannot be judged on fails it
    (a lone card in the explorer has no stack size, item level ...)."""
    for name, op, values in b["conds"]:
        if not judge(name, op, values, ctx):
            return False
    return True


def first_match(blocks, ctx):
    """-> (index, block) of the block that decides how the item looks (Continue blocks skipped), or (None, None)."""
    for i, b in enumerate(blocks):
        if not b["continue"] and match_block(b, ctx):
            return i, b
    return None, None


def style_for(blocks, item_class, base_type, **facts):
    """-> {"text", "bg", "border", "size", "hidden", "tier"} or None when no block styles this item.
    facts: more about the item when known (rarity, ilvl, stack, quality, corrupted, links ...)."""
    ctx = {"class": item_class, "base": base_type, **facts}
    acc = {}
    for b in blocks:
        if not match_block(b, ctx):
            continue
        merged = {**b["style"], **acc} if b["continue"] else {**DEFAULT_STYLE, **b["style"], **acc}
        if b["continue"]:
            acc = merged
            continue
        return {**DEFAULT_STYLE, **merged, "hidden": not b["show"], "tier": b["tier"]}
    return None


# -- price tiers (when no filter is available) -------------------------------------------------------------------------
PRICE_TIERS = (                    # (min chaos as a share of a divine or absolute, style) - NeverSink's card colours
    ("t1", lambda c, d: d and c >= 3 * d, {"text": (0, 0, 255), "bg": (255, 255, 255), "border": (0, 0, 255)}),
    ("t2", lambda c, d: d and c >= 0.5 * d, {"text": (255, 255, 255), "bg": (0, 20, 180), "border": (255, 255, 255)}),
    ("t3", lambda c, d: c >= 10, {"text": (0, 0, 0), "bg": (0, 220, 240), "border": (0, 0, 0)}),
    ("t4", lambda c, d: c >= 2, {"text": (0, 0, 0), "bg": (39, 141, 192), "border": (0, 0, 0)}),
    ("t5", lambda c, d: True, {"text": (39, 141, 192), "bg": (20, 20, 0), "border": (39, 141, 192)}),
)


def price_style(chaos, chaos_per_div):
    for tier, test, st in PRICE_TIERS:
        if test(chaos or 0, chaos_per_div or 0):
            return {**DEFAULT_STYLE, **st, "hidden": False, "tier": tier}
    return None


# -- finding the filter --------------------------------------------------------------------------------------------------
def game_dir():
    docs = None
    try:
        from . import winutil
        docs = winutil.documents_dir()
    except Exception:
        docs = None
    docs = docs or os.path.join(os.path.expanduser("~"), "Documents")
    return os.path.join(docs, "My Games", "Path of Exile")


def selected_filter_name(folder):
    try:
        with open(os.path.join(folder, "production_Config.ini"), encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("item_filter="):
                    return line.split("=", 1)[1].strip() or None
    except OSError:
        pass
    return None


def _online_files(folder):
    """Files the game wrote into OnlineFilters (it saves a copy of an online filter - FilterBlade etc. - whenever it
    loads one), newest first."""
    d = os.path.join(folder, "OnlineFilters")
    try:
        files = [os.path.join(d, f) for f in os.listdir(d)]
    except OSError:
        return []
    files = [f for f in files if os.path.isfile(f)]
    return sorted(files, key=lambda f: -os.path.getmtime(f))


def filter_name(path):
    """The name a filter gives itself ("#name:" in an online filter's first lines), else its file name."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for _, line in zip(range(15), f):
                if line.startswith("#name:"):
                    return line[6:].strip() or os.path.basename(path)
    except OSError:
        pass
    base = os.path.basename(path)
    return base[:-7] if base.lower().endswith(".filter") else base


def find_user_filter(folder=None, override="", redirect=True):
    """Path of the filter the game uses, or None. Like Scalpel: the game's selected filter (production_Config.ini) as a
    local file or as the copy the game keeps of an online filter; else the online filter the game saved last.
    redirect: an online filter you edited in the overlay is read from its local copy (filteredit)."""
    if override and os.path.isfile(override):
        return override
    p = _find_user_filter(folder)
    if redirect and p:
        from . import filteredit
        return filteredit.local_for(p) or p
    return p


def _find_user_filter(folder=None):
    folder = folder or game_dir()
    name = selected_filter_name(folder)
    online = _online_files(folder)
    if name:
        for d in (folder, os.path.join(folder, "OnlineFilters")):
            for cand in (name, name + ".filter"):
                p = os.path.join(d, cand)
                if os.path.isfile(p):
                    return p
        for p in online:                                   # the copy may be stored under its display name
            if filter_name(p).lower() == name.lower():
                return p
    return online[0] if online else None


def signature(override=""):
    """(path, modified time) of the user's filter - changes when the game downloads a new version."""
    p = find_user_filter(override=override)
    try:
        return (p, os.path.getmtime(p)) if p else (None, 0)
    except OSError:
        return (None, 0)


def _neversink(force=False, fetch=None, now=time.time):
    fresh = os.path.isfile(NS_CACHE) and now() - os.path.getmtime(NS_CACHE) < NS_MAX_AGE
    if fresh and not force:
        with open(NS_CACHE, encoding="utf-8", errors="replace") as f:
            return f.read()
    try:
        if fetch:
            text = fetch()
        else:
            r = requests.get(NEVERSINK, timeout=(8, 30), headers={"User-Agent": f"{APP_ID}/{VERSION} ({CONTACT})"})
            r.raise_for_status()
            text = r.text
        tmp = NS_CACHE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, NS_CACHE)
        return text
    except Exception as exc:
        log.info("NeverSink filter download failed: %s", exc)
        if os.path.isfile(NS_CACHE):
            with open(NS_CACHE, encoding="utf-8", errors="replace") as f:
                return f.read()
        return None


def load(override="", force=False):
    """-> (blocks or None, source label). Source: 'your filter: <name>' / 'NeverSink (FilterBlade default)' / ''."""
    with _LOCK:
        path = find_user_filter(override=override)
        if path:
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    blocks = parse(f.read())
                if blocks:
                    return blocks, "your filter: " + filter_name(path)
            except OSError as exc:
                log.info("loot filter unreadable: %s", exc)
        text = _neversink(force)
        if text:
            blocks = parse(text)
            if blocks:
                return blocks, "NeverSink filter (FilterBlade's default tiers)"
        return None, ""
