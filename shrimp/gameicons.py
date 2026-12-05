"""Which real game icon stands for a mechanic, a map tier or a special map.

Everything points at an item in the trade site's static data (`engine.static`: lowercase name -> {"id", "image"}), so the
art comes from the game's CDN; nothing is drawn or guessed here. A mechanic without a fitting item has no icon (the UI
then shows none, never a made-up one)."""
from __future__ import annotations

from .icons import normalize

# mechanic id (atlas_guide.MECHANICS and trends.MECHANICS) -> the static item whose art stands for it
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
    """Icon URL for a mechanic id, or None."""
    name = MECHANIC_ITEMS.get(key)
    return _image(static, name) if name else None


def map_tier(static, tier):
    """Icon URL of a plain map of that tier (white / yellow / red art), or None."""
    try:
        t = max(1, min(16, int(tier)))
    except (TypeError, ValueError):
        return None
    return _image(static, f"map (tier {t})")


def special(static, key):
    name = next((n for k, _l, n in SPECIAL_MAPS if k == key), None)
    return _image(static, name) if name else None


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
