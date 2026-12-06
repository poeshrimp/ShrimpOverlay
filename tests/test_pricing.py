"""The 'why this price' sentence and the stash-tab price notes."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402
from shrimp import pricing, trade

RATES = {"chaos": 1, "divine": 200.0}


def val(prices, bait=True, stock=None):
    ls = [{"amount": p, "currency": "chaos", "stock": stock} for p in prices]
    return trade.valuation(ls, RATES, bait=bait)


class Why(unittest.TestCase):
    def test_middle_of_the_cheapest_real_listings_and_what_was_left_out(self):
        v = val([1, 10, 11, 12, 12, 13, 14, 15, 200])
        self.assertEqual((v["low_dropped"], v["high_dropped"], v["basis"]), (1, 1, 5))
        s = pricing.why(v, total=118)
        self.assertIn("middle of the 5 cheapest listings that look real (9 of 118 listed read)", s)
        self.assertIn("1 listing far under the rest (bait or price-fixing) and 1 over 4× the median left out", s)
        self.assertTrue(s.endswith("Asking prices, not sales."))

    def test_few_listings_say_so(self):
        self.assertIn("Only 1 listing to go by: that listing's price.", pricing.why(val([5]), total=1))
        self.assertIn("Only 3 listings to go by: the middle of them.", pricing.why(val([5, 6, 9]), total=3))
        self.assertEqual(pricing.why(None), "")

    def test_bulk_is_the_price_ten_can_be_bought_at(self):
        v = val([1, 1, 2, 3], bait=False, stock=4)
        self.assertIn("cheapest price at which 10 can be bought", pricing.why(v))
        short = val([1, 2, 3, 3], bait=False, stock=1)
        self.assertTrue(short["stock_short"])
        self.assertIn("Fewer than 10 in stock", pricing.why(short))
        self.assertIn("poe.ninja's 0.03c", pricing.why(v, above_ninja=0.03, money=lambda c: f"{c:g}c"))


class Tags(unittest.TestCase):
    def test_notes_round_sensibly(self):
        self.assertEqual(pricing.note(11.6), "~price 12 chaos")
        self.assertEqual(pricing.note(11.6, down=True), "~price 11 chaos")
        self.assertEqual(pricing.note(0.2), "~price 1 chaos")
        self.assertEqual(pricing.note(290, 200), "~price 1.4 divine")
        self.assertEqual(pricing.note(299, 200, down=True), "~price 1.4 divine")
        self.assertEqual(pricing.note(190, 200), "~price 190 chaos")              # under a divine: chaos
        self.assertIsNone(pricing.note(0))

    def test_sell_fast_undercuts_the_cheapest_real_listing_fair_is_the_price(self):
        v = val([1, 10, 11, 12, 12, 13, 14, 15, 200])                        # floor 10 (the 1c bait is out)
        self.assertEqual(pricing.tags(v, 200), [("Sell fast", "~price 9 chaos"), ("Fair", "~price 12 chaos")])

    def test_a_stack_is_priced_whole_and_bulk_has_no_undercut(self):
        v = val([3, 3, 4, 4, 5])
        self.assertEqual(pricing.tags(v, 200, stack=10)[-1], ("Fair", "~price 40 chaos"))
        b = val([1, 1, 2, 3], bait=False, stock=4)
        self.assertEqual(pricing.tags(b, 200), [("Fair", "~price 2 chaos")])   # 4 + 4 at 1c is 8: ten at 2c

    def test_trade_site_far_above_poe_ninja_tags_at_poe_ninja(self):
        b = val([1, 1, 2, 3], bait=False, stock=4)
        self.assertEqual(pricing.tags(b, 200, stack=20, above_ninja=0.5), [("Fair", "~price 10 chaos")])

    def test_nothing_to_tag_without_a_price(self):
        self.assertEqual(pricing.tags(None), [])


if __name__ == "__main__":
    unittest.main()
