"""Build assets/data/atlas_icons.json: where each atlas node icon (the game's mechanic emblems) sits in GGG's sprite
sheet, so the overlay can crop it from the CDN at run time (no game art is stored in the repo).

    python tools/build_atlas_icons.py <data.json>

data.json is GGG's atlas tree export (https://github.com/grindinggear/atlastree-export). Re-run with the tree file
(tools/build_atlas_tree.py) when a league updates the export: the sheet url carries a version.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KINDS = ("normalActive", "notableActive")


def main(src):
    d = json.load(open(src, encoding="utf-8"))
    out = {}
    for kind in KINDS:
        levels = d["sprites"][kind]
        z = max(levels, key=float)                         # the largest zoom level
        sheet = levels[z]
        icons = {}
        for path, c in sheet["coords"].items():
            icons[path.rsplit("/", 1)[-1].rsplit(".", 1)[0]] = [c["x"], c["y"], c["w"], c["h"]]
        out[kind] = {"sheet": sheet["filename"], "icons": icons}
    data = {"about": "Atlas tree node icons: GGG's sprite sheet urls (largest zoom) and each icon's box in them, from "
                     "the atlas tree export.", "kinds": out}
    dest = os.path.join(HERE, "..", "assets", "data", "atlas_icons.json")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=0, ensure_ascii=False)
    print({k: len(v["icons"]) for k, v in out.items()}, "->", os.path.normpath(dest))


if __name__ == "__main__":
    main(sys.argv[1])
