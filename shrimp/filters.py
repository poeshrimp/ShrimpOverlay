"""Turn parsed tooltip data into editable search filters.

A *filter row* is a dict: kind ('stat'|'equip'|'pseudo'), id/equip, text, value,
nums, enabled, min_default, section, variants, roll_pct ...
A *chip* is an item-level toggle (influence, fractured, iLvl, gem level, map tier).
"""
from __future__ import annotations

import math
import re

from . import pseudo
from .gamedata import enrich

CHIP_DEFS = {
    # key: (label, filters-group, trade filter id). Live ids from /api/trade/data/filters (checked December 2026).
    "exarch": ("Exarch", "misc_filters", "searing_item"),
    "eater": ("Eater", "misc_filters", "tangled_item"),
    "synthesised": ("Synthesised", "misc_filters", "synthesised_item"),
    "fractured": ("Fractured", "misc_filters", "fractured_item"),
    "foulborn": ("Foulborn", "misc_filters", "mutated"),
    "twice": ("Twice corrupted", "misc_filters", "twice_corrupted"),
    "blighted": ("Blighted", "map_filters", "map_blighted"),
    "uberblighted": ("Blight-ravaged", "map_filters", "map_uberblighted"),
}
# Shaper / Elder / Conqueror influence is no misc filter any more: the trade site has "Has X Influence" pseudo stats.
INFLUENCE_STATS = {k: f"pseudo.pseudo_has_{k}_influence"
                   for k in ("shaper", "elder", "crusader", "redeemer", "hunter", "warlord")}
AREA_BRACKETS = (68, 73, 78, 81, 83)                      # logbook / contract area levels that price differently


def area_bracket(level):
    return max((b for b in AREA_BRACKETS if b <= level), default=None) if level else None


def compute_equipment_filters(lines):
    """DPS / defence filters (weapon_filters / armour_filters). Values are normalised
    to 20% quality because the trade site's columns are quoted at max quality."""
    def rng(kw):
        for ln in lines:
            m = re.search(kw + r"\s*:?\s*(\d+(?:\.\d+)?)\s*[-\u2013]\s*(\d+(?:\.\d+)?)", ln, re.I)
            if m:
                return (float(m.group(1)) + float(m.group(2))) / 2.0
        return 0.0

    def num(kw):
        for ln in lines:
            m = re.search(kw + r"\s*:?\s*(\d+(?:\.\d+)?)", ln, re.I)
            if m:
                return float(m.group(1))
        return 0.0

    aps = num(r"attacks per second")
    phys = rng(r"physical damage")
    ele = rng(r"fire damage") + rng(r"cold damage") + rng(r"lightning damage")
    if ele == 0:
        for ln in lines:
            mel = re.search(r"elemental damage\s*:?\s*(.+)", ln, re.I)
            if mel:
                pairs = re.findall(r"(\d+(?:\.\d+)?)\s*[-\u2013]\s*(\d+(?:\.\d+)?)", mel.group(1))
                ele = sum((float(a) + float(b)) / 2 for a, b in pairs)
                break
    chaos = rng(r"chaos damage")
    ar = num(r"\barmou?r\s*(?=:)")
    ev = num(r"evasion rating\s*(?=:)")
    es = num(r"energy shield\s*(?=:)")

    q = 0.0
    for ln in lines:
        mq = re.search(r"qualit[yi]\s*:?\s*\+?(\d+)", ln, re.I)
        if mq:
            q = float(mq.group(1))
            break
    qf = (100 + 20) / (100 + q) if q < 20 else 1.0
    sfx = " (Q20)" if qf > 1.0001 else ""

    rows = []
    if aps > 0 and (phys or ele or chaos):
        dps = round((phys * qf + ele + chaos) * aps, 1)
        pdps = round(phys * qf * aps, 1)
        edps = round(ele * aps, 1)
        if dps > 0:
            rows.append(("dps", f"Total DPS{sfx}", dps, True))
        if pdps > 0:
            rows.append(("pdps", f"Physical DPS{sfx}", pdps, False))
        if edps > 0:
            rows.append(("edps", "Elemental DPS", edps, False))
    for eid, label, v in (("ar", "Armour", ar), ("ev", "Evasion", ev), ("es", "Energy Shield", es)):
        if v > 0:
            rows.append((eid, f"{label}{sfx}", round(v * qf, 1), True))
    return [{"kind": "equip", "equip": eid, "text": f"{label}: {v:g}", "value": v, "pseudo": False,
             "enabled": en, "min_default": round(v * 0.9, 2), "variants": {},
             "section": "Damage" if eid in ("dps", "pdps", "edps") else "Defenses",
             "sort": (-2, i)} for i, (eid, label, v, en) in enumerate(rows)]


