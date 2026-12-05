"""Market pace, bait listings and 'gone since your last check' (pace.py, historydb.previous, the price tab's lines)."""
import os, sys, tempfile, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import stub_tk
stub_tk.install()

from shrimp import historydb, pace, trade

NOW = 1_800_000_000.0
H, D = 3600.0, 86400.0


def iso(age):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - age))


def L(amount, age, status="online", lid=None, cur="chaos"):
    return {"amount": amount, "currency": cur, "indexed": iso(age), "status": status, "lid": lid,
            "account": f"a{amount}"}


def chaos(l):
    return l["amount"] * (100 if l["currency"] == "divine" else 1)


class Pace(unittest.TestCase):
    def test_fast_steady_slow(self):
        fast = pace.pace([L(10, 2 * H), L(11, 5 * H), L(12, 30 * H), L(12, 3 * H)], now=NOW)
        self.assertEqual(fast["label"], "fast")
        self.assertIn("3 of the 4 cheapest listed in the last day", fast["text"])
        slow = pace.pace([L(10, 9 * D), L(11, 20 * D), L(12, 2 * H)], now=NOW)
        self.assertEqual(slow["label"], "slow")
        steady = pace.pace([L(10, 3 * D), L(11, 2 * D), L(12, 2 * H), L(13, 8 * D)], now=NOW)
        self.assertEqual(steady["label"], "steady")
        self.assertIn("2 days ago", steady["text"])

    def test_too_few_dated_listings_say_nothing(self):
        self.assertIsNone(pace.pace([L(10, H), L(11, H)], now=NOW))
        self.assertIsNone(pace.pace([{"amount": 1, "indexed": "?"}] * 5, now=NOW))


class Bait(unittest.TestCase):
    def test_far_under_and_old_is_bait(self):
        ls = [L(2, 26 * D), L(10, 2 * H), L(11, 5 * H), L(12, 3 * H)]
        b = pace.bait(ls, chaos, now=NOW)
        self.assertEqual(list(b), [0])
        self.assertIn("80% under the next listings", b[0])
        self.assertIn("26 days ago", b[0])

    def test_far_under_and_seller_away_is_bait(self):
        b = pace.bait([L(2, H, "afk"), L(10, 2 * H), L(11, 5 * H)], chaos, now=NOW)
        self.assertIn("seller is afk", b[0])

    def test_fresh_cheap_listing_from_an_online_seller_is_a_deal_not_bait(self):
        self.assertEqual(pace.bait([L(2, H), L(10, 2 * H), L(11, 5 * H)], chaos, now=NOW), {})

    def test_close_to_the_next_listing_is_not_bait_even_with_a_dear_tail(self):
        ls = [L(6, 4 * D), L(8, H), L(122, H), L(12, H)]
        self.assertNotIn(0, pace.bait(ls, chaos, now=NOW))

    def test_stale_cheapest_with_fresher_dearer_listings(self):
        ls = [L(9, 20 * D), L(10, 2 * D), L(10, 1 * D), L(11, 3 * D)]
        b = pace.bait(ls, chaos, now=NOW)
        self.assertIn("sat for 20 days", b[0])


class Gone(unittest.TestCase):
    def test_gone_inside_the_range(self):
        prev = [("a", 5.0, ""), ("b", 6.0, ""), ("c", 7.0, ""), ("d", 50.0, "")]
        g = pace.gone(prev, ["a", "x"], chaos_max=20.0)
        self.assertEqual(g, {"seen": 3, "gone": [6.0, 7.0]})          # d is dearer than anything returned now
        text = pace.gone_text(g, NOW - 2 * D, now=NOW)
        self.assertEqual(text, "2 of 3 listings from your check 2 days ago are gone (bought or taken down), at 6c - 7c")

    def test_nothing_gone_is_said_too(self):
        g = pace.gone([("a", 5.0, "")], ["a"], 9.0)
        self.assertIn("none of the 1 listings", pace.gone_text(g, NOW - 3 * H, now=NOW))

    def test_no_previous_run(self):
        self.assertIsNone(pace.gone([], ["a"], 9.0))
        self.assertEqual(pace.gone_text(None, None), "")


