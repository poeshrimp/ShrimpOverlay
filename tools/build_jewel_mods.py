"""Build assets/data/jewel_mods.json: the modifiers jewels can roll, as trade-site stats, for the Live tab's picker.

    python tools/build_jewel_mods.py <RePoE mods.json> <stats_db.json>

mods.json is the RePoE game-data export; stats_db.json the overlay's cached trade stat list
(%LOCALAPPDATA%/ShrimpOverlay-POE1/stats_db.json). Every prefix / suffix a regular, abyss or cluster jewel can roll is
matched to the trade site's explicit stat by its text; lines the trade site does not list are left out. Re-run per league.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from shrimp import mapregex  # noqa: E402
from shrimp.statmatch import norm_stat  # noqa: E402

JEWEL_TAGS = {"jewel", "strjewel", "dexjewel", "intjewel", "not_str", "not_dex", "not_int"}


def kind_of(m):
    dom = m.get("domain")
    if dom == "abyss_jewel":
        return "abyss"
    if dom == "affliction_jewel":
        return "cluster"
    tags = {w["tag"] for w in m.get("spawn_weights", []) if w["weight"] > 0}
    if dom == "misc" and tags & JEWEL_TAGS:
        return "jewel"
    return None


def clean(line):
    return re.sub(r"\[(?:[^|\]]+\|)?([^\]]+)\]", r"\1", line).strip()


def main(mods_path, stats_path):
    mods = json.load(open(mods_path, encoding="utf-8"))
    stats = json.load(open(stats_path, encoding="utf-8"))
    by_norm = {}
    for s in stats:
        if s.get("group") == "Explicit":
            by_norm.setdefault(norm_stat(s["text"]), s)
    rows = {}
    for mid, m in mods.items():
        if m.get("generation_type") not in ("prefix", "suffix") or m.get("is_essence_only"):
            continue
        kind = kind_of(m)
        if not kind:
            continue
        for raw in (m.get("text") or "").splitlines():
            st = by_norm.get(norm_stat(mapregex.template(clean(raw))))
            if not st:
                continue
            r = rows.setdefault(st["id"], {"id": st["id"], "text": st["text"], "kinds": set(), "affix": set()})
            r["kinds"].add(kind)
            r["affix"].add(m["generation_type"])
    out = [{"id": r["id"], "text": r["text"], "kinds": sorted(r["kinds"]), "affix": "/".join(sorted(r["affix"]))}
           for r in sorted(rows.values(), key=lambda r: r["text"].lower())]
    data = {"about": "Jewel modifiers (RePoE game data) as trade-site explicit stats; kinds: jewel / abyss / cluster.",
            "mods": out}
    dest = os.path.join(HERE, "..", "assets", "data", "jewel_mods.json")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=0, ensure_ascii=False)
    counts = {k: sum(1 for r in out if k in r["kinds"]) for k in ("jewel", "abyss", "cluster")}
    print(f"{len(out)} stats {counts} -> {os.path.normpath(dest)}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