# A modifier can exist in several forms with their own trade ids. A form that is at least as good as the one on the
# item also counts as a match: a fractured copy of an explicit mod (it can never be removed), an explicit copy of a
# crafted one (it does not use the crafting slot). Sent as a "count >= 1" group, the mod itself is still required.
OR_FORMS = {"Explicit": ("Explicit", "Fractured"), "Crafted": ("Crafted", "Explicit", "Fractured")}


def any_of(own_id, group, variants, twins=None, unique=False):
    """Trade ids a row accepts: its forms (explicit | fractured | crafted; none on uniques) plus its twins (another
    trade stat with the same text) in those forms. None when only its own id makes sense."""
    ids = None if unique else or_ids(group, variants)
    if not twins:
        return ids
    base = ids or [own_id]
    forms = {i.split(".", 1)[0] for i in base}
    extra = [t for ts in twins.values() for t in ts if t.split(".", 1)[0] in forms and t not in base]
    return base + extra if extra else ids


def or_ids(group, variants):
    """Trade ids to accept for a modifier of form `group`, or None when only its own id makes sense."""
    ids = [variants[g] for g in OR_FORMS.get(group, ()) if g in (variants or {})]
    return ids if len(ids) > 1 else None


# local mods already folded into the weapon DPS / crit / APS numbers
_WEAPON_LOCAL_RX = re.compile(
    r"adds # to # \w+ damage|# increased physical damage|# to critical (strike|hit) chance"
    r"|# increased attack speed|# increased critical strike chance", re.I)


UNIQUE_SLACK = 0.10      # unique minimum: the roll minus 10% of its range (a perfect roll stays exact)
TOP_TIERS = 2            # rares: explicit modifiers of tier 1-2 are searched for by default


def roll_range(rolls):
    """Clipboard ranges [(value, lo, hi)] -> (value, lo, hi) averaged over the rolled numbers (how the stat matcher
    reads 'Adds # to #'), or None."""
    rs = [r for r in rolls or () if r[2] > r[1]]
    if not rs:
        return None
    n = len(rs)
    return sum(r[0] for r in rs) / n, sum(r[1] for r in rs) / n, sum(r[2] for r in rs) / n


def roll_position(rolls):
    """Where the roll sits in the range its tier can roll: 0 = worst, 100 = perfect (None without ranges).
    For negative ranges ('-15 to -5') the larger number counts as the better roll, like the game's own ordering."""
    rr = roll_range(rolls)
    if not rr:
        return None
    v, lo, hi = rr
    return round(max(0.0, min(1.0, (v - lo) / (hi - lo))) * 100)


def unique_min(v, rolls):
    """Minimum for a unique's roll: within its own range, so a narrow range is not loosened past what can roll."""
    rr = roll_range(rolls)
    if not rr or v is None or v <= 0:
        return (math.floor(v * 0.9) if v > 0 else v) if v is not None else None
    _, lo, hi = rr
    if v >= hi:
        return v                                          # a perfect roll is worth more: search for perfect ones
    m = max(lo, v - UNIQUE_SLACK * (hi - lo))
    return math.floor(m) if float(v).is_integer() else round(m, 2)


EMPTY_AFFIX_IDS = {"prefix": "pseudo.pseudo_number_of_empty_prefix_mods",
                   "suffix": "pseudo.pseudo_number_of_empty_suffix_mods"}
EMPTY_AFFIX_TEXT = {"prefix": "Open prefix slots: #", "suffix": "Open suffix slots: #"}   # at least this many
_CRAFTABLE = ("weapons", "armour", "accessories", "jewels")


def max_affixes(item, parsed, rarity):
    """How many prefixes (= suffixes) the item can hold, or None when open slots mean nothing for it."""
    if item.get("unique") or item.get("category") not in _CRAFTABLE:
        return None
    if rarity == "magic":
        return 1
    if rarity != "rare":
        return None
    return 2 if "jewel" in (parsed.get("item_class") or "").lower() else 3


