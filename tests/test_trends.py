"""Trends: 24h / 7d movers and the per-mechanic loot market, from poe.ninja's daily series only."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402
from shrimp import trends as TR


def it(name, chaos, series=None, listings=100, **kw):
    return dict(name=name, chaos=chaos, series=series, listings=listings, change=None, **kw)


LISTS = {
    "Currency": [it("Vivid Crystallised Lifeforce", 10, [5, 6, 7, 8, 8, 9, 10]),
                 it("Wild Crystallised Lifeforce", 6, [6, 6, 6, 6, 6, 6, 6]),
                 it("Divine Orb", 200, [190, 192, 195, 196, 198, 210, 200]),
                 it("Mirror Shard", 4000, [3000, 3200, 3300, 3400, 3500, 3600, 4000], listings=3),
                 it("Exotic Coinage", 3, [3, 3, 3, 3, 3, 3, 3])],
    "Omen": [it("Omen of Fortune", 900, [1000, 1000, 1000, 950, 950, 900, 900])],
    "Artifact": [it("Astragali", 2, [1, 1, 1, 1, 2, 2, 2]), it("Exotic Coinage", 3, [3, 3, 3, 3, 3, 3, 3])],
    "SkillGem": [it("Empower Support", 300, [100, 100, 100, 100, 100, 200, 300], gem_level=4, gem_quality=0),
                 it("Empower Support", 50, None, gem_level=3, gem_quality=0)],
}


class Changes(unittest.TestCase):
    def test_24h_and_7d(self):
        self.assertAlmostEqual(TR.change_24h([1, 2, 4]), 100)
        self.assertIsNone(TR.change_24h([5]))
        self.assertAlmostEqual(TR.change_7d({"series": [100, 150]}), 50)
        self.assertEqual(TR.change_7d({"series": None, "change": 12}), 12)

    def test_variant_labels(self):
        self.assertEqual(TR.label(LISTS["SkillGem"][0]), "Empower Support  (4/0)")


class Movers(unittest.TestCase):
    def test_risers_biggest_first_and_thin_markets_left_out(self):
        rows = TR.movers(LISTS, "24h", "up", min_chaos=1)
        names = [TR.label(r["item"]) for r in rows]
        self.assertEqual(names[0], "Empower Support  (4/0)")             # +50% in a day
        self.assertNotIn("Mirror Shard", names)                          # 3 listings: one trade moves it
        self.assertNotIn("Wild Crystallised Lifeforce", names)           # flat
        self.assertNotIn("Divine Orb", names)                            # fell today

    def test_thin_exchange_markets_are_judged_by_traded_volume(self):
        thin = it("The Academic", 23, [2, 2, 2, 2, 2, 1.4, 23], listings=150, volume=150)     # ~6 cards traded
        deep = it("The Offering", 11, [4, 3, 2, 3, 2, 1.3, 11], listings=900, volume=900)     # ~80 traded
        names = [r["item"]["name"] for r in TR.movers({"DivinationCard": [thin, deep]}, "24h", "up", 1)]
        self.assertEqual(names, ["The Offering"])

    def test_fallers_min_value_and_category(self):
        down = TR.movers(LISTS, "24h", "down", min_chaos=1)
        self.assertEqual([r["item"]["name"] for r in down], ["Divine Orb"])
        week = TR.movers(LISTS, "7d", "down", min_chaos=500)
        self.assertEqual([r["item"]["name"] for r in week], ["Omen of Fortune"])
        only = TR.movers(LISTS, "7d", "up", min_chaos=1, types={"Artifact"})
        self.assertEqual([r["item"]["name"] for r in only], ["Astragali"])


class Mechanics(unittest.TestCase):
    def test_groups_weighting_and_index(self):
        ms = {m["key"]: m for m in TR.mechanics(LISTS, min_chaos=1)}
        self.assertEqual(set(ms), {"harvest", "expedition", "ritual"})    # nothing priced = not shown
        h = ms["harvest"]
        self.assertEqual([i["name"] for i in h["items"]], ["Vivid Crystallised Lifeforce", "Wild Crystallised Lifeforce"])
        self.assertAlmostEqual(h["series"][-1], 100)                       # price-weighted index, today = 100
        self.assertAlmostEqual(h["series"][0], (10 * 0.5 + 6 * 1) / 16 * 100)
        self.assertAlmostEqual(h["change_7d"], (100 / h["series"][0] - 1) * 100)   # read off the same index
        self.assertAlmostEqual(h["change_24h"], (100 / h["series"][-2] - 1) * 100)
        self.assertEqual(ms["expedition"]["n"], 2)                        # Exotic Coinage counted once

    def test_sorting(self):
        by7 = [m["key"] for m in TR.mechanics(LISTS, sort="7d")]
        self.assertEqual(by7[0], "harvest")
        self.assertEqual(by7[-1], "ritual")
        self.assertEqual(TR.mechanics(LISTS, sort="value")[0]["key"], "ritual")


if __name__ == "__main__":
    unittest.main()
