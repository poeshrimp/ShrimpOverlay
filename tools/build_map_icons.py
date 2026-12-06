"""Plain map art per tier -> assets/data/map_icons.json.

The trade site's own "Map (Tier N)" picture (its static data) and poe.ninja's both carry the Originator flag ("mm") in
the image parameters, so every plain map was drawn with the Originator art. The CDN signs each image URL, so the flag
cannot simply be dropped: this reads the picture of listed normal / magic maps of every tier on the trade site (one
search + one fetch per tier, paced by the rate limiter) and keeps the first one without an influence flag.

    python tools/build_map_icons.py            (re-run when a league changes the map art)
"""
import base64
import json
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from shrimp import trade  # noqa: E402
from shrimp.config import load_config  # noqa: E402

OUT = os.path.join(ROOT, "assets", "data", "map_icons.json")
INFLUENCE = ("mm", "mb", "mub", "mc", "mg", "mi")         # Originator, blighted, uber blighted, conqueror, elder ...


def params(url):
    try:
        seg = url.split("/gen/image/", 1)[1].split("/", 1)[0]
        data = json.loads(base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4)))
        return next(d for d in data if isinstance(d, dict) and "f" in d)
    except Exception:
        return {}


def plain(url, tier):
    p = params(url)
    return p.get("f", "").endswith(f"MapNumbers{tier}") and not any(p.get(k) for k in INFLUENCE)


def main():
    league = load_config().get("league") or "Standard"
    out = {}
    for tier in range(1, 17):
        body = {"query": {"status": {"option": "any"}, "type": {"option": "Map", "discriminator": "map"},
                          "filters": {"map_filters": {"filters": {"map_tier": {"min": tier, "max": tier}}},
                                      "type_filters": {"filters": {"rarity": {"option": "nonunique"}}}}},
                "sort": {"price": "asc"}}
        r = trade.request("POST", f"{trade.API}/search/{league}", json=body).json()
        ids = (r.get("result") or [])[:10]
        if not ids:
            print(f"T{tier}: nothing listed")
            continue
        f = trade.request("GET", f"{trade.API}/fetch/{','.join(ids)}?query={r['id']}").json()
        url = next((x["item"]["icon"] for x in f.get("result") or [] if plain(x["item"].get("icon", ""), tier)), None)
        print(f"T{tier}: {'ok' if url else 'no plain art among the listings'}")
        if url:
            out[str(tier)] = url.split("?")[0]
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"league": league, "icons": out}, fh, indent=1)
        fh.write("\n")
    print(f"{len(out)} tiers -> {OUT}")


if __name__ == "__main__":
    main()
