"""Market Radar: signals with reasons and confidence from poe.ninja series and our own listing-count snapshots."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402
from shrimp import historydb, radar


def item(name, series, listings=300, chaos=None):
    return {"name": name, "chaos": chaos if chaos is not None else series[-1], "series": series, "listings": listings,
            "change": None}


class Classify(unittest.TestCase):
    def test_each_kind_and_its_reason(self):
        self.assertEqual(radar.classify(item("a", [10, 10, 10, 10, 10, 10, 13]))[0], "spike")
        self.assertEqual(radar.classify(item("b", [10, 10, 10, 10, 10, 10, 7.5]))[0], "dump")
        k, _s, reason = radar.classify(item("c", [10] * 7, listings=140), then=(10, 250))
        self.assertEqual(k, "shortage")
        self.assertIn("250 → 140 (-44%)", reason)
        self.assertEqual(radar.classify(item("d", [10, 10, 10, 11, 12, 13, 14]))[0], "climb")
        self.assertIsNone(radar.classify(item("e", [10, 12, 9, 13, 10, 14, 13.5])))          # choppy: nothing
        self.assertEqual(radar.classify(item("f", [10] * 6 + [9.5], listings=400), then=(10, 200))[0], "dump")  # flood

    def test_shortage_needs_a_real_earlier_count(self):
        self.assertIsNone(radar.classify(item("c", [10] * 7, listings=5), then=(10, 9)))

    def test_confidence_and_thin_markets(self):
        lists = {"UniqueArmour": [item("Deep", [10, 11, 12, 12, 12, 12, 15], listings=500),
                                  item("Shallow", [10, 11, 12, 12, 12, 12, 15], listings=40),
                                  item("Thin", [10, 11, 12, 12, 12, 12, 15], listings=3),
                                  item("Cheap", [1, 1, 1, 1, 1, 1, 2], listings=900)]}
        got = {s["item"]["name"]: s["confidence"] for s in radar.signals(lists, min_chaos=5)}
        self.assertEqual(got, {"Deep": "high", "Shallow": "medium"})
        self.assertEqual(radar.signals(lists, kinds={"dump"}), [])

    def test_watch_change(self):
        lists = {"Currency": [item("Divine Orb", [200] * 7)]}
        it, ch = radar.watch_change({"type": "Currency", "label": "Divine Orb", "chaos": 160}, lists)
        self.assertEqual((it["name"], round(ch)), ("Divine Orb", 25))
        self.assertEqual(radar.watch_change({"type": "Currency", "label": "Gone", "chaos": 1}, lists), (None, None))


class Snapshots(unittest.TestCase):
    def test_hourly_snapshots_and_the_one_from_a_day_ago(self):
        now = [1_000_000.0]
        db = historydb.HistoryDB(os.path.join(tempfile.mkdtemp(), "s.sqlite"), now=lambda: now[0])
        lists = {"UniqueArmour": [item("Kaom's Heart", [70] * 7, listings=250)],
                 "Currency": [dict(item("Divine Orb", [200] * 7), volume=9000)]}       # exchange: no count kept
        rows = radar.snapshot_rows(lists)
        self.assertEqual(rows, [("UniqueArmour", "Kaom's Heart", 70.0, 250.0)])
        self.assertTrue(db.record_market("Covens", rows))
        now[0] += 600
        self.assertFalse(db.record_market("Covens", rows))                 # under an hour: skipped
        self.assertEqual(db.market_then("Covens"), ({}, None))             # nothing near 24 h ago yet
        now[0] += 23 * 3600
        then, ts = db.market_then("Covens")
        self.assertEqual(then, {("UniqueArmour", "Kaom's Heart"): (70.0, 250.0)})
        lists["UniqueArmour"][0]["listings"] = 120
        sig = radar.signals(lists, then)
        self.assertEqual([s["kind"] for s in sig], ["shortage"])
        db.close()


if __name__ == "__main__":
    unittest.main()
