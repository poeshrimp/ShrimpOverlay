"""Div card explorer model: map/card joining, league weights, outliers, ranking, cache."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
from shrimp import divcards as D
from shrimp.ninja import key

MAPS = [{"name": "Crimson Temple Map", "type": "map", "ids": ["MapWorldsCrimsonTemple"], "levels": [75, 83],
         "rating": {"layout": 6, "density": 8, "boss": 4}, "atlas": True},
        {"name": "Dunes Map", "type": "map", "ids": ["MapWorldsDunes"], "levels": [70, 83], "rating": {}},
        {"name": "The Coast", "type": "act area", "ids": ["1_1_2"], "levels": [2]}]
CARDS = [{"name": "The Apothecary", "weight": 3, "stack": 5, "reward": "Mageblood",
          "drop": {"areas": ["MapWorldsCrimsonTemple"], "min_level": 75}},
         {"name": "Hope", "weight": 900, "stack": 5, "drop": {"areas": ["MapWorldsCrimsonTemple", "MapWorldsDunes"]}},
         {"name": "Rain of Chaos", "weight": 120000, "stack": 8, "drop": {"areas": []}},
         {"name": "Act Card", "weight": 500, "drop": {"areas": ["1_1_2"]}}]
GLOBALS = {"droppool_weight": 1_000_000}


class Build(unittest.TestCase):
    def test_cards_join_maps_and_league_weights_win(self):
        m = D.build(CARDS, MAPS, GLOBALS, [{"name": "Hope", "community_estimated_weight": 1200}], {"name": "Covens"})
        self.assertEqual(set(m["maps"]), {"Crimson Temple", "Dunes"})            # act areas are not maps
        self.assertEqual(m["maps"]["Crimson Temple"]["cards"], [key("The Apothecary"), key("Hope")])
        hope = m["cards"][key("Hope")]
        self.assertEqual((hope["weight"], hope["weight_src"]), (1200.0, "league"))
        self.assertEqual(m["cards"][key("The Apothecary")]["weight_src"], "reference")
        self.assertTrue(m["cards"][key("Rain of Chaos")]["anywhere"])
        self.assertEqual(m["cards"][key("Act Card")]["maps"], [])
        self.assertEqual((m["pool"], m["league"]), (1_000_000, "Covens"))

    def test_league_choice_needs_enough_observations(self):
        idx = {"games": {"poe1": {"leagues": [
            {"name": "Old", "historical": True, "observed_total": 9_000_000, "url": "/a"},
            {"name": "New", "historical": False, "observed_total": 10_000, "url": "/b"},
            {"name": "Covens", "historical": False, "observed_total": 1_000_000, "url": "/c"}]}}}
        self.assertEqual(D.pick_league(idx)["name"], "Covens")
        idx["games"]["poe1"]["leagues"].pop()
        self.assertIsNone(D.pick_league(idx))


class Explore(unittest.TestCase):
    def setUp(self):
        self.model = D.build(CARDS, MAPS, GLOBALS)
        self.prices = {key("The Apothecary"): 10000.0, key("Hope"): 2.0, key("Rain of Chaos"): 0.1}

    def test_maps_ranked_by_value_per_thousand_cards(self):
        r = D.explore(self.model, self.prices)
        names = [m["name"] for m in r["maps"]]
        self.assertEqual(names, ["Crimson Temple", "Dunes"])
        ct = r["maps"][0]
        # 10000c x 3/1e6 x 1000 + 2c x 900/1e6 x 1000
        self.assertAlmostEqual(ct["ev"], 30.0 + 1.8)
        self.assertEqual([c["name"] for c in ct["card_rows"]], ["The Apothecary", "Hope"])
        self.assertEqual((ct["share"], round(r["maps"][1]["share"], 3)), (1.0, round(1.8 / 31.8, 3)))

    def test_manual_flag_takes_a_card_out_of_the_value(self):
        r = D.explore(self.model, self.prices, {key("The Apothecary"): "out"})
        ct = next(m for m in r["maps"] if m["name"] == "Crimson Temple")
        self.assertAlmostEqual(ct["ev"], 1.8)
        self.assertEqual(ct["n_excluded"], 1)

    def test_maps_without_priced_cards_and_low_level_maps_are_hidden(self):
        r = D.explore(self.model, {key("The Apothecary"): 10000.0})
        self.assertEqual([m["name"] for m in r["maps"]], ["Crimson Temple"])
        r = D.explore(self.model, self.prices, min_level=84)
        self.assertEqual(r["maps"], [])

    def test_inflated_common_card_is_an_outlier_rare_chase_card_is_not(self):
        priced = [(f"c{i}", 1000 + i, 1.0 + i * 0.1) for i in range(8)] + [("pumped", 1005, 90.0),
                                                                          ("chase", 3, 50000.0)]
        out = D.auto_outliers(priced)
        self.assertEqual(out, {"pumped"})

    def test_manual_in_overrides_automatic_outlier(self):
        cards = [{"name": f"C{i}", "weight": 1000, "drop": {"areas": ["MapWorldsDunes"]}} for i in range(6)]
        model = D.build(cards, MAPS, GLOBALS)
        prices = {key(f"C{i}"): 1.0 + 0.1 * i for i in range(5)}
        prices[key("C5")] = 500.0
        self.assertTrue(D.explore(model, prices)["maps"][0]["n_excluded"])
        self.assertFalse(D.explore(model, prices, {key("C5"): "in"})["maps"][0]["n_excluded"])

    def test_cards_the_filter_hides_do_not_count_unless_flagged_in(self):
        hide = {key("Hope")}
        ct = D.explore(self.model, self.prices, hidden=hide)["maps"][0]
        self.assertAlmostEqual(ct["ev"], 30.0)
        hope = next(r for r in ct["card_rows"] if r["name"] == "Hope")
        self.assertTrue(hope["excluded"] and hope["filter_hidden"])
        ct = D.explore(self.model, self.prices, {key("Hope"): "in"}, hidden=hide)["maps"][0]
        self.assertAlmostEqual(ct["ev"], 31.8)

    def test_ev_colour_runs_red_to_green(self):
        self.assertEqual(D.ev_color(0), "#c84034")
        self.assertEqual(D.ev_color(1), "#40ba60")


class Cache(unittest.TestCase):
    def test_fresh_cache_is_used_and_stale_cache_survives_offline(self):
        path = os.path.join(tempfile.mkdtemp(), "dc.json")
        raw = {"moe_cards": CARDS, "moe_maps": MAPS, "moe_globals": GLOBALS, "wc_cards": None, "wc_league": None}
        calls = []
        model, err = D.load(path=path, fetch=lambda: calls.append(1) or raw, now=lambda: 1000.0)
        self.assertIsNone(err)
        self.assertIn("Dunes", model["maps"])
        D.load(path=path, fetch=lambda: calls.append(1) or raw, now=lambda: 2000.0)
        self.assertEqual(len(calls), 1)                                          # still fresh

        def offline():
            raise OSError("no network")
        model, err = D.load(path=path, fetch=offline, now=lambda: 1000.0 + D.MAX_AGE + 1)
        self.assertIn("Dunes", model["maps"])
        self.assertIn("offline", err)
        model, err = D.load(path=os.path.join(tempfile.mkdtemp(), "none.json"), fetch=offline)
        self.assertIsNone(model)
        self.assertIn("no network", err)


if __name__ == "__main__":
    unittest.main()