def empty_affix_rows(item, parsed, rarity, pseudo_lookup):
    """'# Empty Prefix / Suffix Modifiers' rows from the copied text's modifier headers (each names its prefix or
    suffix; crafted ones fill a slot too, as on the trade site). Room for a bench craft is worth money on a good
    base, so the rows are offered - unticked - when the item can still be changed (not corrupted / mirrored) and the
    trade site knows the stat."""
    cap = max_affixes(item, parsed, rarity)
    if cap is None or not parsed.get("advanced") or parsed.get("unidentified") \
            or {"corrupted", "mirrored"} & set(parsed.get("flags") or ()):
        return []
    known = {v[0] for v in (pseudo_lookup or {}).values()}
    used = parsed.get("affix_count") or {}
    rows = []
    for k, affix in enumerate(("prefix", "suffix")):
        n = cap - used.get(affix, 0)
        if n <= 0 or EMPTY_AFFIX_IDS[affix] not in known:
            continue
        rows.append({"kind": "pseudo", "id": EMPTY_AFFIX_IDS[affix], "text": EMPTY_AFFIX_TEXT[affix], "value": n,
                     "pseudo": True, "variants": {}, "enabled": False, "section": "Open affixes",
                     "min_default": n, "sort": (-0.5, k), "open_affix": True})
    return rows


def build_filters(item, matched, pseudo_lookup, equip=None, game=None, rarity=None, corrupted=False, parsed=None):
    """Editable filter rows grouped like in game; see module docstring.

    `pseudo_lookup`: pseudo.pseudo_index() of the trade-stat catalogue. Modifiers that a combined ("pseudo") total
    replaces stay listed (with their tier) but unticked and marked `folded`, so nothing is searched twice."""
    is_u = bool(item.get("unique"))
    rows = list(equip or [])
    if any(f.get("equip") in ("dps", "pdps", "edps") for f in rows):
        matched = [m for m in matched if not (m.get("local") and _WEAPON_LOCAL_RX.search(m["norm"]))]

    pseudo_rows, folded = pseudo.compute(matched, pseudo_lookup, unique=is_u, corrupted=corrupted)
    rows.extend(pseudo_rows)

    for i, m in enumerate(matched):
        grp = m.get("group", "Explicit")
        # a unique's lines are its own: RePoE's prefix / suffix tiers belong to other (craftable) modifiers
        info = enrich(m, game) if not is_u else {"affix": None, "roll_pct": None}
        if m.get("affix_shown"):
            info["affix"] = m["affix_shown"]
        if grp == "Implicit":
            section, rank = "Implicit", 0
        elif grp == "Enchant":
            section, rank = "Enchant", 1
        else:
            section, rank = {"prefix": ("Prefixes", 2), "suffix": ("Suffixes", 3)}.get(
                info["affix"], ("Modifiers", 4))
        v = m["value"]
        rolls = m.get("rolls") or []
        tier_pct = roll_position(rolls)
        if tier_pct is not None:
            info["roll_pct"] = tier_pct                   # the item's own range beats the estimate from RePoE
        # rares: 90% of the roll keeps comparable listings; uniques: within the roll's own range (see unique_min)
        mn = None
        if v is not None:
            mn = unique_min(v, rolls) if is_u else (math.floor(v * 0.9) if v > 0 else v)
        option = "|" in (m.get("id") or "")                # 'Allocates X', 'Added Small Passive Skills grant: X'
        if option:
            v = mn = None
        rows.append({
            "kind": "stat", "id": m["id"], "text": m["text"], "value": v, "pseudo": False,
            "nums": m.get("nums"), "approx": m.get("approx"), "variants": m.get("variants", {}),
            "group": grp, "roll_pct": info["roll_pct"], "local": m.get("local"),
            "note": m.get("note"), "suspect": bool(m.get("suspect")), "raw": m.get("raw"), "alias": m.get("alias"),
            # RePoE's guess at a tier only for explicit modifiers (implicits share text with unrelated mods)
            "tier_text": m.get("tier_shown") or (info.get("tier_text") if grp not in ("Implicit", "Enchant") else None),
            "tier": m.get("tier"),
            "roll_src": "tier" if tier_pct is not None else ("estimate" if info["roll_pct"] is not None else None),
            "range": roll_range(rolls),
            "enabled": bool(is_u and v is not None),
            "min_default": mn, "section": section, "sort": (rank, i), "folded": id(m) in folded,
            # uniques cannot be fractured or bench-crafted: the plain id finds the same items, and the trade site
            # allows only MAX_COUNT_GROUPS either-or groups per search when not logged in
            "twins": m.get("twins") or {},
            "any_of": any_of(m["id"], grp, m.get("variants", {}), m.get("twins"), is_u)})
    if parsed is not None:
        rows.extend(empty_affix_rows(item, parsed, rarity, pseudo_lookup))
    rows.sort(key=lambda f: f["sort"])

    if rarity == "magic":
        # a magic item has one or two mods and *they are* its value: search for all of them
        for f in rows:
            if f["kind"] in ("stat", "pseudo") and not f.get("folded") and not f.get("open_affix"):
                f["enabled"] = True
    elif not is_u and _tick_top_tiers(rows, matched, folded):
        pass                                              # the item's tiers are known: T1-T2 modifiers are ticked
    elif not is_u and not any(f["enabled"] for f in rows):
        # strongest-looking mods first: by roll percentile when known, else tooltip order
        mods = [f for f in rows if f["kind"] == "stat" and f["value"] is not None and not f.get("folded")]
        mods.sort(key=lambda f: -(f["roll_pct"] or 0))
        for f in mods[:2]:
            f["enabled"] = True
    elif not is_u:
        # also switch on clearly top-tier rolls (>=85% of max) when RePoE knows them
        for f in rows:
            if f["kind"] == "stat" and (f.get("roll_pct") or 0) >= 85 and not f.get("folded"):
                f["enabled"] = True
    if not is_u:
        # a modifier without a number ("Immunity to Freeze", "Cannot be Stunned") is either there or not - there is
        # nothing to loosen, so it is searched for by default
        for f in rows:
            if f["kind"] == "stat" and f["value"] is None and f.get("group") != "Implicit":
                f["enabled"] = True
    for f in rows:
        f.pop("_src", None)
    return rows


