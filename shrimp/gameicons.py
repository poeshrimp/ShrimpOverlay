"""Which real game icon stands for a mechanic, a map tier or a special map.

Mechanics use the game's own atlas emblems: the atlas passive tree's node icons, cropped from GGG's sprite sheet on
their CDN (positions in assets/data/atlas_icons.json, tools/build_atlas_icons.py). Mechanics the atlas tree has no
emblem for (Delve, Heist ...), maps and special maps point at an item in the trade site's static data
(`engine.static`: lowercase name -> {"id", "image"}). Nothing is drawn or guessed here: no source, no icon."""
from __future__ import annotations

import json
import os
import sys

from .icons import normalize, sprite

# mechanic id (atlas_guide.MECHANICS, trends.MECHANICS, "niche") -> the atlas tree node icon that stands for it
ATLAS_EMBLEMS = {
    "essence": "EssenceNode2", "harvest": "HarvestNode", "breach": "NewBreachNode", "abyss": "AbyssNode1",
    "blight": "BlightNode1", "delirium": "DeliriumNode1", "ritual": "RitualNode1", "ultimatum": "UltimatumNode1",
    "legion": "LegionNode1", "strongbox": "StrongboxNode1", "shrine": "ShrinesNode", "eldritch": "TheCleansingFireNode",
    "betrayal": "JunNode1", "incursion": "AlvaNode", "expedition": "ExpeditionNode1", "mercenaries": "MercNode",
    "ore": "KalguurNode", "settlers": "KalguurNode", "mirage": "MirageNode", "wildwood": "AzmeriForest",
    "bosses": "AtlasUniquemonstersNode", "divination": "AtlasDivinationCards2", "rares": "RareMonstersnode",
    "exiles": "AnarchyNode1", "bestiary": "BestiaryNode1", "sustain": "Mapnode", "niche": "ThreadNode1",
}
_EMBLEMS = None


def _emblem_data():
    global _EMBLEMS
    if _EMBLEMS is None:
        base = getattr(sys, "_MEIPASS", None) or os.path.join(os.path.dirname(__file__), "..")
        try:
            with open(os.path.join(base, "assets", "data", "atlas_icons.json"), encoding="utf-8") as f:
                _EMBLEMS = json.load(f).get("kinds", {})
        except (OSError, ValueError):
            _EMBLEMS = {}
    return _EMBLEMS


def emblem(key):
    """Sprite url of the atlas emblem for a mechanic id, or None."""
    name = ATLAS_EMBLEMS.get(key)
    k = _emblem_data().get("normalActive") or {}
    box = (k.get("icons") or {}).get(name) if name else None
    return sprite(k["sheet"], *box) if box and k.get("sheet") else None

# mechanics without an atlas emblem -> the static item whose art stands for it
MECHANIC_ITEMS = {
    "essence": "deafening essence of contempt",
    "harvest": "vivid crystallised lifeforce",
    "breach": "breach thread",
    "abyss": "abyss thread",
    "blight": "blight thread",
    "delirium": "delirium orb",
    "ritual": "ritual thread",
    "ultimatum": "ultimatum thread",
    "legion": "legion thread",
    "eldritch": "grand eldritch ember",
    "betrayal": "betrayal thread",
    "incursion": "incursion thread",
    "expedition": "expedition thread",
    "bosses": "the maven's writ",
    "divination": "stacked deck",
    "bestiary": "bestiary thread",
    "sustain": "map (tier 16)",
    "delve": "pristine fossil",
    "heist": "rogue's marker",
    "necropolis": "allflame ember of the gilded",
    "settlers": "runegraft of the river",
    "ancestors": "tattoo of the ngamahu firewalker",
}

TIERS = tuple(range(1, 17))
# special maps of the map stash tab: (key, label, static item name)
SPECIAL_MAPS = (("nightmare", "Nightmare", "nightmare map"),
                ("guardian", "Shaper Guardian", "shaper guardian map"),
                ("blighted", "Blighted", "blighted maps"),
                ("ravaged", "Blight-ravaged", "blight-ravaged maps"))
SPECIAL_KEYS = tuple(k for k, _l, _n in SPECIAL_MAPS)


def _image(static, name):
    ent = (static or {}).get(name)
    return normalize(ent["image"]) if isinstance(ent, dict) and ent.get("image") else None


