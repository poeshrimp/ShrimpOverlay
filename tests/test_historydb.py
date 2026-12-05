"""Search history database: the same search is recognised, earlier prices are compared, old rows are dropped."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402
from shrimp import historydb as H

DAY = H.DAY


def res(price, total, sellers, cached=False):
    ls = [{"account": s, "amount": a, "currency": "chaos", "indexed": "2026-12-01"} for s, a in sellers]
    return {"valuation": {"realistic": price, "floor": price * 0.9}, "total": total, "listings": ls, "stage": "exact",
            "cached": cached}


class DB(unittest.TestCase):
    def setUp(self):
        self.now = [1_000_000.0]
        self.path = os.path.join(tempfile.mkdtemp(), "searches.sqlite")
        self.db = H.HistoryDB(self.path, now=lambda: self.now[0])

    def tearDown(self):
        self.db.close()

    def test_same_query_same_key_different_query_different_key(self):
        a = {"query": {"name": "Headhunter", "filters": {"x": 1}}, "sort": {"price": "asc"}}
        b = {"sort": {"price": "asc"}, "query": {"filters": {"x": 1}, "name": "Headhunter"}}
        self.assertEqual(H.query_key(a), H.query_key(b))
        self.assertNotEqual(H.query_key(a), H.query_key(dict(a, sort={"price": "desc"})))
        self.assertEqual(H.query_key(exchange_id="divine"), "x:divine")

    def test_recap_counts_runs_compares_first_price_and_sellers(self):
        self.assertIsNone(self.db.recap("Covens", "q:1"))
        self.db.record("Covens", "q:1", "Kaom's Heart", res(100, 40, [("A", 95), ("B", 100)]), lambda l: l["amount"])
        self.now[0] += 3 * DAY
        self.db.record("Covens", "q:1", "Kaom's Heart", res(90, 35, [("A", 95), ("C", 88)]), lambda l: l["amount"])
        self.db.record("Covens", "q:1", "Kaom's Heart", res(90, 35, [], cached=True), lambda l: l["amount"])  # cache hit
        self.db.record("Standard", "q:1", "Kaom's Heart", res(5, 1, []), lambda l: l["amount"])               # other league
        rc = self.db.recap("Covens", "q:1")
        self.assertEqual((rc["n"], rc["first_price"], rc["last_price"], rc["last_total"], rc["listings_seen"]),
                         (2, 100, 90, 35, 3))
        text = H.recap_text(rc, 80, 30, now=self.now[0] + 3600)
        self.assertIn("searched 2× before (first 3 days ago)", text)
        self.assertIn("asking fell 20% since then", text)
        self.assertIn("5 fewer listed than last time", text)
        self.assertEqual(H.recap_text(None, 80), "")

    def test_window_and_pruning(self):
        self.db.record("Covens", "q:1", "a", res(100, 4, [("A", 1)]), lambda l: l["amount"])
        self.now[0] += 20 * DAY
        self.assertIsNone(self.db.recap("Covens", "q:1"))                 # older than the 14-day window
        self.assertEqual(self.db.recap("Covens", "q:1", days=30)["n"], 1)
        self.db.close()
        self.now[0] += 50 * DAY
        self.db = H.HistoryDB(self.path, now=lambda: self.now[0])        # opening drops rows past KEEP_DAYS
        self.assertIsNone(self.db.recap("Covens", "q:1", days=365))


if __name__ == "__main__":
    unittest.main()
