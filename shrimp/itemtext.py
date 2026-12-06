"""Parser for the text the game copies with Ctrl+C (and Ctrl+Alt+C "advanced" text).

Handles every item the game can copy: weapons, armour, jewellery, jewels (cluster / abyss / timeless),
flasks, tinctures, gems (incl. alternate quality), currency, fragments, Threads, divination cards, maps,
contracts / logbooks, essences, fossils, oils, beasts, and anything unknown (name + base only).

parse(text) -> dict with
  ok, error, item_class, rarity, name, base, unidentified, advanced
  props{label: value}, prop_lines[str], requirements{}, sockets, links, socket_count
  item_level, quality, gem_level, map_tier, stack, stack_max, flags{set}
  mods[{text, kind, tier, mod_name, affix}], other_lines[str]
  is_weapon, is_armour
"""
from __future__ import annotations

import re

SEP = "--------"

_TAG = re.compile(r"\s*\((implicit|enchant|crafted|fractured|crucible|scourge|veiled|rune)\)\s*$", re.I)
_AUG = re.compile(r"\s*\((augmented|unmet|unique)\)", re.I)
_UNSCALABLE = re.compile(r"\s*[—–-]+\s*unscalable value\s*$", re.I)   # advanced copy's marker on fixed values
_ADV = re.compile(r"^\{\s*(.*?)\s*\}$")
_KV = re.compile(r"^([A-Za-z][A-Za-z' ]*?):\s*(.*)$")

FLAG_LINES = {
    "corrupted": r"corrupted", "mirrored": r"mirrored", "unidentified": r"unidentified", "split": r"split",
    "synthesised": r"synthesised item", "fractured": r"fractured item", "shaper": r"shaper item",
    "elder": r"elder item", "crusader": r"crusader item", "redeemer": r"redeemer item",
    "hunter": r"hunter item", "warlord": r"warlord item", "exarch": r"searing exarch item",
    "eater": r"eater of worlds item", "veiled": r"veiled (prefix|suffix)", "twice": r"twice corrupted",
}
_NON_MOD = re.compile(
    r"^(right click|shift click|ctrl click|place into|can be used|travel to|take this to|this item|note:|~(b/o|price)|"
    r"requirements:?|requires |sockets:|item level:|stack size:|corrupted|mirrored|unidentified|split|"
    r"synthesised item|fractured item|[a-z ]+ item$|veiled (prefix|suffix))", re.I)
_PROP_KEYS = {
    "quality", "physical damage", "elemental damage", "chaos damage", "critical strike chance",
    "attacks per second", "weapon range", "armour", "evasion rating", "energy shield", "ward", "block chance",
    "level", "cost", "reservation", "cast time", "attack time", "radius", "limited to", "charges", "map tier",
    "item quantity", "item rarity", "monster pack size", "more maps", "more currency", "more scarabs",
    "more divination cards", "stack size", "item level", "experience", "str", "dex", "int", "class",
    "lasts", "reservation override", "cooldown time", "critical strike chance", "chance to block", "area level",
    "client", "heist target", "memory strands", "corpse level", "mercenary level", "monster level",
}


_FLASK_PROP = re.compile(r"lasts \d|consumes \d+ of \d+ charges|currently has \d+ charges|"
                         r"recovers \d+ (life|mana|energy shield) over |\d+(\.\d+)? seconds? cooldown when deactivated|"
                         r"inflicts mana burn every ")


def _clean(s: str) -> str:
    return _AUG.sub("", s).strip()


def _adv_header(inner: str):
    """'Prefix Modifier "Hale" (Tier: 4) \u2014 Life'  ->  (kind, name, tier, affix)"""
    low = inner.lower()
    kind = "explicit"
    if "implicit" in low:
        kind = "implicit"
    elif "master crafted" in low or "crafted" in low:
        kind = "crafted"
    elif "fractured" in low:
        kind = "fractured"
    elif "enchant" in low:
        kind = "enchant"
    elif "veiled" in low:
        kind = "veiled"
    affix = "prefix" if "prefix" in low else ("suffix" if "suffix" in low else None)
    nm = re.search(r'"([^"]+)"', inner)
    tr = re.search(r"(?:tier|rank):\s*(\d+)", low)
    return kind, (nm.group(1) if nm else None), (int(tr.group(1)) if tr else None), affix


_ROLL = re.compile(r"([+-]?\d+(?:\.\d+)?)\(([+-]?\d+(?:\.\d+)?)\s*[-–]\s*([+-]?\d+(?:\.\d+)?)\)")


def rolls(line):
    """'+77(70-79) to maximum Life' -> [(77.0, 70.0, 79.0)]: each number with the range its tier can roll (the game
    copies those ranges since 3.29). [] when the line shows none (fixed values, older clients)."""
    out = []
    for m in _ROLL.finditer(line or ""):
        v, a, b = (float(x) for x in m.groups())
        out.append((v, min(a, b), max(a, b)))
    return out