def mechanic(static, key):
    """Icon URL for a mechanic id: its atlas emblem, else a fitting item's art, else None."""
    url = emblem(key)
    if url:
        return url
    name = MECHANIC_ITEMS.get(key)
    return _image(static, name) if name else None


_MAP_ICONS = None


def _map_icons():
    """tier -> plain map art (assets/data/map_icons.json, read from listed maps by tools/build_map_icons.py)."""
    global _MAP_ICONS
    if _MAP_ICONS is None:
        base = getattr(sys, "_MEIPASS", None) or os.path.join(os.path.dirname(__file__), "..")
        try:
            with open(os.path.join(base, "assets", "data", "map_icons.json"), encoding="utf-8") as f:
                _MAP_ICONS = json.load(f).get("icons", {})
        except (OSError, ValueError):
            _MAP_ICONS = {}
    return _MAP_ICONS


_ART = None


def _art():
    """assets/data/base_icons.json (tools/build_base_icons.py): {"icons": base -> url, "uniques": name -> url}."""
    global _ART
    if _ART is None:
        root = getattr(sys, "_MEIPASS", None) or os.path.join(os.path.dirname(__file__), "..")
        try:
            with open(os.path.join(root, "assets", "data", "base_icons.json"), encoding="utf-8") as f:
                data = json.load(f)
            _ART = ({k.lower(): v for k, v in data.get("icons", {}).items()},
                    {k.lower(): v for k, v in data.get("uniques", {}).items()})
        except (OSError, ValueError):
            _ART = ({}, {})
    return _ART


def base_icon(base):
    """CDN art of a base type ('Coral Ring'): what a rare / magic / white item of it shows. None if unknown."""
    return _art()[0].get((base or "").lower())


def unique_icon(name):
    """CDN art of a unique by name ("Acton's Nightmare"). None if unknown."""
    return _art()[1].get((name or "").lower())


def image_params(url):
    """The CDN's image parameters of an item icon URL ({'f': art, 'mm': True, ...}), {} when it has none."""
    import base64
    try:
        seg = (url or "").split("/gen/image/", 1)[1].split("/", 1)[0]
        data = json.loads(base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4)))
        return next(d for d in data if isinstance(d, dict) and "f" in d)
    except Exception:
        return {}


def is_originator(url):
    """True for the Originator-influenced map art ('mm'): the trade site's and poe.ninja's 'Map (Tier N)' pictures
    both carry it, so it must not stand for a plain map."""
    return bool(image_params(url).get("mm"))


def map_tier(static, tier):
    """Icon URL of a plain map of that tier (white / yellow / red art), or None. Never the Originator art."""
    try:
        t = max(1, min(16, int(tier)))
    except (TypeError, ValueError):
        return None
    url = _map_icons().get(str(t))
    if url:
        return url
    url = _image(static, f"map (tier {t})")
    return None if is_originator(url) else url


# the same maps by the names poe.ninja prices them under (it carries a picture where the trade data has none)
NINJA_NAMES = {"nightmare": "Nightmare Map", "guardian": "Shaper Guardian Map", "blighted": "Blighted Map (Tier 16)",
               "ravaged": "Blight-ravaged Map (Tier 16)"}


def special(static, key, ninja=None):
    """Icon URL of a special map: the trade site's item data, else poe.ninja's picture of it, else None."""
    name = next((n for k, _l, n in SPECIAL_MAPS if k == key), None)
    url = _image(static, name) if name else None
    if not url and ninja is not None and key in NINJA_NAMES:
        try:
            url = ninja.icon_for(NINJA_NAMES[key])
        except Exception:
            url = None
    return url


def tier_band(tier) -> str:
    """'white' (T1-5), 'yellow' (T6-10) or 'red' (T11-16) - the colour the game gives the map."""
    t = int(tier)
    return "white" if t <= 5 else "yellow" if t <= 10 else "red"


def tier_from_level(area_level):
    """Map tier from the monster level (T1 = 68 ... T16 = 83, T17 = 84), clamped to 1..17; None when unknown.
    map_tier() draws a T17 with the T16 art (the stash tab has no T17 icon)."""
    try:
        return max(1, min(17, int(area_level) - 67))
    except (TypeError, ValueError):
        return None
