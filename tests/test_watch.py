"""poe.watch Items data: uniques, Foulborn premiums, vestigial modifiers, bases, corrupted-implicit groups."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402
from shrimp import watch as W


def rec(name, mean, group="belts", low=False, links=0, implicits=None, influences="", ilvl=0, hist=None):
    return {"id": hash(name) % 9999, "name": name, "group": group, "mean": mean, "divine": mean / 180, "change": 5,
            "history": hist or [mean] * 7, "lowConfidence": low, "linkCount": links, "icon": "",
            "implicits": implicits, "explicits": [], "influences": influences, "itemLevel": ilvl,
            "activeListingCount": 30}


RAW = [rec("Headhunter", 60000, implicits=["+(25-40) to maximum Life"]),
       rec("Foulborn Headhunter (Minimap Icons)", 166000),
       rec("Foulborn Headhunter (Rare Chance)", 30000),
       rec("Mageblood", 90000),
       rec("Tabula Rasa", 20, "bodyarmours"), rec("Shavronne's Wrappings", 15, "bodyarmours"),
       rec("Shavronne's Wrappings", 800, "bodyarmours", links=6),
       rec("Price Fixed", 99999, low=True)]


class Records(unittest.TestCase):
    def setUp(self):
        self.recs = [W.norm(r, "accessory" if r["group"] == "belts" else "armour") for r in RAW]

    def test_names_split_into_unique_variant_and_foulborn(self):
        self.assertEqual(W.split_name("Foulborn Xoph's Inception (Fast Ignite)"), ("Xoph's Inception", "Fast Ignite", True))
        self.assertEqual(W.split_name("Headhunter"), ("Headhunter", "", False))

    def test_uniques_hide_low_confidence_and_sort(self):
        rows = W.uniques(self.recs, min_chaos=10)
        self.assertEqual(rows[0]["name"], "Foulborn Headhunter (Minimap Icons)")
        self.assertNotIn("Price Fixed", [r["name"] for r in rows])
        self.assertIn("Price Fixed", [r["name"] for r in W.uniques(self.recs, include_low=True)])
        self.assertEqual([r["name"] for r in W.uniques(self.recs, cats={"armour"})][0], "Shavronne's Wrappings")
        self.assertEqual(W.label([r for r in rows if r["links"]][0]), "Shavronne's Wrappings  (6L)")

    def test_foulborn_premium_against_the_plain_unique(self):
        rows = {r["variant"]: r for r in W.foulborn(self.recs)}
        self.assertAlmostEqual(rows["Minimap Icons"]["ratio"], 166000 / 60000)
        self.assertAlmostEqual(rows["Rare Chance"]["ratio"], 0.5)
        self.assertEqual(W.normal_price(self.recs, "Shavronne's Wrappings"), 15)       # the unlinked one


class VestigialAndBases(unittest.TestCase):
    def test_vestigial_mods_ranked_by_their_best_item(self):
        mods = [{"template": "# to Level of Socketed Gems", "items": [
                    {"name": "Cheap", "mean": 5}, {"name": "Dear", "mean": 900}]},
                {"template": "# Maximum Void Charges", "items": [{"name": "Mid", "mean": 300},
                                                                 {"name": "Fixed", "mean": 5000, "lowConfidence": True}]}]
        rows = W.vestigial(mods)
        self.assertEqual([r["mod"] for r in rows], ["# to Level of Socketed Gems", "# Maximum Void Charges"])
        self.assertEqual(rows[0]["items"][0]["name"], "Dear")
        self.assertEqual(rows[1]["n"], 1)
        self.assertEqual([r["mod"] for r in W.vestigial(mods, query="void")], ["# Maximum Void Charges"])

    def test_bases_by_influence_and_item_level(self):
        recs = [W.norm(rec("Vaal Regalia", 300, "armour", influences="shaper", ilvl=86)),
                W.norm(rec("Vaal Regalia", 50, "armour", influences="shaper", ilvl=84)),
                W.norm(rec("Stygian Vise", 900, "belts", influences="elder,shaper", ilvl=85)),
                W.norm(rec("Opal Ring", 40, "rings", ilvl=86))]
        self.assertEqual([r["chaos"] for r in W.bases(recs, "shaper")], [900, 300, 50])
        self.assertEqual([r["chaos"] for r in W.bases(recs, "double")], [900])
        self.assertEqual([r["name"] for r in W.bases(recs, "none")], ["Opal Ring"])
        self.assertEqual([r["chaos"] for r in W.bases(recs, min_ilvl=86)], [300, 40])


class Corruptions(unittest.TestCase):
    def lst(self, chaos, *implicits):
        return {"amount": chaos, "currency": "chaos",
                "item": {"mods": [{"kind": "implicit", "text": t} for t in implicits]
                         + [{"kind": "explicit", "text": "+50 to maximum Life"}]}}

    def test_listings_grouped_by_the_implicit_the_corruption_added(self):
        normal = ["+(25-40) to maximum Life"]
        ls = [self.lst(400, "+32 to maximum Life"),                       # corrupted, implicit unchanged
              self.lst(2500, "+1 to Level of Socketed Gems"),
              self.lst(3100, "+1 to Level of Socketed Gems"),
              self.lst(900, "+30 to maximum Life", "10% increased Attack Speed")]
        rows = W.corruption_summary(ls, normal, lambda l: l["amount"])
        self.assertEqual([r["implicit"] for r in rows],
                         ["+1 to Level of Socketed Gems", "10% increased Attack Speed", "no new implicit"])
        self.assertEqual((rows[0]["n"], rows[0]["floor"]), (2, 2500))

    def test_rolls_of_one_implicit_are_one_group_and_double_corrupts_count_in_each(self):
        ls = [self.lst(100, "4% increased Strength"), self.lst(300, "5% increased Strength"),
              self.lst(700, "5% increased Strength", "12% increased Attack Speed")]
        rows = {r["implicit"]: r for r in W.corruption_summary(ls, [], lambda l: l["amount"])}
        self.assertEqual(set(rows), {"4-5% increased Strength", "12% increased Attack Speed"})
        self.assertEqual((rows["4-5% increased Strength"]["n"], rows["4-5% increased Strength"]["floor"]), (3, 100))
        self.assertEqual(rows["4-5% increased Strength"]["median"], 300)

    def test_listings_are_sampled_across_the_price_range(self):
        from shrimp import trade
        ids = [str(i) for i in range(100)]
        picked = trade.spread_ids(ids, 40)
        self.assertEqual((len(picked), picked[0], picked[-1] >= "97"), (40, "0", True))
        self.assertEqual(trade.spread_ids(ids[:5], 40), ids[:5])

    def test_query_asks_for_corrupted_copies_cheapest_first(self):
        q = W.corrupted_query("Headhunter", "Leather Belt")
        self.assertEqual(q["query"]["filters"]["misc_filters"]["filters"]["corrupted"], {"option": "true"})
        self.assertEqual((q["query"]["name"], q["query"]["type"], q["sort"]), ("Headhunter", "Leather Belt", {"price": "asc"}))
        self.assertEqual(q["query"]["status"], {"option": "available"})      # "online" now finds nothing


class Store(unittest.TestCase):
    def test_disk_cache_and_offline_fallback(self):
        calls = []
        orig = W.CACHE_DIR
        W.CACHE_DIR = tempfile.mkdtemp()
        try:
            s = W.WatchStore(fetch=lambda url: calls.append(url) or RAW)
            self.assertEqual(len(s.load("accessory", "Covens")), len(RAW))
            self.assertIn("get2?category=accessory&league=Covens", calls[0])
            s.load("accessory", "Covens")
            self.assertEqual(len(calls), 1)                                   # fresh disk copy
            def down(url):
                raise OSError("offline")
            s2 = W.WatchStore(fetch=down)
            self.assertEqual(len(s2.load("accessory", "Covens", force=True)), len(RAW))
            self.assertIn("accessory", s2.errors)
            self.assertIsNone(W.WatchStore(fetch=down).load("weapon", "Covens"))
        finally:
            W.CACHE_DIR = orig


if __name__ == "__main__":
    unittest.main()
