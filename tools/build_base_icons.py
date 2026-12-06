"""Item art -> assets/data/base_icons.json: base type name -> CDN icon URL, and unique name -> its own art.

Rare / magic / white items have no poe.ninja entry of their own, so their picture is their base type's art. The CDN
signs every image URL, so the URLs are read, not made: poe.ninja's Base Types list carries the art of ~900 bases and
its unique lists the uniques' own art. Bases / uniques poe.ninja does not list fall back to a listing of the same base
after the search (engine._listing_icon), never to another base's art.

    python tools/build_base_icons.py          (a few seconds; re-run when a league adds bases)
"""
import json
import os
import sys
from collections import Counter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
import requests  # noqa: E402

from shrimp import ninja  # noqa: E402
from shrimp.config import load_config  # noqa: E402
from shrimp.gameicons import image_params  # noqa: E402

OUT = os.path.join(ROOT, "assets", "data", "base_icons.json")
INFLUENCE = ("mm", "mb", "mub", "mc", "mg", "mi", "shaper", "elder", "synthesised", "fractured", "searing", "tangled")
UNIQUE_TYPES = ("UniqueWeapon", "UniqueArmour", "UniqueAccessory", "UniqueFlask", "UniqueJewel", "UniqueMap")


def plain(url):
    p = image_params(url)
    return bool(p) and not any(p.get(k) for k in INFLUENCE)


def pick(urls):
    """The art most entries share, plain (no influence / skin flags) first."""
    urls = [u for u in urls if u]
    best = [u for u in urls if plain(u)] or urls
    if not best:
        return None
    top = Counter(image_params(u).get("f") for u in best).most_common(1)[0][0]
    return next(u for u in best if image_params(u).get("f") == top).split("?")[0]


def read(league, types):
    lg = requests.utils.quote(league)
    seen = {}
    for typ in types:
        r = requests.get(f"{ninja.BASE}/stash/current/item/overview?league={lg}&type={typ}", timeout=90)
        r.raise_for_status()
        for line in r.json().get("lines", []):
            seen.setdefault(line.get("name"), []).append(line.get("icon"))
    return {n: pick(us) for n, us in seen.items() if n and pick(us)}


def main():
    league = load_config().get("league") or "Standard"
    bases, uniques = read(league, ("BaseType",)), read(league, UNIQUE_TYPES)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"league": league, "icons": dict(sorted(bases.items())), "uniques": dict(sorted(uniques.items()))},
                  fh, indent=0)
        fh.write("\n")
    print(f"{len(bases)} bases, {len(uniques)} uniques -> {OUT}")


if __name__ == "__main__":
    main()