def parse(text: str) -> dict:
    out = {"ok": False, "error": "", "item_class": "", "rarity": "", "name": None, "base": None,
           "unidentified": False, "advanced": False, "props": {}, "prop_lines": [], "requirements": {},
           "sockets": "", "links": 0, "socket_count": 0, "item_level": None, "quality": None,
           "gem_level": None, "map_tier": None, "area_level": None, "stack": None, "stack_max": None, "flags": set(),
           "mods": [], "other_lines": [], "is_weapon": False, "is_armour": False, "raw": text or "",
           "affix_count": {"prefix": 0, "suffix": 0}}
    if not text or not text.strip():
        out["error"] = "empty clipboard"
        return out
    lines = [l.rstrip() for l in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    sections, cur = [], []
    for l in lines:
        if l.strip() == SEP:
            sections.append(cur)
            cur = []
        else:
            cur.append(l)
    sections.append(cur)
    sections = [[x for x in sec] for sec in sections]
    head = [x.strip() for x in sections[0] if x.strip()]
    names = []
    for ln in head:
        if ln.lower().startswith("item class:"):
            out["item_class"] = ln.split(":", 1)[1].strip()
        elif ln.lower().startswith("rarity:"):
            out["rarity"] = ln.split(":", 1)[1].strip()
        else:
            names.append(ln)
    if not out["rarity"] and out["item_class"] and names:
        # items without a rarity (the Wickerman's body parts: 'Scout's Bow' / 'Upper Limb'): the first line is the
        # item, what follows in the header describes it
        out["rarity"], out["base"] = "Normal", names[0]
        out["other_lines"] += names[1:]
    elif not out["rarity"] or not names:
        out["error"] = "not item text (no Rarity / name)"
        return out
    rar = out["rarity"].lower()
    if out["base"]:
        pass
    elif rar in ("rare", "unique") and len(names) >= 2:
        out["name"], out["base"] = names[0], names[1]
    elif rar in ("rare", "unique"):
        out["base"] = names[0]
    else:
        out["base"] = names[-1]
        out["name"] = names[0] if len(names) >= 2 else None
    if out["base"] and out["base"].startswith("Synthesised ") and rar != "unique":
        out["base"] = out["base"][len("Synthesised "):]  # listed under the plain base, with the synthesised filter
        out["flags"].add("synthesised")
    if rar == "gem" and out["base"]:
        # a Vaal gem's text names the plain gem first; its own name is a later block of one line ('Purity of
        # Lightning' -> 'Vaal Impurity of Lightning', so not always 'Vaal ' + the plain name)
        for s in sections[1:]:
            block = [x.strip() for x in s if x.strip()]
            if len(block) == 1 and block[0].startswith("Vaal ") and ":" not in block[0]:
                out["base"] = block[0]
                break
    out["ok"] = True

    pending = None                                  # advanced-text header applying to the next mod lines
    for si, sec in enumerate(sections[1:]):
        head = next((x.strip().lower() for x in sec if x.strip()), "")
        if head.startswith("chance for dropped maps to convert to"):
            out["prop_lines"] += [x.strip() for x in sec if x.strip()]   # a Valdo map's own odds, not modifiers
            continue
        in_req = False
        flask_sec = False                           # this section holds a flask's own properties
        for raw in sec:
            ln = raw.strip()
            if not ln:
                pending = None
                continue
            m = _ADV.match(ln)
            if m:
                out["advanced"] = True
                pending = _adv_header(m.group(1))
                if pending[3] and pending[0] not in ("implicit", "enchant"):
                    out["affix_count"][pending[3]] += 1     # one header per modifier (a hybrid has two lines)
                continue
            low = ln.lower()
            # ---- structured lines --------------------------------------------------------
            if low in ("requirements:", "requirements"):
                in_req = True
                continue
            if low.startswith("requires "):
                m2 = re.search(r"level\s*(\d+)", low)
                if m2:
                    out["requirements"]["Level"] = int(m2.group(1))
                continue
            flag_hit = False
            for key, pat in FLAG_LINES.items():
                if re.fullmatch(pat, low):
                    out["flags"].add(key)
                    flag_hit = True
                    break
            if flag_hit:
                continue
            if low.startswith("sockets:"):
                out["sockets"] = ln.split(":", 1)[1].strip()
                groups = out["sockets"].split()
                out["links"] = max((len(re.findall(r"[RGBWAD]", g)) for g in groups), default=0)
                out["socket_count"] = sum(len(re.findall(r"[RGBWAD]", g)) for g in groups)
                continue
            kv = _KV.match(ln)
            if kv and not re.match(r"^[+\-\d]", ln) and not _TAG.search(ln):
                key, val = kv.group(1).strip(), _clean(kv.group(2))
                klow = key.lower()
                if in_req or klow in ("str", "dex", "int", "class") or (klow == "level" and in_req):
                    out["requirements"][key.title() if klow != "class" else "Class"] = val
                    continue
                if klow == "item level":
                    out["item_level"] = _int(val)
                    continue
                if klow == "stack size":
                    m3 = re.match(r"([\d,]+)\s*/\s*([\d,]+)", val)
                    if m3:
                        out["stack"], out["stack_max"] = _int(m3.group(1)), _int(m3.group(2))
                    continue
                if klow == "map tier":
                    out["map_tier"] = _int(val)
                if klow == "area level":
                    out["area_level"] = _int(val)
                if klow == "level" and out["gem_level"] is None:
                    out["gem_level"] = _int(val)
                if klow == "quality":
                    out["quality"] = _int(val)
                if klow in _PROP_KEYS or si == 0:       # the first block is the item's own properties
                    out["props"][key] = val
                    out["prop_lines"].append(f"{key}: {val}")
                    continue
            if in_req and not _TAG.search(ln):
                continue                            # 'Level 4 in Deception' (a heist item's requirement)
            if _FLASK_PROP.match(re.sub(r"\s+", " ", _clean(low))):
                flask_sec = True
                continue
            if flask_sec and not pending and not _TAG.search(ln):
                continue                            # the flask's base effect ("+40% increased Movement Speed")
            if _NON_MOD.match(ln):
                continue
            # ---- everything else is a candidate modifier (or flavour text) -----------------
            kind, tier, mname, affix = "explicit", None, None, None
            tm = _TAG.search(ln)
            if tm:
                kind = tm.group(1).lower()
                ln = _TAG.sub("", ln).strip()
            if pending and not tm:
                kind, mname, tier, affix = pending
            elif pending and tm:
                _, mname, tier, affix = pending
            ln = _UNSCALABLE.sub("", _AUG.sub("", ln)).strip()
            out["mods"].append({"text": ln, "kind": kind, "tier": tier, "mod_name": mname, "affix": affix,
                                "rolls": rolls(ln)})

    p = {k.lower(): v for k, v in out["props"].items()}
    out["is_weapon"] = "attacks per second" in p
    out["is_armour"] = (not out["is_weapon"]) and any(k in p for k in ("armour", "evasion rating", "energy shield", "ward"))
    if out["quality"] is None and "quality" in p:
        out["quality"] = _int(p["quality"])
    if "twice" in out["flags"]:
        out["flags"].add("corrupted")
    out["unidentified"] = "unidentified" in out["flags"]
    _name_flags(out)
    return out


MAP_TIER_NAME = re.compile(r"\s*\(Tier (\d+)\)$")


def _name_flags(out):
    """What the name line itself says: 'Map (Tier 16)' (the tier), 'Blighted Map', 'Foulborn Headhunter'."""
    base, rar = out.get("base") or "", (out.get("rarity") or "").lower()
    m = MAP_TIER_NAME.search(base)
    if m and out["map_tier"] is None:
        out["map_tier"] = int(m.group(1))
    if (out.get("item_class") or "").lower() == "maps":
        if base.startswith("Blight-ravaged "):
            out["flags"].add("uberblighted")
        elif base.startswith("Blighted "):
            out["flags"].add("blighted")
    if rar == "unique" and (out.get("name") or "").startswith("Foulborn "):
        out["flags"].add("foulborn")


def _int(s):
    m = re.search(r"-?\d[\d,]*", str(s))
    return int(m.group(0).replace(",", "")) if m else None


def to_ctx(p: dict) -> dict:
    """Shape the filters / chips code expects."""
    return {"flags": set(p["flags"]), "item_level": p["item_level"], "quality": p["quality"],
            "gem_level": p["gem_level"], "map_tier": p["map_tier"], "stack": p["stack"],
            "stack_max": p["stack_max"], "is_weapon": p["is_weapon"], "is_armour": p["is_armour"],
            "links": p["links"], "sockets": p["socket_count"], "item_class": p["item_class"],
            "rarity": (p.get("rarity") or "").lower(), "area_level": p.get("area_level")}


def display_props(p: dict, limit: int = 8):
    """[(label, value)] for the item card."""
    order = ["Quality", "Physical Damage", "Elemental Damage", "Chaos Damage", "Critical Strike Chance",
             "Attacks per Second", "Armour", "Evasion Rating", "Energy Shield", "Ward", "Block Chance",
             "Map Tier", "Level"]
    props = p["props"]
    out = []
    for k in order:
        for pk, v in props.items():
            if pk.lower() == k.lower():
                val = v
                if k == "Quality" and not val.startswith("+"):
                    val = "+" + val
                out.append((k, val))
                break
    if p["item_level"]:
        out.append(("Item Level", str(p["item_level"])))
    req = p["requirements"].get("Level")
    if req:
        out.append(("Requires", f"Level {req}"))
    if p["links"] >= 5 or p["socket_count"] >= 5:
        out.append(("Sockets", p["sockets"]))
    return out[:limit]
