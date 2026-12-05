"""Tiers and roll ranges from the item text (the game copies '+77(70-79)' and '(Tier: 4)' since 3.29): where a roll
sits in its tier's range, T1-T2 modifiers ticked on rares, unique minimums kept inside the roll's own range."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import samples as S
from shrimp import itemtext, items
from shrimp.filters import build_filters, roll_position, roll_range, unique_min

RARE = """Item Class: Rings
Rarity: Rare
Doom Loop
Coral Ring
--------
Item Level: 84
--------
{ Prefix Modifier "Rotund" (Tier: 3) — Life }
+72(70-79) to maximum Energy Shield
{ Suffix Modifier "of Ephij" (Tier: 1) — Elemental, Lightning, Resistance }
+46(46-48)% to Lightning Resistance
{ Suffix Modifier "of the Falcon" (Tier: 4) — Attribute }
+35(33-37) to Dexterity
"""
LOW = RARE.replace("(Tier: 1)", "(Tier: 5)")


class Parse(unittest.TestCase):
    def test_rolls_per_number(self):
        self.assertEqual(itemtext.rolls("+77(70-79) to maximum Life"), [(77.0, 70.0, 79.0)])
        self.assertEqual(itemtext.rolls("Adds 10(8-12) to 20(18-22) Fire Damage"), [(10, 8, 12), (20, 18, 22)])
        self.assertEqual(itemtext.rolls("-10(-15--5)% to Cold Resistance"), [(-10, -15, -5)])
        self.assertEqual(itemtext.rolls("+1 to Level of Socketed Gems"), [])
        p = itemtext.parse(S.ADVANCED)
        hale = next(m for m in p["mods"] if "maximum Life" in m["text"] and m["kind"] == "explicit")
        self.assertEqual((hale["tier"], hale["rolls"]), (4, [(77.0, 70.0, 79.0)]))


class Rolls(unittest.TestCase):
    def test_position_in_the_tier_range(self):
        self.assertEqual(roll_position([(77, 70, 79)]), 78)
        self.assertEqual(roll_position([(79, 70, 79)]), 100)
        self.assertEqual(roll_position([(10, 8, 12), (22, 18, 22)]), 75)   # 'Adds # to #': averaged
        self.assertEqual(roll_position([(-5, -15, -5)]), 100)
        self.assertIsNone(roll_position([(5, 5, 5)]))                        # nothing to roll
        self.assertIsNone(roll_position([]))
        self.assertEqual(roll_range([(10, 8, 12), (20, 18, 22)]), (15, 13, 17))

    def test_unique_minimum_stays_inside_the_range(self):
        self.assertEqual(unique_min(30, [(30, 25, 30)]), 30)                 # perfect: search perfect ones
        self.assertEqual(unique_min(140, [(140, 100, 150)]), 135)            # roll - 10% of the range
        self.assertEqual(unique_min(101, [(101, 100, 150)]), 100)            # never below what can roll
        self.assertEqual(unique_min(1.6, [(1.6, 1.2, 1.8)]), 1.54)
        self.assertEqual(unique_min(50, []), 45)                              # no range: 90% as before
        self.assertIsNone(unique_min(None, []))


class Defaults(unittest.TestCase):
    def setUp(self):
        from test_core import EngineFlow
        from shrimp.statmatch import StatIndex
        EngineFlow.setUp(self)
        self.eng.stat_idx = StatIndex([
            {"id": "explicit.es", "text": "+# to maximum Energy Shield", "group": "Explicit"},
            {"id": "explicit.lit", "text": "+#% to Lightning Resistance", "group": "Explicit"},
            {"id": "explicit.dex", "text": "+# to Dexterity", "group": "Explicit"}])
        self.eng.pseudo = {}
        self.eng.item_idx = items.ItemIndex([{"text": "Coral Ring", "name": "", "type": "Coral Ring", "unique": False,
                                              "category": "accessories", "disc": None}])

    def rows(self, text):
        p = itemtext.parse(text)
        st = self.eng.build_state(p, *self.eng.item_idx.resolve(p))
        return {r["id"]: r for r in st["rows"] if r["kind"] == "stat"}

    def test_top_tiers_ticked_others_not(self):
        rows = self.rows(RARE)
        self.assertTrue(rows["explicit.lit"]["enabled"])                     # T1
        self.assertFalse(rows["explicit.es"]["enabled"])                     # T3, even with a decent roll
        self.assertFalse(rows["explicit.dex"]["enabled"])                    # T4
        es = rows["explicit.es"]
        self.assertEqual((es["tier"], es["roll_pct"], es["roll_src"], es["range"]), (3, 22, "tier", (72, 70, 79)))

    def test_no_top_tier_falls_back_to_the_best_rolls(self):
        rows = self.rows(LOW)
        on = sorted(i for i, r in rows.items() if r["enabled"])
        self.assertEqual(len(on), 2)                                          # never nothing at all
        self.assertEqual(on, ["explicit.dex", "explicit.es"])                 # dex rolls 50%, ES 22%, lightning 0%

    def test_without_tiers_the_old_rules_apply(self):
        plain = "\n".join(l for l in RARE.splitlines() if not l.startswith("{"))
        plain = plain.replace("(70-79)", "").replace("(46-48)", "").replace("(33-37)", "")
        rows = self.rows(plain)
        self.assertTrue(all(r["tier"] is None and r["roll_src"] != "tier" for r in rows.values()))
        self.assertEqual(sum(r["enabled"] for r in rows.values()), 2)

    def test_a_top_tier_inside_a_combined_total_ticks_the_total(self):
        from shrimp import trade
        from shrimp.statmatch import StatIndex
        stats = [{"id": "explicit.dex", "text": "+# to Dexterity", "group": "Explicit"},
                 {"id": "explicit.life", "text": "+# to maximum Life", "group": "Explicit"},
                 {"id": "explicit.chaos", "text": "+#% to Chaos Resistance", "group": "Explicit"},
                 {"id": "explicit.lit", "text": "+#% to Lightning Resistance", "group": "Explicit"},
                 {"id": "pseudo.dex", "text": "+# total to Dexterity", "group": "Pseudo"},
                 {"id": "pseudo.life", "text": "+# total maximum Life", "group": "Pseudo"},
                 {"id": "pseudo.ele", "text": "+#% total Elemental Resistance", "group": "Pseudo"},
                 {"id": "pseudo.chaos", "text": "+#% total to Chaos Resistance", "group": "Pseudo"}]
        self.eng.stat_idx = StatIndex(stats)
        self.eng.pseudo = trade.pseudo_lookup(stats)
        self.eng.item_idx = items.ItemIndex([{"text": "Apothecary's Gloves", "name": "", "type": "Apothecary's Gloves",
                                              "unique": False, "category": "armour", "disc": None}])
        p = itemtext.parse(S.RARE_GLOVES_ADV)
        st = self.eng.build_state(p, *self.eng.item_idx.resolve(p))
        by = {r.get("id"): r for r in st["rows"]}                           # equipment rows have no stat id
        self.assertTrue(by["explicit.dex"]["folded"])
        self.assertTrue(by["pseudo.dex"]["enabled"])                         # holds the T2 dexterity
        self.assertTrue(by["pseudo.chaos"]["enabled"])                       # holds the T1 chaos resistance
        self.assertFalse(by["explicit.life"]["enabled"])                     # T5
        self.assertFalse(any("_src" in r for r in st["rows"]))               # internal links never leak

    def test_unique_rows_get_range_minimums(self):
        item = {"unique": True, "name": "X", "category": "accessories"}
        m = {"id": "explicit.life", "text": "+# to maximum Life", "value": 140, "group": "Explicit", "norm": "",
             "rolls": [(140, 100, 150)], "tier": None}
        rows = build_filters(item, [m], {}, rarity="unique")
        self.assertEqual((rows[0]["min_default"], rows[0]["roll_pct"], rows[0]["enabled"]), (135, 80, True))


class Labels(unittest.TestCase):
    def test_roll_and_tier_labels(self):
        import stub_tk
        stub_tk.install()
        from shrimp.ui.tab_price import roll_label, tier_label
        self.assertEqual(roll_label({"roll_pct": 100, "roll_src": "tier"}), "perfect")
        self.assertEqual(roll_label({"roll_pct": 78, "roll_src": "tier"}), "78%")
        self.assertEqual(tier_label({"tier_text": 'T4 "Hale"', "range": (77, 70, 79)}), 'T4 "Hale"  70–79')
        self.assertEqual(tier_label({"tier_text": None, "range": (1.5, 1.2, 1.8)}), "1.2–1.8")
        self.assertEqual(tier_label({"tier_text": None, "range": None}), "")


if __name__ == "__main__":
    unittest.main()
