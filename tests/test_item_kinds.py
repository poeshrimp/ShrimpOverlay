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
         {"id": "explicit.pen", "text": "Damage Penetrates #% Fire Resistance", "group": "Explicit"},
         {"id": "implicit.stun", "text": "#% increased Stun Threshold", "group": "Implicit"},
         {"id": "sanctum.guards", "text": "Guards impact #% increased Resolve", "group": "Sanctum"},
         {"id": "explicit.fee", "text": "#% increased Hiring Fee of Rogues", "group": "Explicit"},
         {"id": "explicit.charges", "text": "#% increased Flask Charges gained", "group": "Explicit"}]
DB = [{"text": "Pyre Support", "name": "", "type": "Pyre Support", "unique": False, "category": "gems", "disc": None},
      {"text": "Deafening Essence of Greed", "name": "", "type": "Deafening Essence of Greed", "unique": False,
       "category": "currency", "disc": None},
      {"text": "The Doctor", "name": "", "type": "The Doctor", "unique": False, "category": "cards", "disc": None},
      {"text": "Scout's Bow", "name": "", "type": "Scout's Bow", "unique": False, "category": "viscera",
       "disc": None},
      {"text": "Justicar's Helm", "name": "", "type": "Justicar's Helm", "unique": False, "category": "viscera",
       "disc": None},
      {"text": "Farric Wolf Alpha", "name": "", "type": "Farric Wolf Alpha", "unique": False,
       "category": "itemised monsters", "disc": None}]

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

    def test_an_unread_line_offers_its_rolled_number_not_the_range(self):
        self.eng.stat_idx = StatIndex([{"id": "explicit.cur", "text": "Unique Boss drops # additional Currency Items",
                                        "group": "Explicit"}])
        self.eng.item_idx = items.ItemIndex([{"text": "Map", "name": "", "type": "Map", "category": "maps",
                                              "disc": "map"}])
        st = self.state("Item Class: Maps\nRarity: Rare\nDoom Trail\nMap (Tier 16)\n--------\nItem Level: 83\n"
                        "--------\nUnique Boss drops 12(10-15) additional Scarabs of Doom\n--------\n"
                        "Travel to a Map of this tier or lower by using this in a personal Map Device.\n")
        info = [u for u in st["unmatched_info"] if "Scarabs" in u["text"]]
        self.assertEqual(info[0]["nums"], [12])                    # "12(10-15)" was offered as 1212.5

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

    def test_property_blocks_are_not_modifiers(self):
        flask = ("Item Class: Hybrid Flasks\nRarity: Magic\nEnduring Sacred Hybrid Flask\n--------\n"
                 "Recovers 490 (augmented) Life over 5 Seconds\nRecovers 136 Mana over 5 Seconds\n"
                 "Consumes 18 (augmented) of 40 Charges on use\n--------\nItem Level: 80\n")
        tincture = ("Item Class: Tinctures\nRarity: Magic\nIronwood Tincture\n--------\n"
                    "Inflicts Mana Burn every 1.14 Seconds\n10 Second Cooldown when Deactivated\n--------\n"
                    "Item Level: 80\n")
        tool = ("Item Class: Heist Tools\nRarity: Normal\nMaster Lockpick\n--------\nRequirements:\n"
                "Level 5 in Lockpicking\n--------\nItem Level: 84\n")
        blueprint = ("Item Class: Blueprints\nRarity: Normal\nBlueprint: Mansion\n--------\nArea Level: 72\n"
                     "Wings Revealed: 1/2\nAlert Level Reduction: +6% (augmented)\n--------\nItem Level: 72\n")
        amap = ("Item Class: Maps\nRarity: Normal\nMap (Tier 1)\n--------\nAtlas Drops: +81% (augmented)\n"
                "--------\nItem Level: 63\n--------\nMonster Level: 68\n")
        for text in (flask, tincture, tool, blueprint, amap):
            self.assertEqual(itemtext.parse(text)["mods"], [], text[:40])

    def test_beast_lines_are_the_beast(self):
        st = self.state("Item Class: Stackable Currency\nRarity: Rare\nBlueeyes\nFarric Wolf Alpha\n--------\n"
                        "Item Level: 83\n--------\nSpectral Swipe\n"
                        "10% chance not to be consumed when sacrificed at the Blood Altar\n")
        self.assertEqual(([r for r in st["rows"] if r.get("kind") == "stat"], st["unmatched"]), ([], []))

    def test_wickerman_part_tier_is_searched_under_its_one_trade_type(self):
        text = ("Item Class: Viscera\nLesser Justicar's Helm\n--------\nHead\n--------\nItem Level: 41\n"
                "--------\n22% increased Stun Threshold\n")
        p = itemtext.parse(text)
        item, how = self.eng.item_idx.resolve(p)
        self.assertEqual((item["type"], how), ("Justicar's Helm", "viscera tier"))
        st = self.eng.build_state(p, item, how)
        self.assertEqual([(r["id"], r["enabled"]) for r in st["rows"] if r.get("kind") == "stat"],
                         [("implicit.stun", True)])

    def test_wordings_the_game_data_has_no_trade_stat_for(self):
        idx = self.eng.stat_idx
        m = idx.match("Guards impact 4% reduced Resolve")
        self.assertEqual((m["id"], m["value"]), ("sanctum.guards", -4))
        m = idx.match("11% reduced Hiring Fee")
        self.assertEqual((m["id"], m["value"]), ("explicit.fee", -11))
        m = idx.match("Players have 11% increased Flask Charges gained")
        self.assertEqual((m["id"], m["value"]), ("explicit.charges", 11))


