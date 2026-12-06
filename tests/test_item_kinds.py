"""Item kinds that are priced as a whole (gems, essences, cards), bulk-exchange prices, rare base pictures, items
without a rarity line (the Wickerman's body parts), the mercenary level."""
import base64, json, os, sys, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import stub_tk  # noqa: F401
import samples_types as ST
from shrimp import engine, items, itemtext, trade
from shrimp.statmatch import StatIndex

STATS = [{"id": "explicit.life", "text": "+# to maximum Life", "group": "Explicit"},
         {"id": "explicit.conv", "text": "#% of Physical Damage Converted to Fire Damage", "group": "Explicit"},
         {"id": "explicit.pen", "text": "Damage Penetrates #% Fire Resistance", "group": "Explicit"}]
DB = [{"text": "Pyre Support", "name": "", "type": "Pyre Support", "unique": False, "category": "gems", "disc": None},
      {"text": "Deafening Essence of Greed", "name": "", "type": "Deafening Essence of Greed", "unique": False,
       "category": "currency", "disc": None},
      {"text": "The Doctor", "name": "", "type": "The Doctor", "unique": False, "category": "cards", "disc": None},
      {"text": "Scout's Bow", "name": "", "type": "Scout's Bow", "unique": False, "category": "viscera",
       "disc": None}]

PYRE = """Item Class: Support Gems
Rarity: Gem
Pyre Support
--------
Fire, Support
Level: 1
Cost & Reservation Multiplier: 130%
Attack Damage: 220% of base
--------
Requirements:
Level: 72
--------
Supports attack skills
--------
100% of Physical Damage Converted to Fire Damage
Cover Enemies in Ash on Hit
"""

WICKER = """Item Class: Viscera
Scout's Bow
Upper Limb
--------
Damage Penetrates 8% Fire Resistance
--------
Take this to the Wickerman in a town or hideout to attach it.
"""


def icon(art):
    seg = base64.urlsafe_b64encode(json.dumps([25, 14, {"f": art, "scale": 1}]).encode()).decode().rstrip("=")
    return f"https://web.poecdn.com/gen/image/{seg}/abc/x.png"


class Kinds(unittest.TestCase):
    def setUp(self):
        class UI:
            def post(self, fn, *a): fn(*a)
            def __getattr__(self, n): return lambda *a, **k: None
        self.eng = engine.Engine({"hotkeys": {"check": "ctrl+d"}, "ninja_refresh_minutes": 60, "listings_fetch": 10},
                                 UI())
        self.eng.stat_idx = StatIndex(STATS)
        self.eng.pseudo = trade.pseudo_lookup(STATS)
        self.eng.item_idx = items.ItemIndex(DB)

    def state(self, text):
        p = itemtext.parse(text)
        item, how = self.eng.item_idx.resolve(p)
        return self.eng.build_state(p, item, how)

    def test_gem_essence_card_lines_are_not_modifiers(self):
        for text in (PYRE, ST.ESSENCE, ST.DIV_CARD):
            st = self.state(text)
            self.assertEqual([r for r in st["rows"] if r.get("kind") == "stat"], [], text[:40])
            self.assertEqual(st["unmatched"], [])
            self.assertEqual(st["unmatched_info"], [])

    def test_wickerman_part_without_rarity_line(self):
        p = itemtext.parse(WICKER)
        self.assertTrue(p["ok"], p["error"])
        self.assertEqual((p["base"], p["rarity"]), ("Scout's Bow", "Normal"))
        self.assertEqual([m["text"] for m in p["mods"]], ["Damage Penetrates 8% Fire Resistance"])
        st = self.state(WICKER)
        self.assertEqual(st["category"], "viscera")
        self.assertEqual([r["id"] for r in st["rows"] if r.get("kind") == "stat"], ["explicit.pen"])

    def test_plain_text_is_still_refused(self):
        self.assertFalse(itemtext.parse("hello\nworld")["ok"])

    def test_mercenary_level_is_a_property(self):
        p = itemtext.parse("Item Class: Mercenary Warrants\nRarity: Normal\nMercenary Warrant\n--------\n"
                           "Mercenary Level: 72\n")
        self.assertEqual((p["props"].get("Mercenary Level"), p["mods"]), ("72", []))

    def test_rare_picture_is_the_art_most_listings_share(self):
        st = {"item": {"type": "Onyx Amulet"}, "parsed": {"base": "Onyx Amulet"}, "rarity": "rare"}
        skin, plain = icon("2DItems/Amulets/Skins/Skull"), icon("2DItems/Amulets/Onyx")
        res = {"listings": [{"icon": skin, "base": "Onyx Amulet"}, {"icon": plain, "base": "Onyx Amulet"},
                            {"icon": plain, "base": "Onyx Amulet"}, {"icon": icon("x/Jade"), "base": "Jade Amulet"}]}
        self.assertEqual(self.eng._listing_icon(st, res), plain)
        only_skin = {"listings": [{"icon": skin, "base": "Onyx Amulet"}]}
        self.assertEqual(self.eng._listing_icon(st, only_skin), plain)          # one skin does not replace it


class Exchange(unittest.TestCase):
    RATES = {"chaos": 1.0, "divine": 190.0}

    def offers(self, have):
        if have == "chaos":
            return {"id": "c", "total": 2, "result": {"a": 1}}, [
                {"amount": 0.35, "currency": "chaos", "stock": 40}, {"amount": 0.3, "currency": "chaos", "stock": 9}]
        return {"id": "d", "total": 3, "result": {"b": 1}}, [
            {"amount": 1.0, "currency": "divine", "stock": 1}, {"amount": 0.004, "currency": "divine", "stock": 300}]

    def test_cheap_item_asks_chaos_only_and_sorts_by_value(self):
        with mock.patch.object(trade, "_exchange_offers", side_effect=lambda lg, w, have: self.offers(have)) as q:
            res = trade.exchange_prices("L", "clear-oil", self.RATES)
        self.assertEqual([c.args[2] for c in q.call_args_list], ["chaos"])
        self.assertEqual([o["amount"] for o in res["listings"]], [0.3, 0.35])

    def test_dear_item_adds_divine_offers_by_their_chaos_value(self):
        with mock.patch.object(trade, "_exchange_offers", side_effect=lambda lg, w, have: self.offers(have)):
            res = trade.exchange_prices("L", "x", self.RATES, dear=True)
        self.assertEqual([(o["amount"], o["currency"]) for o in res["listings"][:3]],
                         [(0.3, "chaos"), (0.35, "chaos"), (0.004, "divine")])   # 0.76c - '1 divine' is last
        self.assertEqual(res["listings"][-1]["amount"], 1.0)
        self.assertEqual(res["total"], 5)

    def test_nobody_selling_for_chaos_asks_divine(self):
        def q(lg, w, have):
            return ({"id": "c", "total": 0, "result": {}}, []) if have == "chaos" else self.offers(have)
        with mock.patch.object(trade, "_exchange_offers", side_effect=q):
            res = trade.exchange_prices("L", "x", self.RATES)
        self.assertEqual(res["id"], "d")
        self.assertEqual(len(res["listings"]), 2)


if __name__ == "__main__":
    unittest.main()
