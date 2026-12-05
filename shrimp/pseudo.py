"""Pseudo stats: several modifiers added up into one trade-site "total" stat.

A rare with +30% Fire, +25% Cold and +12% to all Elemental Resistances is searched as
"+# % total Elemental Resistance >= 103 (minus a margin)" so that any rare with the same total matches, however the
total is spread over its mods. The rule set follows the same idea as Awakened PoE Trade's
`filters/pseudo/index.ts`: totals for resistances, attributes, life / mana (Strength / Intelligence add to them),
energy shield, speed, crit, damage types, regeneration and leech.

The single modifiers a total replaces are folded into it for non-unique items (they are not searched twice);
hybrid sources ("+# to Strength and Dexterity", "+#% to Fire and Chaos Resistances") stay visible because they also
mean something on their own.
"""
from __future__ import annotations

from .statmatch import norm_stat

_RES = [  # (stat, elements, has chaos)
    ("+#% to all Resistances", ("fire", "cold", "lightning"), True),
    ("+#% to all Elemental Resistances", ("fire", "cold", "lightning"), False),
    ("+#% to Fire Resistance", ("fire",), False),
    ("+#% to Cold Resistance", ("cold",), False),
    ("+#% to Lightning Resistance", ("lightning",), False),
    ("+#% to Fire and Lightning Resistances", ("fire", "lightning"), False),
    ("+#% to Fire and Cold Resistances", ("fire", "cold"), False),
    ("+#% to Cold and Lightning Resistances", ("cold", "lightning"), False),
    ("+#% to Chaos Resistance", (), True),
    ("+#% to Fire and Chaos Resistances", ("fire",), True),
    ("+#% to Cold and Chaos Resistances", ("cold",), True),
    ("+#% to Lightning and Chaos Resistances", ("lightning",), True),
]
_ATTR = [
    ("+# to all Attributes", ("str", "dex", "int")),
    ("+# to Strength", ("str",)),
    ("+# to Dexterity", ("dex",)),
    ("+# to Intelligence", ("int",)),
    ("+# to Strength and Intelligence", ("str", "int")),
    ("+# to Strength and Dexterity", ("str", "dex")),
    ("+# to Dexterity and Intelligence", ("dex", "int")),
]


def _src(text, mult=1.0, keep=False, required=False):
    return {"norm": norm_stat(text), "mult": mult, "keep": keep, "required": required}


def _simple(pseudo, *sources, group=None, replaces=None, enabled=False):
    return {"pseudo": pseudo, "stats": [_src(s, required=(i == 0 and replaces is not None))
                                        for i, s in enumerate(sources)],
            "group": group, "replaces": replaces, "enabled": enabled}


RULES = [
    {"pseudo": "+#% total Elemental Resistance", "enabled": True,
     "stats": [_src(t, len(el), keep=ch) for t, el, ch in _RES if el]},
    *[{"pseudo": f"+#% total to {e.title()} Resistance", "group": "to_x_ele_res",
       "stats": [_src(t, keep=len(el) > 1 or ch) for t, el, ch in _RES if e in el]}
      for e in ("fire", "cold", "lightning")],
    {"pseudo": "+#% total to Chaos Resistance", "enabled": True, "chaos": True,
     "stats": [_src(t, keep=bool(el)) for t, el, ch in _RES if ch]},
    {"pseudo": "+# total to all Attributes", "group": "to_all_attrs", "stats": [_src("+# to all Attributes")]},
    *[{"pseudo": f"+# total to {name}", "group": "to_x_attr",
       "stats": [_src(t, keep=len(at) > 1) for t, at in _ATTR if key in at]}
      for key, name in (("str", "Strength"), ("dex", "Dexterity"), ("int", "Intelligence"))],
    {"pseudo": "+# total maximum Life", "enabled": True,
     "stats": [_src("+# to maximum Life", required=True)]
     + [_src(t, 0.5, keep=True) for t, at in _ATTR if "str" in at]},
    {"pseudo": "+# total maximum Mana",
     "stats": [_src("+# to maximum Mana", required=True)]
     + [_src(t, 0.5, keep=True) for t, at in _ATTR if "int" in at]},
    _simple("#% total increased maximum Energy Shield", "#% increased maximum Energy Shield"),
    _simple("+# total maximum Energy Shield", "+# to maximum Energy Shield"),
    _simple("+#% total Attack Speed", "#% increased Attack Speed"),
    _simple("+#% total Cast Speed", "#% increased Cast Speed"),
    _simple("#% increased Movement Speed", "#% increased Movement Speed"),
    _simple("#% total increased Physical Damage", "#% increased Global Physical Damage"),
    _simple("+#% Global Critical Strike Chance", "#% increased Global Critical Strike Chance",
            group="global_crit"),
    _simple("+#% total Critical Strike Chance for Spells", "#% increased Spell Critical Strike Chance",
            "#% increased Global Critical Strike Chance", replaces="global_crit"),
    _simple("+#% Global Critical Strike Multiplier", "+#% to Global Critical Strike Multiplier"),
    _simple("#% increased Elemental Damage", "#% increased Elemental Damage", group="incr_ele"),
    _simple("#% increased Lightning Damage", "#% increased Lightning Damage", "#% increased Elemental Damage",
            replaces="incr_ele"),
    _simple("#% increased Cold Damage", "#% increased Cold Damage", "#% increased Elemental Damage",
            replaces="incr_ele"),
    _simple("#% increased Fire Damage", "#% increased Fire Damage", "#% increased Elemental Damage",
            group="incr_fire", replaces="incr_ele"),
    _simple("#% increased Spell Damage", "#% increased Spell Damage", group="incr_spell"),
    _simple("#% increased Lightning Spell Damage", "#% increased Lightning Spell Damage",
            "#% increased Spell Damage", replaces="incr_spell"),
    _simple("#% increased Cold Spell Damage", "#% increased Cold Spell Damage", "#% increased Spell Damage",
            replaces="incr_spell"),
    _simple("#% increased Fire Spell Damage", "#% increased Fire Spell Damage", "#% increased Spell Damage",
            replaces="incr_spell"),
    _simple("#% increased Elemental Damage with Attack Skills", "#% increased Elemental Damage with Attack Skills",
            "#% increased Elemental Damage", replaces="incr_ele"),
    _simple("#% increased Burning Damage", "#% increased Burning Damage", "#% increased Fire Damage",
            "#% increased Elemental Damage", replaces="incr_fire"),
    _simple("# Life Regenerated per Second", "Regenerate # Life per second"),
    _simple("#% of Life Regenerated per Second", "Regenerate #% of Life per second"),
    _simple("#% of Physical Attack Damage Leeched as Life", "#% of Physical Attack Damage Leeched as Life"),
    _simple("#% of Physical Attack Damage Leeched as Mana", "#% of Physical Attack Damage Leeched as Mana"),
    _simple("#% increased Mana Regeneration Rate", "#% increased Mana Regeneration Rate"),
    # the trade catalogue words the rarity mod "+#% to Item Rarity"; older catalogues used the in-game text
    _simple("#% increased Rarity of Items found", "+#% to Item Rarity", "#% increased Rarity of Items found"),
]


