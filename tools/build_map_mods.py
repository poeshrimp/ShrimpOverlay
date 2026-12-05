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
BONUS = re.compile(r"(Atlas Drops|Rarity of Items found in this Area|Quantity of Items found in this Area|Pack size)", re.I)


def clean(line):
    return re.sub(r"\[(?:[^|\]]+\|)?([^\]]+)\]", r"\1", line).strip()


def main(mods_path, items_path=None):
    mods = json.load(open(mods_path, encoding="utf-8"))
    lines = {}                                 # template line -> {"kinds", "tags", "mods"}
    implicit = set()
    for mid, m in mods.items():
        if m.get("domain") == "area" and IMPLICIT.match(mid):
            implicit |= {mapregex.template(clean(r)) for r in (m.get("text") or "").splitlines() if r.strip()}
        if m.get("domain") != "area" or m.get("generation_type") not in ("prefix", "suffix"):
            continue
        tags = {w["tag"] for w in m.get("spawn_weights", []) if w["weight"] > 0}
        if not tags & TAGS:
            continue
        for raw in m["text"].splitlines():
            line = clean(raw)
            if not line or BONUS.search(line) or re.search(r"more (Currency|Maps|Scarabs|Threads|Divination Cards) found", line):
                continue
            e = lines.setdefault(mapregex.template(line), {"kinds": set(), "tags": set(), "mods": set()})
            e["kinds"].add(m["generation_type"])
            e["tags"] |= tags
            e["mods"].add(mid)
    noise = list(mapregex.NOISE) + sorted(implicit - set(lines))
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
                    "kind": "/".join(sorted(e["kinds"])), "t17": e["tags"] <= {"uber_tier_map"},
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
