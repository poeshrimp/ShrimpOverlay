"""Trade item database + resolving a parsed clipboard item to a trade entry."""
from __future__ import annotations

import json
import os
import re
import time

import requests

from .config import TMP, VERSION, APP_ID, CONTACT, log

ITEMS_URL = "https://www.pathofexile.com/api/trade/data/items"
DB_PATH = os.path.join(TMP, "items_db.json")
HEADERS = {
    "User-Agent": f"{APP_ID}/{VERSION} ({CONTACT})",
    "Content-Type": "application/json",
    "Accept": "application/json",
}
HTTP = requests.Session()
HTTP.headers.update(HEADERS)

PROP_COLORS = {"Fire Damage": "#e05545", "Cold Damage": "#7db8e8", "Lightning Damage": "#ead85e",
               "Chaos Damage": "#c577d6"}

CLASS_CATEGORY = {"weapon": "weapons", "wand": "weapons", "sword": "weapons", "axe": "weapons", "mace": "weapons",
                  "sceptre": "weapons", "staves": "weapons", "staff": "weapons", "bow": "weapons", "dagger": "weapons",
                  "claw": "weapons", "rune dagger": "weapons", "warstaff": "weapons", "fishing": "weapons",
                  "helmet": "armour", "gloves": "armour", "boots": "armour", "body armour": "armour",
                  "shield": "armour", "quiver": "armour", "amulet": "accessories", "ring": "accessories",
                  "belt": "accessories", "jewel": "jewels", "flask": "flasks", "skill gem": "gems",
                  "support gem": "gems", "map": "maps", "divination card": "cards", "currency": "currency",
                  "stackable currency": "currency"}


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").lower().replace("\u2019", "'")).strip()


def parse_items(payload: dict) -> list[dict]:
    """The trade site's /data/items answer -> our entries. `disc` (discriminator) tells apart transfigured gems
    ("Kinetic Blast of Clustering" = Kinetic Blast + alt_x), the generic "Map", blighted maps and legacy uniques."""
    db = []
    for cat in payload.get("result", []):
        label = (cat.get("label") or "").lower()
        for e in cat.get("entries", []):
            text = e.get("text") or e.get("type") or e.get("name")
            if not text:
                continue
            db.append({"text": text, "name": e.get("name", ""), "type": e.get("type", ""),
                       "unique": bool((e.get("flags") or {}).get("unique")),
                       "category": label, "disc": e.get("disc")})
    return db


def usable_cache(db) -> bool:
    """A cached list from before discriminators were stored would search transfigured gems as the plain gem."""
    return bool(db) and isinstance(db, list) and all("disc" in e for e in db[:50])


def load_item_db(force: bool = False) -> list[dict]:
    from .trade import CATALOGUE_AGE
    db = None
    fresh = os.path.exists(DB_PATH) and time.time() - os.path.getmtime(DB_PATH) < CATALOGUE_AGE
    if not force and os.path.exists(DB_PATH):
        try:
            with open(DB_PATH, encoding="utf-8") as f:
                db = json.load(f)
        except Exception:
            db = None
    if db is not None and fresh and usable_cache(db):
        return db
    try:
        r = HTTP.get(ITEMS_URL, timeout=15)
        r.raise_for_status()
        new = parse_items(r.json())
    except Exception as exc:
        if db:
            log.info("item list refresh failed (%s) - using the older copy", exc)
            return db
        raise
    with open(DB_PATH, "w", encoding="utf-8") as f:
        json.dump(new, f)
    return new


# "Item Class:" line of the clipboard text -> the trade site's category id. Non-unique items are searched by this
# category (plus the "non-unique" rarity), not by their exact base type - the base is already covered by the implicit,
# and an exact base narrows the search so far that rare items return nothing.
TRADE_CATEGORY = {
    "rings": "accessory.ring", "amulets": "accessory.amulet", "belts": "accessory.belt",
    "helmets": "armour.helmet", "body armours": "armour.chest", "gloves": "armour.gloves", "boots": "armour.boots",
    "shields": "armour.shield", "quivers": "armour.quiver", "bows": "weapon.bow", "claws": "weapon.claw",
    "daggers": "weapon.dagger", "rune daggers": "weapon.runedagger", "one hand axes": "weapon.oneaxe",
    "one hand maces": "weapon.onemace", "one hand swords": "weapon.onesword",
    "thrusting one hand swords": "weapon.onesword", "sceptres": "weapon.sceptre", "staves": "weapon.staff",
    "two hand axes": "weapon.twoaxe", "two hand maces": "weapon.twomace", "two hand swords": "weapon.twosword",
    "wands": "weapon.wand", "warstaves": "weapon.warstaff", "fishing rods": "weapon.rod",
    "jewels": "jewel", "abyss jewels": "jewel.abyss",
    "flasks": "flask", "life flasks": "flask", "mana flasks": "flask", "hybrid flasks": "flask",
    "utility flasks": "flask", "tinctures": "tincture", "trinkets": "accessory.trinket",
    "heist brooches": "heistequipment.heistreward", "heist cloaks": "heistequipment.heistutility",
    "heist tools": "heistequipment.heisttool", "heist gear": "heistequipment.heistweapon",
    "contracts": "heistmission.contract", "heist contracts": "heistmission.contract",
    "blueprints": "heistmission.blueprint", "heist blueprints": "heistmission.blueprint",
}