def source_norms(pseudo_text) -> set:
    """Normalised texts of the modifiers that feed the combined total `pseudo_text`."""
    n = norm_stat(pseudo_text)
    return {s["norm"] for r in RULES if norm_stat(r["pseudo"]) == n for s in r["stats"]}


def pseudo_index(stat_db) -> dict:
    """normalised pseudo text -> (trade id, display text), from the live trade-stat catalogue."""
    out = {}
    for e in stat_db or []:
        if e.get("group") == "Pseudo" and e.get("id") and e.get("text"):
            out.setdefault(norm_stat(e["text"]), (e["id"], e["text"]))
    return out


def _num(v):
    return int(v) if float(v).is_integer() else round(v, 1)


def compute(matched, index, unique=False, corrupted=False):
    """-> (pseudo rows, ids of matched mods folded into them).

    `matched`: statmatch results (norm, value, group, local). `index`: pseudo_index(). Local mods (a weapon's own
    attack speed, an armour piece's own energy shield) never count towards a global total."""
    if not index:
        return [], set()
    rows, applied, by_group = [], [], {}
    for rule in RULES:
        hit = index.get(norm_stat(rule["pseudo"]))
        if not hit:
            continue
        sources = []
        for m in matched:
            if m.get("local") or m.get("value") is None or m.get("group") in ("Pseudo", "Enchant"):
                continue
            for s in rule["stats"]:
                if m.get("norm") == s["norm"]:
                    sources.append((m, s))
                    break
        if not sources:
            continue
        if any(s["required"] and not any(src is s for _, src in sources) for s in rule["stats"]):
            continue
        if unique:
            # a unique's fixed mods are searched one by one; a total only helps when two rolls add up
            pool = sources if corrupted else [x for x in sources if x[0].get("group") == "Explicit"]
            if len(pool) < 2:
                continue
        value = sum(m["value"] * s["mult"] for m, s in sources)
        if value <= 0:
            continue
        enabled = bool(rule.get("enabled"))
        if rule.get("chaos") and all(m.get("group") == "Crafted" for m, _ in sources):
            enabled = False                         # a crafted chaos res alone is cheap to add, not worth pricing
        value = _num(value)
        row = {"kind": "pseudo", "id": hit[0], "text": hit[1], "value": value, "pseudo": True, "variants": {},
               "enabled": enabled, "section": "Combined", "min_default": int(value * 0.9) if value >= 10
               else round(value * 0.9, 1), "sort": (-1, len(rows)),
               "sources": [m.get("raw") or m.get("text") for m, _ in sources], "_rule": rule,
               "_src": {id(m) for m, _ in sources}}
        rows.append(row)
        applied.append((rule, sources))
        if rule.get("replaces") and rule["replaces"] in by_group:
            gone = by_group[rule["replaces"]]
            rows = [r for r in rows if r not in gone]
        if rule.get("group"):
            by_group.setdefault(rule["group"], []).append(row)

    # per-element resistance totals only add noise next to the elemental total - drop them (Awakened hides them)
    rows = [r for r in rows if r["_rule"].get("group") != "to_x_ele_res"]
    # attributes: "+# to all Attributes" alone when it explains all three totals, else the three totals
    attrs = [r for r in rows if r["_rule"].get("group") == "to_x_attr"]
    to_all = [r for r in rows if r["_rule"].get("group") == "to_all_attrs"]
    if len(attrs) == 3 and to_all and len({r["value"] for r in attrs}) == 1:
        rows = [r for r in rows if r not in attrs]
    elif attrs:
        rows = [r for r in rows if r not in to_all]
        top = max(r["value"] for r in attrs)
        rows = [r for r in rows if r not in attrs or r["value"] >= 0.3 * top]

    # a source is folded only into a total that is actually shown, so no modifier can vanish without a row
    folded = set()
    kept_rules = {id(r["_rule"]) for r in rows}
    for rule, sources in applied:
        if id(rule) not in kept_rules:
            continue
        for m, s in sources:
            if not s["keep"]:
                folded.add(id(m))
    for r in rows:
        r.pop("_rule", None)
    return rows, folded
