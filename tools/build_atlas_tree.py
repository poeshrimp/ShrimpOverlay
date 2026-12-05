"""Build assets/data/atlas_tree.json: the atlas passive tree in a compact form for the Atlas tab's tree view.

    python tools/build_atlas_tree.py <data.json>

data.json is GGG's own export (https://github.com/grindinggear/atlastree-export, data.json). Node positions are
computed the way the game lays out its passive trees (group centre + orbit radius at the node's orbit angle). Re-run
when the export is updated for a new league.
"""
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# orbits with 16 and 40 slots are not evenly spaced in the current trees
ANGLES_16 = [0, 30, 45, 60, 90, 120, 135, 150, 180, 210, 225, 240, 270, 300, 315, 330]
ANGLES_40 = [0, 10, 20, 30, 40, 45, 50, 60, 70, 80, 90, 100, 110, 120, 130, 135, 140, 150, 160, 170, 180, 190, 200,
             210, 220, 225, 230, 240, 250, 260, 270, 280, 290, 300, 310, 315, 320, 330, 340, 350]


def angle(orbit_index, slots):
    if slots == 16:
        return math.radians(ANGLES_16[orbit_index])
    if slots == 40:
        return math.radians(ANGLES_40[orbit_index])
    return 2 * math.pi * orbit_index / slots


def clean(text):
    """'[Thread|Threads]' -> 'Threads'; line breaks inside a stat become spaces."""
    return re.sub(r"\[(?:[^|\]]+\|)?([^\]]+)\]", r"\1", text).replace("\n", " ").strip()


def main(src):
    d = json.load(open(src, encoding="utf-8"))
    radii = d["constants"]["orbitRadii"]
    slots = d["constants"]["skillsPerOrbit"]
    groups = d["groups"]
    nodes, labels = {}, []
    for nid, n in d["nodes"].items():
        if nid == "root":
            continue
        g = groups.get(str(n.get("group")))
        if not g:
            continue
        o = n.get("orbit", 0)
        a = angle(n.get("orbitIndex", 0), slots[o])
        x = g["x"] + radii[o] * math.sin(a)
        y = g["y"] - radii[o] * math.cos(a)
        if n.get("isMastery"):
            labels.append({"n": n.get("name", ""), "x": round(x), "y": round(y)})
            continue
        stats = [clean(s) for s in n.get("stats") or []]
        if n.get("variantEffects"):
            for v in n["variantEffects"]:
                stats.append("Option: " + " / ".join(clean(s) for s in v.get("stats") or []))
        kind = "k" if n.get("isKeystone") else "n" if n.get("isNotable") else "s"
        nodes[nid] = {"n": n.get("name", ""), "s": stats, "k": kind, "x": round(x), "y": round(y),
                      "l": sorted({str(i) for i in (n.get("out") or []) + (n.get("in") or []) if str(i) != "root"})}
    for nid, n in nodes.items():                          # links both ways, only between kept nodes
        n["l"] = [i for i in n["l"] if i in nodes]
        for i in n["l"]:
            if nid not in nodes[i]["l"]:
                nodes[i]["l"].append(nid)
    start = [str(i) for i in d["nodes"]["root"].get("out") or [] if str(i) in nodes]
    data = {"about": "Path of Exile atlas passive tree (GGG's atlastree-export, data.json), compacted: n name, s stats, "
                     "k keystone / notable / small, x y position, l linked nodes.",
            "tree": d.get("tree"), "points": d.get("points", {}).get("totalPoints"), "start": start,
            "bounds": [d["min_x"], d["min_y"], d["max_x"], d["max_y"]], "labels": labels, "nodes": nodes}
    dest = os.path.join(HERE, "..", "assets", "data", "atlas_tree.json")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(data, fh, separators=(",", ":"), ensure_ascii=False)
    print(f"{len(nodes)} nodes, {len(labels)} wheel labels, start {start} -> {os.path.normpath(dest)}")


if __name__ == "__main__":
    main(sys.argv[1])