class ProbeFindings(unittest.TestCase):
    """What the live probe of real listings turned up."""

    def test_fixed_numbers_in_a_wording_are_not_the_roll(self):
        idx = StatIndex([
            {"id": "explicit.aoe", "text": "#% increased Area of Effect per 25 Rampage Kills", "group": "Explicit"},
            {"id": "explicit.frenzy", "text": "Gain a Frenzy Charge on every 50th Rampage Kill", "group": "Explicit"},
            {"id": "explicit.chain", "text": "Projectiles have #% chance to Chain, up to a maximum of 20%",
             "group": "Explicit"},
            {"id": "explicit.adds", "text": "Adds # to # Fire Damage", "group": "Explicit"}])
        self.assertEqual(idx.match("2% increased Area of Effect per 25 Rampage Kills")["value"], 2)
        self.assertIsNone(idx.match("Gain a Frenzy Charge on every 50th Rampage Kill")["value"])
        self.assertEqual(idx.match("Projectiles have 4% chance to Chain, up to a maximum of 20%")["value"], 4)
        self.assertEqual(idx.match("Adds 10 to 20 Fire Damage")["value"], 15)

    def test_a_site_hash_that_stands_for_words(self):
        """Poorjoy's Asylum: 'Unique Boss drops 12(10-15) additional Rare Two Hand Axes' is the site's
        'Unique Boss drops # additional Rare #' - the last # is the item class in words, the value is 12."""
        idx = StatIndex([
            {"id": "explicit.stat_2343216207", "text": "Unique Boss drops # additional Rare #", "group": "Explicit"},
            {"id": "explicit.stat_1733969225", "text": "Unique Boss drops # additional Currency Items",
             "group": "Explicit"},
            {"id": "explicit.lvl", "text": "Cannot roll Modifiers with Required Level above #", "group": "Explicit"}])
        m = idx.match("Unique Boss drops 12(10-15) additional Rare Two Hand Axes")
        self.assertEqual((m["id"], m["value"]), ("explicit.stat_2343216207", 12))
        self.assertEqual(idx.match("Unique Boss drops 3 additional Currency Items")["id"], "explicit.stat_1733969225")
        self.assertIsNone(idx.match("Cannot roll Modifiers with Required Level above forty", fuzzy=False))  # a number

    def test_increased_on_a_trade_stat_written_as_reduced_is_negative(self):
        idx = StatIndex([{"id": "explicit.stat_644456512", "text": "#% reduced Flask Charges used",
                          "group": "Explicit"}])
        from shrimp.statmatch import norm_stat
        idx.set_aliases({norm_stat("1% increased Flask Charges used"): [["stat_644456512", False, False]],
                         norm_stat("1% reduced Flask Charges used"): [["stat_644456512", True, False]]})
        self.assertEqual(idx.match("18% increased Flask Charges used")["value"], -18)
        self.assertEqual(idx.match("18% reduced Flask Charges used")["value"], 18)

    def test_flavour_text_gets_no_guess_and_typos_still_resolve(self):
        import time as _t
        stats = [{"id": f"explicit.s{i}", "text": f"+# to maximum Life per {i} Strength", "group": "Explicit"}
                 for i in range(3000)] + [{"id": "explicit.life", "text": "+# to maximum Life", "group": "Explicit"}]
        idx = StatIndex(stats)
        t = _t.perf_counter()
        self.assertIsNone(idx.match("Mundus noster cecidit. Daemones ubique sunt. Librum"))
        self.assertLess(_t.perf_counter() - t, 0.5)               # a catalogue scan took seconds per such line
        self.assertEqual(idx.match("+10 to maximun Lfe")["id"], "explicit.life")
        self.assertEqual(idx.match("+10 to maxinum Lifee")["id"], "explicit.life")   # every word misspelt

    def test_vaal_gem_is_named_by_its_own_block(self):
        text = ("Item Class: Skill Gems\nRarity: Gem\nIce Shot\n--------\nAttack, Vaal, Bow\nLevel: 1\n--------\n"
                "Fires an arrow.\n--------\nVaal Ice Shot\n--------\nSouls Per Use: 40\n--------\nCorrupted\n")
        self.assertEqual(itemtext.parse(text)["base"], "Vaal Ice Shot")
        plain = text.replace("Vaal Ice Shot\n--------\n", "")
        self.assertEqual(itemtext.parse(plain)["base"], "Ice Shot")
        renamed = text.replace("Ice Shot", "Purity of Lightning").replace("Vaal Purity", "Vaal Impurity")
        self.assertEqual(itemtext.parse(renamed)["base"], "Vaal Impurity of Lightning")

    def test_synthesised_base_is_the_plain_base_with_the_flag(self):
        p = itemtext.parse("Item Class: Rings\nRarity: Rare\nPain Twirl\nSynthesised Iron Ring\n--------\n"
                           "Item Level: 83\n--------\n+49 to Strength\n--------\nSynthesised Item\n")
        self.assertEqual(p["base"], "Iron Ring")
        self.assertIn("synthesised", p["flags"])

    def test_beasts_are_looked_up_on_poe_ninja(self):
        from shrimp import ninja
        self.assertEqual(ninja.NinjaStore.type_for_category(None, "itemised monsters", False), "Beast")

    def test_probe_tags_a_shared_wording_once(self):
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
        import item_sweep
        rec = {"text": "Rarity: Unique\nX\nY\n--------\n45% increased Stun Duration on Enemies\n--------\n"
                       "45% increased Stun Duration on Enemies\nLevel 10 ​Additional Accuracy Support",
               "mods": {"implicitMods": ["45% increased Stun Duration on Enemies",
                                         "Level 10 [SupportAdditionalAccuracy::10|Additional Accuracy Support]"]}}
        lines = item_sweep.game_text(rec).splitlines()
        self.assertEqual([ln.endswith("(implicit)") for ln in lines[4:]], [True, False, False, True])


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

    def test_bulk_offers_at_the_1c_floor_are_not_bait(self):
        offers = [{"amount": a, "currency": "chaos", "stock": n}
                  for a, n in ((1, 1), (1, 4), (1, 13), (1, 1), (3, 32), (5, 11), (5, 2), (5, 3), (6, 9))]
        self.assertEqual(trade.valuation(offers, self.RATES, bait=False)["realistic"], 1)   # 19 to be had at 1c
        self.assertEqual(trade.valuation(offers, self.RATES)["floor"], 3)        # item listings: the bait rule
        lone = [{"amount": 1, "currency": "chaos", "stock": 2}] + offers[4:]
        self.assertEqual(trade.valuation(lone, self.RATES, bait=False)["realistic"], 3)    # 2 cheap ones: not it

    def test_bulk_is_priced_at_poe_ninja_even_when_whispers_ask_more(self):
        class UI:
            def post(self, fn, *a): fn(*a)
            def __getattr__(self, n): return lambda *a, **k: None
        eng = engine.Engine({"hotkeys": {"check": "ctrl+d"}, "ninja_refresh_minutes": 60}, UI())
        res = {"listings": [{"amount": 1.0, "currency": "chaos", "stock": 5}], "total": 1}
        out = eng._finish(dict(res), self.RATES, "bulk exchange", {"ninja": {"chaos": 0.03}})
        v = out["valuation"]
        self.assertEqual((v["realistic"], v["trade_realistic"], v["ninja_led"]), (0.03, 1.0, True))
        out = eng._finish(dict(res), self.RATES, "bulk exchange", {"ninja": None})
        self.assertNotIn("ninja_led", out["valuation"])          # no poe.ninja price: the offers' own

    def test_nobody_selling_for_chaos_asks_divine(self):
        def q(lg, w, have):
            return ({"id": "c", "total": 0, "result": {}}, []) if have == "chaos" else self.offers(have)
        with mock.patch.object(trade, "_exchange_offers", side_effect=q):
            res = trade.exchange_prices("L", "x", self.RATES)
        self.assertEqual(res["id"], "d")
        self.assertEqual(len(res["listings"]), 2)


if __name__ == "__main__":
    unittest.main()
