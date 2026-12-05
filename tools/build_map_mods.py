"""Build assets/data/map_mods.json: the map modifier families and their regex tokens.

    python tools/build_map_mods.py <RePoE mods.min.json> [items_db.json]

mods.min.json is the RePoE game-data export (https://repoe-fork.github.io/mods.min.json). items_db.json (the overlay's
cached trade item list, %LOCALAPPDATA%/ShrimpOverlay-POE1/items_db.json) adds the map base names to the lines a token
must avoid. Run it once per league when map modifiers change.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from shrimp import mapregex  # noqa: E402

TAGS = {"low_tier_map", "mid_tier_map", "top_tier_map", "uber_tier_map"}
# map implicits (corruption, enchantments, influence, area contents): lines a rolled map can show besides its mods
IMPLICIT = re.compile(r"^(MapCorruption|MapCorruptedSideAreaImplicit|MapEnchantment|MapElderContainsBoss|"
                      r"MapConquerorContainsBoss|MapShaperInfluence|MapElderInfluence|MapZanaInfluenced|"
                      r"AfflictionMapDeliriumStacks|MapAreaContains|MapAreaLevel|MapBlightLeague)")
# rare-only map suffixes added in 3.30.0 ("can only be rolled on Rare Maps, and display in a different colour"; the
# Originator's Exalted Orb of 3.30.0d swaps a suffix for one of them). Wording as the trade site's stat list has it
# (the patch notes write "a Evocator"); added here until the RePoE export carries them.
RARE_ONLY = ("Area contains a buried Pandemonium Sentinel", "Area contains a buried Apex Sentinel",
             "Area contains a buried Stalker Sentinel", "Area contains a Mirage", "Area contains the Viridian Wildwood",
             "Area contains an Evocator of Beidat", "Area contains an Evocator of K'Tash",
             "Area contains an Evocator of Ghorr", "Area contains a Mirror of Delirium")
# the reward type a Delirium Orb puts on a map (the trade site lists these as explicit map stats in 3.30)
DELIRIUM_TYPES = tuple("Delirium Reward Type: " + t for t in (
    "Abyss Items", "Armour", "Blight Items", "Catalysts", "Currency", "Divination Cards", "Essences", "Fossils", "Gems",
    "Jewellery", "Labyrinth Items", "Map Items", "Threads", "Unique Items", "Weapons"))
# 3.30.0 rewordings / removals the older export still has (new wording checked against the trade stat list)
RENAMED = {"Area contains an Empowered Mirage which covers the entire Map": None,      # now the rare-only "a Mirage"
           "Scarabs dropped in Area have #% increased chance to be Blight Scarabs":
               "Threads dropped in Area have #% increased chance to be Blight Threads",
           "Contains a Vaal Side Area": None}                                            # corruption implicit removed
BONUS = re.compile(r"(Atlas Drops|Rarity of Items found in this Area|Quantity of Items found in this Area|Pack size)", re.I)


def clean(line):
    return re.sub(r"\[(?:[^|\]]+\|)?([^\]]+)\]", r"\1", line).strip()


def main(mods_path, items_path=None):
    mods = json.load(open(mods_path, encoding="utf-8"))
    lines = {}                                 # template line -> {"kinds", "tags", "mods"}
    implicit = {}                              # implicit line -> mod ids (corruption, influence, area contents ...)
    for mid, m in mods.items():
        if m.get("domain") == "area" and IMPLICIT.match(mid):
            for r in (m.get("text") or "").splitlines():
                if r.strip():
                    implicit.setdefault(mapregex.template(clean(r)), set()).add(mid)
        if m.get("domain") != "area" or m.get("generation_type") not in ("prefix", "suffix"):
            continue
        tags = {w["tag"] for w in m.get("spawn_weights", []) if w["weight"] > 0}
        # most atlas map mods carry the map-tier tags; some (Nemesis "number of Rare Monsters", Bloodlines "Magic
        # Monsters", "Area is inhabited by ...", charges on hit ...) only "default" - they roll on maps all the same
        if not (tags & TAGS or ("default" in tags and "MapWorlds" in mid)):
            continue
        for raw in m["text"].splitlines():
            line = clean(raw)
            if not line or BONUS.search(line) or re.search(r"more (Currency|Maps|Scarabs|Threads|Divination Cards) found", line):
                continue
            e = lines.setdefault(mapregex.template(line), {"kinds": set(), "tags": set(), "mods": set()})
            e["kinds"].add(m["generation_type"])
            e["tags"] |= tags
            e["mods"].add(mid)
    for line, mids in implicit.items():        # offered too (Delirious, Originator, corruption implicits ...)
        if line not in lines:
            lines[line] = {"kinds": {"implicit"}, "tags": set(), "mods": set(mids)}
    for old, new in RENAMED.items():
        e = lines.pop(old, None)
        if e and new:
            lines[new] = e
    for line in RARE_ONLY:
        if not any(k.lower() == line.lower() for k in lines):
            lines[line] = {"kinds": {"rare only"}, "tags": set(), "mods": set()}
    for line in DELIRIUM_TYPES:
        lines.setdefault(line, {"kinds": {"delirium"}, "tags": set(), "mods": set()})
    low = {k.lower() for k in lines}
    for k in list(lines):                      # "Contains an Expedition Encounter" inside "Area contains an ...": one
        if any(k.lower() in o and k.lower() != o for o in low):
            lines.pop(k)
    low = {k.lower() for k in lines}
    noise = [n for n in mapregex.NOISE if n.lower() not in low]          # a line we offer is not noise
    if items_path and os.path.exists(items_path):
        noise += [e["text"] for e in json.load(open(items_path, encoding="utf-8"))
                  if e.get("category") == "maps" and (e.get("type") or "").endswith(" Map")]
    out = []
    keys = sorted(lines, key=str.lower)
    for key in keys:
        e = lines[key]
        others = [k for k in keys if k != key] + noise
        token = mapregex.shortest_token([key], others) or mapregex.pair_token(key, others)
        out.append({"id": re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_")[:60], "text": key,
                    "kind": "/".join(sorted(e["kinds"])), "t17": bool(e["tags"]) and e["tags"] <= {"uber_tier_map"},
                    "token": token, "mods": sorted(e["mods"])})
        if not token:
            print("no unique token:", key, file=sys.stderr)
    data = {"about": "Path of Exile map modifier lines (game data, RePoE export); token = shortest text fragment "
                     "unique to that line among map modifier lines and map text, for the in-game search box.",
            "families": out}
    dest = os.path.join(HERE, "..", "assets", "data", "map_mods.json")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
    print(f"{len(out)} families, {sum(1 for r in out if r['token'])} with tokens -> {os.path.normpath(dest)}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
