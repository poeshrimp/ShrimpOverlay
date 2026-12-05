"""Thaumaturgic Dust: the formula, the bundled table and the Dust view's ranking."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402
from shrimp import dust as D
from shrimp import watch as W


def rec(name, mean, group="belts", cat="accessory", w=1, h=1):
    return W.norm({"id": hash(name) % 9999, "name": name, "group": group, "mean": mean, "history": [mean] * 7,
                   "width": w, "height": h, "activeListingCount": 30}, cat)


VALUES = {"Cheap Belt": 10.0, "Dear Belt": 100.0, "Big Armour": 30.0, "Headhunter": 891.16}


class Formula(unittest.TestCase):
    def test_full_value_at_item_level_84_and_above(self):
        self.assertEqual(D.dust(10), 10 * 125 * 20)
        self.assertEqual(D.dust(10, ilvl=86), D.dust(10, ilvl=84))

    def test_item_level_steps_and_clamp(self):
        self.assertEqual(D.dust(10, ilvl=83), 10 * 125 * 19)
        self.assertEqual(D.dust(10, ilvl=65), 10 * 125 * 1)
        self.assertEqual(D.dust(10, ilvl=40), D.dust(10, ilvl=65))       # below 65 counts as 65

    def test_quality_and_influence_add_percent(self):
        self.assertEqual(D.dust(10, quality=20), round(10 * 125 * 20 * 1.4))
        self.assertEqual(D.dust(10, influences=2), 10 * 125 * 20 * 2)

    def test_foulborn_copies_use_the_unique_value(self):
        self.assertEqual(D.base_value("Foulborn Headhunter", VALUES), 891.16)
        self.assertIsNone(D.base_value("Nothing Like It", VALUES))


class Table(unittest.TestCase):
    def test_bundled_table_loads_and_is_sane(self):
        vals = D.table()
        self.assertGreater(len(vals), 1000)
        self.assertTrue(all(isinstance(v, (int, float)) and v > 0 for v in vals.values()))
        self.assertIn("Headhunter", vals)

    def test_missing_or_broken_file_gives_empty_table(self):
        self.assertEqual(D.table(os.path.join(tempfile.gettempdir(), "no-such-dust.json")), {})
        p = os.path.join(tempfile.mkdtemp(), "bad.json")
        with open(p, "w") as f:
            f.write("{not json")
        self.assertEqual(D.table(p), {})

    def test_custom_table_file(self):
        p = os.path.join(tempfile.mkdtemp(), "d.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"values": {"X": 1.5}}, f)
        self.assertEqual(D.table(p), {"X": 1.5})


class Ranking(unittest.TestCase):
    def setUp(self):
        self.recs = [rec("Cheap Belt", 1), rec("Dear Belt", 50), rec("Unknown Belt", 1),
                     rec("Big Armour", 2, "bodyarmours", "armour", 2, 3), rec("Headhunter", 60000)]

    def test_sorted_by_dust_per_chaos(self):
        r = D.rows(self.recs, VALUES)
        self.assertEqual([x["name"] for x in r], ["Big Armour", "Cheap Belt", "Dear Belt", "Headhunter"])
        self.assertEqual(r[1]["dust"], 25000)
        self.assertEqual(r[1]["per_chaos"], 25000)

    def test_per_slot_punishes_big_items(self):
        r = D.rows(self.recs, VALUES, sort="per_slot")
        big = next(x for x in r if x["name"] == "Big Armour")
        self.assertEqual(big["slots"], 6)
        self.assertAlmostEqual(big["per_slot"], 30 * 125 * 20 / 2 / 6)
        self.assertEqual(r[0]["name"], "Cheap Belt")

    def test_most_dust_and_filters(self):
        self.assertEqual(D.rows(self.recs, VALUES, sort="dust")[0]["name"], "Headhunter")
        self.assertEqual([x["name"] for x in D.rows(self.recs, VALUES, cats={"armour"})], ["Big Armour"])
        self.assertEqual([x["name"] for x in D.rows(self.recs, VALUES, max_chaos=5)],
                         ["Big Armour", "Cheap Belt"])
        self.assertEqual([x["name"] for x in D.rows(self.recs, VALUES, query="dear")], ["Dear Belt"])

    def test_prices_below_a_chaos_count_as_one(self):
        r = D.rows([rec("Cheap Belt", 0.2)], VALUES)
        self.assertEqual(r[0]["per_chaos"], r[0]["dust"])
        self.assertEqual(r[0]["chaos"], 0.2)                              # shown as it is


class PriceCheckedItem(unittest.TestCase):
    def test_uses_the_items_own_level_quality_and_influence(self):
        p = {"rarity": "Unique", "name": "Cheap Belt", "item_level": 75, "quality": 20, "flags": {"shaper", "corrupted"}}
        self.assertEqual(D.for_item(p, VALUES), round(10 * 125 * 11 * (100 + 40 + 50) / 100))

    def test_foulborn_and_missing_level(self):
        self.assertEqual(D.for_item({"rarity": "Unique", "name": "Foulborn Headhunter"}, VALUES), D.dust(891.16))

    def test_only_known_uniques(self):
        self.assertIsNone(D.for_item({"rarity": "Rare", "name": "Doom Loop", "flags": set()}, VALUES))
        self.assertIsNone(D.for_item({"rarity": "Unique", "name": "Not In Table"}, VALUES))
        self.assertIsNone(D.for_item({"rarity": "Unique", "name": None}, VALUES))


class ItemClass(unittest.TestCase):
    def test_groups_map_to_filter_classes(self):
        self.assertEqual(W.item_class("belts"), "Belts")
        self.assertEqual(W.item_class("bodyarmours"), "Body Armours")
        self.assertIsNone(W.item_class("daggers"))                        # dagger or rune dagger: unknown
        self.assertIsNone(W.item_class(""))

    def test_norm_keeps_inventory_size(self):
        r = rec("Big Armour", 2, "bodyarmours", "armour", 2, 3)
        self.assertEqual((r["width"], r["height"]), (2, 3))


if __name__ == "__main__":
    unittest.main()
