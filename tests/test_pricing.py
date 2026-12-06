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


def mixed(prices_instant):
    ls = [{"amount": p, "currency": "chaos", "instant": i} for p, i in prices_instant]
    return trade.valuation(ls, RATES)


class Instant(unittest.TestCase):
    def test_three_instant_buyouts_set_the_price(self):
        # cheap whisper-only listings (stale / AFK) under the instant buyouts that can really be had
        v = mixed([(8, False), (9, False), (9, False), (12, True), (13, True), (14, True), (20, False)])
        self.assertTrue(v["instant_led"])
        self.assertEqual((v["realistic"], v["instant_floor"], v["n_instant"], v["basis"]), (13, 12, 3, 3))
        s = pricing.why(v, total=50)
        self.assertIn("middle of the 3 cheapest instant buyouts (3 of the 7 listings read", s)
        self.assertEqual(pricing.tags(v, 200)[0], ("Sell fast", "~price 11 chaos"))   # under the cheapest instant

    def test_fewer_instant_buyouts_only_name_the_cheapest(self):
        v = mixed([(8, False), (9, False), (10, False), (11, False), (15, True), (16, False)])
        self.assertFalse(v["instant_led"])                                    # one instant buyout: not enough
        self.assertTrue(mixed([(8, False), (9, False), (10, False), (15, True), (16, True)])["instant_led"])  # two
        self.assertEqual((v["realistic"], v["instant_floor"]), (10, 15))
        self.assertIn("Cheapest instant buyout: 15c.", pricing.why(v, money=lambda c: f"{c:g}c"))

    def test_a_cheap_instant_buyout_is_real_a_troll_is_not(self):
        # anyone can buy an instant buyout on the spot: cheap is a real price, never bait (a 1c whisper is)
        v = mixed([(1, True), (10, False), (11, False), (12, False), (12, False), (90, True)])
        self.assertEqual((v["n_instant"], v["instant_floor"], v["low_dropped"], v["high_dropped"]), (1, 1, 0, 1))
        self.assertEqual(v["realistic"], 11)
        w = mixed([(1, False), (10, False), (11, False), (12, False), (12, False), (90, True)])
        self.assertEqual((w["low_dropped"], w["floor"]), (1, 10))

    def test_an_instant_buyout_never_gets_the_bait_mark(self):
        from shrimp import pace
        old = "2026-11-01T00:00:00Z"
        ls = [{"amount": a, "currency": "chaos", "indexed": old, "instant": i, "status": "online"}
              for a, i in ((2, True), (2, False), (14, False), (15, False), (15, False), (16, False))]
        marks = pace.bait(ls, lambda l: l["amount"], now=1796083200)        # Dec 2026: both listed a month ago
        self.assertNotIn(0, marks)
        self.assertIn(1, marks)

    def test_bulk_has_no_instant_rule(self):
        ls = [{"amount": p, "currency": "chaos", "instant": True, "stock": 5} for p in (1, 2, 3, 4)]
        self.assertFalse(trade.valuation(ls, RATES, bait=False)["instant_led"])


class PriceFixing(unittest.TestCase):
    """Whisper prices can be set low and never honoured: with no instant buyout among them and far under
    poe.ninja, poe.ninja's price is shown (an Omen worth 100c+ whispered at 2-20c)."""

    def finish(self, listings, ninja, stage="bulk exchange"):
        import types
        from shrimp.engine import Engine
        res = {"listings": listings, "total": len(listings), "offers": listings}
        return Engine._finish(types.SimpleNamespace(), res, RATES, stage, {"ninja": {"chaos": ninja}})

    def offers(self, prices, instant=False):
        return [{"amount": p, "currency": "chaos", "stock": 1, "instant": instant} for p in prices]

    def test_bulk_is_priced_by_the_games_currency_exchange(self):
        """91 Stacked Decks: whispers at 4c on the trade site, 4.48c instantly in the game's Currency Exchange -
        poe.ninja follows the game's exchange, so its price is the price, whether whispers sit under or over it."""
        res = self.finish(self.offers([3, 4, 4, 4, 4, 4, 4, 4, 4, 5]), 4.77)
        v = res["valuation"]
        self.assertEqual((v["ninja_led"], v["realistic"], v["trade_realistic"]), (True, 4.77, 5))
        self.assertIn("game's own Currency Exchange", pricing.why(v, money=lambda c: f"{c:g}c"))
        self.assertEqual(pricing.tags(v, 198, stack=91), [("Fair", "~price 2.2 divine")])
        from shrimp.ui.quick import bubble_text
        self.assertIn("Currency Exchange", bubble_text({"display_name": "Stacked Deck"}, res)[3])
        dear = self.finish(self.offers([9, 9, 9, 9, 9, 9, 9, 9, 9, 9]), 4.77)["valuation"]
        self.assertEqual(dear["realistic"], 4.77)

    def test_whisper_offers_far_under_poe_ninja_give_poe_ninjas_price(self):
        res = self.finish(self.offers([2, 3, 10, 20, 20, 20, 20]), 107, stage="exact")
        v = res["valuation"]
        self.assertTrue(v["ninja_led"])
        self.assertEqual(v["realistic"], 107)
        self.assertIn("whisper price can be set low and never honoured", pricing.why(v, money=lambda c: f"{c:g}c"))
        self.assertEqual(pricing.tags(v, 200), [("Fair", "~price 107 chaos")])        # no undercut of the fixers
        from shrimp.ui.quick import bubble_text
        _n, _c, price, sub = bubble_text({"display_name": "Omen of Amelioration", "rarity": "currency"}, res)
        self.assertEqual(price, ("ninja", 107))
        self.assertIn("poe.ninja's price", sub)

    def test_instant_buyouts_are_never_overruled(self):
        res = self.finish(self.offers([20, 21, 22, 23], instant=True), 107, stage="exact")
        self.assertFalse(res["valuation"].get("ninja_led"))
        self.assertEqual(res["valuation"]["realistic"], 21.5)

    def test_whispers_near_poe_ninja_keep_their_price(self):
        res = self.finish(self.offers([60, 62, 65, 70]), 107, stage="exact")
        self.assertFalse(res["valuation"].get("ninja_led"))


class Tags(unittest.TestCase):
    def test_notes_round_sensibly(self):
        self.assertEqual(pricing.note(11.6), "~price 12 chaos")
        self.assertEqual(pricing.note(11.6, down=True), "~price 11 chaos")
        self.assertEqual(pricing.note(0.2), "~price 1 chaos")
        self.assertEqual(pricing.note(280, 200), "~price 1.4 divine")
        self.assertEqual(pricing.note(281, 200, down=True), "~price 1.4 divine")
        self.assertEqual(pricing.note(290, 200), "~price 290 chaos")              # 1.45 div: a decimal is too coarse
        self.assertEqual(pricing.note(364, 198), "~price 364 chaos")              # 91 decks at 4c: not '1.8 divine'
        self.assertEqual(pricing.note(427, 198), "~price 427 chaos")              # 2.16 div would round up to 2.2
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

    def test_nothing_to_tag_without_a_price(self):
        self.assertEqual(pricing.tags(None), [])


if __name__ == "__main__":
    unittest.main()