def _is_top(m):
    return bool(m.get("tier")) and m["tier"] <= TOP_TIERS and m.get("group", "Explicit") in ("Explicit", "Fractured")


def _tick_top_tiers(rows, matched, folded):
    """Rares with tiers in the item text: tick the tier 1-2 explicit / fractured modifiers; one that is folded into a
    combined total ticks that total instead. False when none is tier 1-2 (or no tier is known): the older rules apply."""
    top = [f for f in rows if f["kind"] == "stat" and _is_top(f) and not f.get("folded")]
    for f in top:
        f["enabled"] = True
    top_folded = {id(m) for m in matched if _is_top(m) and id(m) in folded}
    totals = [f for f in rows if f["kind"] == "pseudo" and f.get("_src", set()) & top_folded]
    for f in totals:
        f["enabled"] = True
    return bool(top or totals)


def item_rules(rows, item, parsed, rarity):
    """What decides the price of this kind of item, on top of the general defaults above."""
    name = item.get("name") or ""
    base = item.get("type") or parsed.get("base") or ""
    cls = (parsed.get("item_class") or "").lower()
    is_u = bool(item.get("unique"))
    stats = [r for r in rows if r["kind"] == "stat"]
    if is_u:
        for r in rows:
            if r["kind"] in ("equip", "pseudo"):
                r["enabled"] = False                      # a unique is compared line by line, not by totals
            elif r["kind"] == "stat" and r.get("folded") and r.get("value") is not None:
                r["folded"], r["enabled"] = False, True
        if parsed.get("advanced"):
            for r in stats:                               # a line without a range is the same on every copy
                if r.get("value") is not None and not r.get("range") and r.get("group") != "Enchant":
                    r["enabled"], r["fixed"] = False, True
    elif rarity == "normal" and item.get("category") in ("weapons", "armour", "accessories", "jewels"):
        for r in rows:                                    # a white base: the base itself, its links and ilvl
            r["enabled"] = False
    if any(r["kind"] == "equip" and r.get("equip") in ("dps", "pdps", "edps") for r in rows):
        for r in stats:                                   # the weapon's own damage lines are inside its DPS
            if r.get("group") != "Implicit" and _WEAPON_LOCAL_RX.search(norm_text(r.get("text"))):
                r["enabled"] = False
    if any("pseudo_timeless_jewel" in (r.get("id") or "") for r in stats):
        for r in stats:                                   # the seed (and its conqueror) is the whole item
            seed = "pseudo_timeless_jewel" in r["id"]
            r["enabled"] = seed
            if seed:
                r["min"] = r["min_default"] = r["max"] = r["value"]
        return rows
    if name == "Watcher's Eye":
        for r in stats:                                   # the aura modifiers carry the price, not the % life / mana
            r["enabled"] = "while affected by" in (r.get("text") or "").lower()
    if base.endswith("Cluster Jewel") and not is_u:
        _cluster_rules(rows, white=rarity == "normal")
    if cls == "maps":
        for r in rows:                                    # a map is priced by its tier (and blight), not its mods
            if r["kind"] in ("stat", "pseudo"):
                r["enabled"] = is_originator_row(r)       # an Originator map (T16.5) is another, dearer map
    if cls in ("expedition logbooks", "contracts", "blueprints") or base in ("Expedition Logbook",):
        for r in rows:                                    # priced by area level / job, the flavour lines are noise
            if r["kind"] in ("stat", "pseudo"):
                r["enabled"] = False
    return rows