def trade_category(item_class: str, base: str = "") -> str | None:
    """Trade category id for a clipboard item class (None when the item is not searched by category)."""
    if "cluster jewel" in norm(base):
        return "jewel.cluster"
    return TRADE_CATEGORY.get(norm(item_class))


def category_for_class(item_class: str) -> str:
    c = norm(item_class)
    for key, cat in CLASS_CATEGORY.items():
        if key in c:
            return cat
    return ""


class ItemIndex:
    def __init__(self, db: list[dict]):
        self.db = db
        self.by_text, self.by_name, self.by_type = {}, {}, {}
        for e in db:
            self.by_text.setdefault(norm(e["text"]), []).append(e)
            if e.get("name"):
                self.by_name.setdefault(norm(e["name"]), []).append(e)
            if e.get("type"):
                self.by_type.setdefault(norm(e["type"]), []).append(e)
        # longest base types first, for magic items ("Stout Axe of the Gods")
        self._bases = sorted((k for k, v in self.by_type.items() if any(not x.get("unique") for x in v)),
                             key=len, reverse=True)

    def uniques_on(self, base: str) -> list[dict]:
        """Every unique that drops on this base type (one entry per name): what an unidentified unique can be."""
        out, seen = [], set()
        for e in self.by_type.get(norm(base), []):
            if e.get("unique") and e.get("name") and norm(e["name"]) not in seen:
                seen.add(norm(e["name"]))
                out.append(e)
        return sorted(out, key=lambda e: e["name"])

    def resolve(self, p: dict):
        """Parsed clipboard item -> (trade entry | None, how)."""
        rar = (p.get("rarity") or "").lower()
        base, name = p.get("base") or "", p.get("name") or ""
        cat_hint = category_for_class(p.get("item_class", ""))
        is_map = (p.get("item_class") or "").lower() == "maps"
        if rar == "unique" and name.startswith("Foulborn "):
            name = name[len("Foulborn "):]                    # a Foulborn unique is listed under its own name
        if (p.get("item_class") or "").lower() == "viscera":
            plain = re.sub(r"^(Lesser|Greater) ", "", base)        # one trade type for every tier of a body part
            if plain != base and self.by_type.get(norm(plain)):
                hits = [e for e in self.by_type[norm(plain)] if not e.get("unique")]
                if hits:
                    return dict(hits[0]), "viscera tier"
        if is_map:
            base = re.sub(r"\s*\(Tier \d+\)$", "", base)          # 'Map (Tier 16)' -> 'Map'
            base = re.sub(r"^(Blighted|Blight-ravaged) ", "", base)  # searched as a Map with the blighted filter

        if rar == "unique" and name:
            cands = [e for e in self.by_name.get(norm(name), []) if e.get("unique")]
            if cands:
                same = [e for e in cands if norm(e.get("type")) == norm(base)]
                return dict((same or cands)[0]), "unique"
        if rar in ("currency", "gem", "divination card", "normal", "quest item") or (rar == "unique" and not name):
            for key in (name, base):
                for e in self.by_text.get(norm(key), []):
                    if not e.get("unique"):
                        return dict(e), "exact"
            for e in self.by_type.get(norm(base), []):
                return dict(e), "exact"
        if base:
            hits = [e for e in self.by_type.get(norm(base), []) if not e.get("unique")]
            if hits:
                return dict(hits[0]), "base"
            hits = self.by_text.get(norm(base), [])
            if hits:
                return dict(hits[0]), "base"
        if rar == "magic" and (name or base):
            line = norm(name or base)
            for b in self._bases:
                if b in line:
                    ents = [e for e in self.by_type[b] if not e.get("unique")]
                    if cat_hint:
                        ents = [e for e in ents if e.get("category") == cat_hint] or ents
                    if ents:
                        return dict(ents[0]), "magic"
        # a map by its old area name ('Strand Map') or any other plain map: the trade site's generic "Map"
        if is_map and base.endswith("Map"):
            gen = [e for e in self.by_type.get("map", []) if e.get("disc") == "map" or not e.get("unique")]
            if gen:
                return dict(gen[0]), "map"
        # unique we do not know by name: price it as its base
        if rar == "unique":
            for e in self.by_type.get(norm(base), []):
                return dict(e), "unique-unknown"
        return None, "unknown"
