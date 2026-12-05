"""Build assets/data/corruptions.json: the implicits a Vaal Orb can add, with the game's spawn weights, and the tags of
every item base (to tell which of them roll on which base).

    python tools/build_corruptions.py <RePoE mods.json> <RePoE base_items.json>

Both files are the RePoE game-data export (https://repoe-fork.github.io/). The overlay keeps a copy in
%LOCALAPPDATA%/ShrimpOverlay-POE1/repoe. Re-run when a league changes corruption implicits.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def clean(line):
    return re.sub(r"\[(?:[^|\]]+\|)?([^\]]+)\]", r"\1", line).strip()


def main(mods_path, bases_path):
    mods = json.load(open(mods_path, encoding="utf-8"))
    bases = json.load(open(bases_path, encoding="utf-8"))
    out = []
    used_tags = set()
    for mid, m in sorted(mods.items()):
        if m.get("generation_type") != "corrupted" or m.get("domain") not in ("item", "misc"):
            continue
        w = [[x["tag"], x["weight"]] for x in m.get("spawn_weights") or ()]
        if not any(x[1] > 0 for x in w):
            continue                                       # retired implicits stay in the data with weight 0
        text = " / ".join(clean(r) for r in (m.get("text") or "").splitlines() if r.strip())
        if not text:
            continue
        out.append({"id": mid, "text": text, "level": m.get("required_level") or 1, "w": w,
                    "domain": m.get("domain")})
        used_tags |= {x[0] for x in w}
    tags = {}
    for b in bases.values():
        if b.get("release_state") != "released" or b.get("domain") not in ("item", "misc"):
            continue
        name = b.get("name")
        t = [x for x in b.get("tags") or () if x in used_tags]
        if name and t and name not in tags:
            tags[name] = t
    data = {"about": "Corruption implicits (RePoE game data): text, required item level, spawn weights by tag (the "
                     "first tag of the list that the base has decides); base name -> its tags that matter here.",
            "mods": out, "bases": tags}
    dest = os.path.join(HERE, "..", "assets", "data", "corruptions.json")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(data, fh, separators=(",", ":"), ensure_ascii=False)
    print(f"{len(out)} implicits, {len(tags)} bases -> {os.path.normpath(dest)}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