ORIGINATOR_STAT = "implicit.stat_2696470877"     # "Area is Influenced by the Originator's Memories"


def is_originator_row(r):
    return r.get("id") == ORIGINATOR_STAT or "originator's memories" in (r.get("text") or "").lower()


def norm_text(t):
    """Mod text with numbers as # and no + / % signs, the form _WEAPON_LOCAL_RX is written for."""
    t = re.sub(r"\d+(\.\d+)?", "#", (t or "").lower())
    return re.sub(r"[+%]", "", t)


def _cluster_rules(rows, white=False):
    """Cluster jewels: the enchant (what the small passives grant), the passive count, sockets and the notables.
    white: a Normal one is a crafting base and its passive count is the base itself (a 12-passive large with 2
    sockets is not an 8-passive one): searched exactly, not "this many or fewer"."""
    for r in rows:
        if r["kind"] == "pseudo":
            r["enabled"] = False
            continue
        if r["kind"] != "stat":
            continue
        t = (r.get("text") or "").lower()
        if t.startswith("adds # passive skills"):
            r["enabled"], r["min"], r["min_default"], r["max"] = True, None, None, r["value"]   # fewer = better
            if white:
                r["min"] = r["min_default"] = r["value"]
        elif t.startswith("added small passive skills grant:") or "|" in (r.get("id") or ""):
            r["enabled"] = True
        elif "added passive skills are jewel sockets" in t or "added passive skill is a jewel socket" in t:
            r["enabled"] = True
            r["min"] = r["min_default"] = r["value"]
        elif "added passive skill is" in t:
            r["enabled"] = True                           # a notable: the reason the jewel is bought
            r["min"] = r["min_default"] = None
        else:
            r["enabled"] = False                          # "also grant" filler, small stats


# only these can roll 5 or 6 sockets; on anything else a "5L/6L" reading is bad item text, and a links filter would
# match nothing at all (a pair of gloves is never 6-linked)
SIX_SOCKET_CLASSES = {"Body Armours", "Bows", "Staves", "Warstaves", "Two Hand Swords", "Two Hand Axes",
                      "Two Hand Maces"}


CLUSTER_ILVLS = (84, 75, 68, 50, 1)     # the item levels where a cluster jewel can roll more / better notables


def cluster_ilvl(il):
    """A cluster jewel is bought for its item level bracket: an 86 is the same buy as an 84."""
    return next((b for b in CLUSTER_ILVLS if il >= b), il)