class HistoryPrevious(unittest.TestCase):
    def test_previous_run_of_the_same_search_with_listing_ids(self):
        t = [NOW]
        db = historydb.HistoryDB(os.path.join(tempfile.mkdtemp(), "h.db"), now=lambda: t[0])
        res = {"total": 2, "listings": [L(5, H, lid="a"), L(6, H, lid="b")], "valuation": {"realistic": 5.5}}
        db.record("Lg", "q:1", "X", res, chaos)
        self.assertEqual(db.previous("Lg", "q:1"), (None, []))         # a re-search a moment later is not "earlier"
        t[0] += 2 * D
        ts, ls = db.previous("Lg", "q:1")
        self.assertEqual(ts, NOW)
        self.assertEqual(sorted(x[0] for x in ls), ["a", "b"])
        self.assertEqual(db.previous("Lg", "q:other"), (None, []))
        db.close()

    def test_old_database_gets_the_new_columns(self):
        import sqlite3
        path = os.path.join(tempfile.mkdtemp(), "old.db")
        c = sqlite3.connect(path)
        c.execute("CREATE TABLE listings (search_id INTEGER, ident TEXT, chaos REAL)")
        c.commit()
        c.close()
        db = historydb.HistoryDB(path, now=lambda: NOW)
        db.record("Lg", "q:1", "X", {"total": 1, "listings": [L(5, H, lid="a")]}, chaos)
        db.close()


class ListingId(unittest.TestCase):
    def test_parse_listing_keeps_the_trade_id(self):
        ent = {"id": "abc123", "listing": {"price": {"amount": 5, "currency": "chaos"}, "account": {"name": "x"},
                                           "indexed": "2026-12-01T10:00:00Z"}, "item": {}}
        self.assertEqual(trade.parse_listing(ent)["lid"], "abc123")


class EnginePace(unittest.TestCase):
    def test_engine_marks_bait_and_reports_gone(self):
        from shrimp.engine import Engine

        class UI:
            def post(self, *a):
                pass
        eng = Engine({"hotkeys": {}, "ninja_refresh_minutes": 60, "listings_fetch": 10}, UI())
        eng.ninja.rates = {"chaos": 1.0}
        now = time.time()

        def iso_now(age):
            return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - age))

        class DB:
            def previous(self, league, qkey):
                return now - D, [("gone1", 9.0, ""), ("keep", 10.0, "")]
        listings = [{"amount": 2, "currency": "chaos", "indexed": iso_now(30 * D), "status": "online", "lid": "b"},
                    {"amount": 10, "currency": "chaos", "indexed": iso_now(H), "status": "online", "lid": "keep"},
                    {"amount": 11, "currency": "chaos", "indexed": iso_now(2 * H), "status": "online", "lid": "c"},
                    {"amount": 12, "currency": "chaos", "indexed": iso_now(3 * H), "status": "online", "lid": "d"}]
        res = {"total": 40, "listings": listings, "query_key": "q:1"}
        eng._pace({"league": "Lg"}, res, DB())
        self.assertIn("bait", listings[0])
        self.assertEqual(res["pace"]["label"], "fast")
        self.assertEqual(res["gone"], {"seen": 2, "gone": [9.0]})

    def test_bulk_exchange_is_left_alone(self):
        from shrimp.engine import Engine

        class UI:
            def post(self, *a):
                pass
        eng = Engine({"hotkeys": {}, "ninja_refresh_minutes": 60, "listings_fetch": 10}, UI())
        res = {"stage": "bulk exchange", "listings": [L(1, H)] * 4}
        eng._pace({"league": "Lg"}, res, None)
        self.assertNotIn("pace", res)


class Labels(unittest.TestCase):
    def test_pace_lines(self):
        from shrimp.ui.tab_price import pace_text, PACE_COLOR
        res = {"pace": {"text": "Slow market: ...", "label": "slow"}, "gone": {"seen": 3, "gone": [5.0]},
               "gone_since": time.time() - 2 * D}
        text, col, gone = pace_text(res)
        self.assertEqual((text, col), ("Slow market: ...", PACE_COLOR["slow"]))
        self.assertTrue(gone.startswith("1 of 3 listings"))
        self.assertEqual(pace_text({}), ("", PACE_COLOR["steady"], ""))

    def test_tier_codes(self):
        from shrimp.ui.tab_price import tier_code, tier_label
        self.assertEqual(tier_code("P3"), (3, "P"))
        self.assertEqual(tier_code("S1"), (1, "S"))
        self.assertEqual(tier_code("R3"), (None, "R3"))
        self.assertEqual(tier_code(None), (None, ""))
        # the tier number is drawn as a pill: the label keeps the name and range only
        self.assertEqual(tier_label({"tier": 4, "tier_text": 'T4 "Hale"', "range": (77, 70, 79)}), '"Hale"  70–79')


if __name__ == "__main__":
    unittest.main()
