"""Should I vaal it? Even-split expected value from corrupted listings."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402
from shrimp import vaal, watch


def listing(i, chaos, implicits):
    return {"id": f"l{i}", "chaos": chaos, "item": {"mods": [{"kind": "implicit", "text": t} for t in implicits]}}


def rows(ls, normal=("+30 to maximum Life",)):
    return watch.corruption_summary(ls, list(normal), lambda l: l["chaos"])


class Expected(unittest.TestCase):
    def test_even_split_from_kept_and_new_implicit_medians(self):
        ls = [listing(0, 80, ["+30 to maximum Life"]), listing(1, 90, ["+30 to maximum Life"]),
              listing(2, 100, ["+30 to maximum Life"]), listing(3, 300, ["+1 to Level of Socketed Gems"]),
              listing(4, 50, ["10% increased Attack Speed"]), listing(5, 400, ["+1 to Level of Socketed Gems"])]
        r = vaal.expected(100, rows(ls))
        self.assertEqual([o[2] for o in r["outcomes"]], [90, 300, 90, 0.0])
        self.assertAlmostEqual(r["ev"], (90 + 300 + 90) / 4)
        self.assertAlmostEqual(r["gain"], 120 - 100)
        # worse than 100c: no change (90) and sockets (90) always, brick always, new implicit 1 of 3
        self.assertAlmostEqual(r["worse"], 0.25 * 3 + 0.25 / 3)
        self.assertEqual((r["n"], r["notes"]), (6, []))
        self.assertIn("worth less", vaal.summary(r))

    def test_thin_data_says_so_and_uses_todays_price(self):
        r = vaal.expected(200, [])
        self.assertEqual([o[2] for o in r["outcomes"]], [200, 200, 200, 0.0])
        self.assertEqual(len(r["notes"]), 2)
        self.assertAlmostEqual(r["worse"], 0.25)
        self.assertIsNone(vaal.expected(0, []))

    def test_double_corrupted_copy_counts_once(self):
        ls = [listing(0, 500, ["+1 to Level of Socketed Gems", "10% increased Attack Speed"]),
              listing(1, 100, ["+1 to Level of Socketed Gems"])]
        r = vaal.expected(150, rows(ls))
        self.assertEqual(r["n"], 2)

    def test_only_uncorrupted_identified_uniques(self):
        u = {"rarity": "Unique", "name": "Headhunter", "flags": set()}
        self.assertTrue(vaal.can_vaal(u))
        self.assertFalse(vaal.can_vaal(dict(u, flags={"corrupted"})))
        self.assertFalse(vaal.can_vaal(dict(u, rarity="Rare")))
        self.assertFalse(vaal.can_vaal(dict(u, unidentified=True)))
        self.assertEqual(vaal.normal_implicits({"mods": [{"kind": "implicit", "text": "a"}, {"kind": "explicit", "text": "b"}]}), ["a"])


if __name__ == "__main__":
    unittest.main()