def build_chips(item, ctx, filter_ids=None):
    """Item-level toggles. `filter_ids` (set) = ids the live trade API accepts;
    chips whose filter id is unknown are dropped so a bad id can never break a search."""
    chips = []

    def ok(fid):
        return filter_ids is None or fid in filter_ids

    for key, (label, grp, fid) in CHIP_DEFS.items():
        if key in ctx["flags"] and ok(fid):
            chips.append({"key": key, "label": label, "group": grp, "fid": fid,
                          "value": {"option": "true"}, "enabled": True})
    for key, sid in INFLUENCE_STATS.items():
        if key in ctx["flags"]:
            chips.append({"key": key, "label": key.title(), "group": "stats", "fid": sid, "value": {},
                          "enabled": True, "stat": True})
    cls = (ctx.get("item_class") or "").lower()
    if cls == "maps" and not {"blighted", "uberblighted"} & set(ctx["flags"]) and ok("map_blighted") \
            and not item.get("unique"):
        chips.append({"key": "blighted", "label": "Not blighted", "group": "map_filters", "fid": "map_blighted",
                      "value": {"option": "false"}, "enabled": True})
    area = area_bracket(ctx.get("area_level"))
    if area and ok("area_level") and (cls in ("expedition logbooks", "contracts", "blueprints") or "logbook" in cls):
        chips.append({"key": "area_level", "label": f"Area level ≥ {area}", "group": "map_filters",
                      "fid": "area_level", "value": {"min": area}, "enabled": True})
    if "unidentified" in ctx["flags"] and item.get("unique") and ok("identified"):
        # an unidentified unique (picked from its possible uniques) is priced by other unidentified copies
        chips.append({"key": "unidentified", "label": "Unidentified", "group": "misc_filters", "fid": "identified",
                      "value": {"option": "false"}, "enabled": True})
    cat = (item.get("category") or "")
    links = ctx.get("links") or 0
    item_class = ctx.get("item_class")
    if links >= 5 and ok("links") and (not item_class or item_class in SIX_SOCKET_CLASSES):
        chips.append({"key": "links", "label": f"{links}L", "group": "socket_filters", "fid": "links",
                      "value": {"min": links}, "enabled": True})
    q = ctx.get("quality") or 0
    if q >= 20 and cat in ("weapons", "armour", "flasks") and ok("quality"):
        # 20% is what anyone gets with a few currency orbs (the site's DPS / defence columns already count it);
        # above 20 (Hillock, corruptions, flasks) it is worth paying for, so it is ticked from 21% up
        chips.append({"key": "quality", "label": f"Quality ≥ {q}%", "group": "misc_filters", "fid": "quality",
                      "value": {"min": q}, "enabled": q > 20})
    if ctx.get("item_level") and cat in ("weapons", "armour", "accessories", "jewels", "flasks") \
            and not item.get("unique") and ok("ilvl"):
        il = ctx["item_level"]
        if (item.get("type") or "").endswith("Cluster Jewel"):
            il = cluster_ilvl(il)
        # a crafting base (a white item) is bought for its item level; a finished item is not
        chips.append({"key": "ilvl", "label": f"iLvl \u2265 {il}", "group": "misc_filters",
                      "fid": "ilvl", "value": {"min": il}, "enabled": ctx.get("rarity") == "normal"})
    if cat == "gems":
        if ctx.get("gem_level") and ok("gem_level"):
            chips.append({"key": "gem_level", "label": f"Level \u2265 {ctx['gem_level']}",
                          "group": "misc_filters", "fid": "gem_level",
                          "value": {"min": ctx["gem_level"]}, "enabled": True})
        if ctx.get("quality") and ok("quality"):
            chips.append({"key": "quality", "label": f"Quality \u2265 {ctx['quality']}%",
                          "group": "misc_filters", "fid": "quality",
                          "value": {"min": ctx["quality"]}, "enabled": True})
    if cat == "maps" and ctx.get("map_tier") and ok("map_tier"):
        t = ctx["map_tier"]
        chips.append({"key": "map_tier", "label": f"Tier {t}", "group": "map_filters",
                      "fid": "map_tier", "value": {"min": t, "max": t}, "enabled": True})
    return chips


# -- slider domains ----------------------------------------------------------
def _round_up(x, step):
    return int(math.ceil(x / step) * step)


PRESETS = (("exact", "Exact", 0.0), ("10", "−10%", 0.10), ("30", "−30%", 0.30))


def _loosen(v, pct, down):
    """v moved by pct in the 'looser' direction, rounded so the trade site gets a clean number."""
    if pct == 0:
        return v
    x = v * (1 - pct) if down else v * (1 + pct)
    if float(v).is_integer():
        return float(math.floor(x) if down else math.ceil(x))
    return round(x, 1)


def apply_preset(rows, pct):
    """Quick broadness for every row with a value: 'Exact' = the item's own roll, -10% / -30% = that much below it
    (more listings). A row searched by its maximum (fewer cluster passives is better) moves its maximum the other
    way; a negative roll ('-12% to ...') loosens toward more negative. Ticks are left as they are."""
    for r in rows:
        v = r.get("value")
        if v is None or r["kind"] not in ("stat", "pseudo", "equip") or r.get("fixed"):
            continue
        if r.get("min") is None and r.get("max") is not None:          # searched as "at most"
            r["max"] = _loosen(v, pct, down=v < 0)
            continue
        r["min"] = _loosen(v, pct, down=v >= 0)
        r["max"] = None


def slider_domain(text, value):
    if value is None:
        return None
    t = text.lower()
    if "resistance" in t and "total" not in t:
        hi = max(50, _round_up(value * 1.25, 5))
    elif "total" in t and "resist" in t:
        hi = _round_up(value * 1.4, 5)
    elif "%" in text or "increased" in t or "reduced" in t or "more" in t:
        hi = _round_up(value * 1.6, 5)
    else:
        hi = _round_up(value * 1.6, 1)
    return 0, max(hi, _round_up(value * 1.1, 1), 1)
