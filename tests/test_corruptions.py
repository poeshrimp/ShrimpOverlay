"""Corruptions (game odds per base x corrupted listings) and bulk-exchange depth."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402
import stub_tk
stub_tk.install()

from shrimp import corruptions as C, trade, vaal, watch  # noqa: E402

DATA = {"mods": [
    {"id": "Life1", "text": "(4-6)% increased maximum Life", "level": 1, "w": [["body_armour", 1000], ["default", 0]]},
    {"id": "Gem", "text": "+1 to Level of Socketed Gems", "level": 1, "w": [["body_armour", 1000], ["default", 0]]},
    {"id": "Chaos", "text": "(6-4)% reduced Chaos Damage taken", "level": 45,
     "w": [["body_armour", 500], ["default", 0]]},
    {"id": "MaxRes", "text": "+1% to all maximum Resistances", "level": 80, "w": [["body_armour", 500], ["default", 0]]},
    {"id": "Ring", "text": "Cannot be Poisoned", "level": 1, "w": [["ring", 1000], ["default", 0]]},
    {"id": "Ignored", "text": "Adds 1 to 2 Fire Damage", "level": 1, "w": [["armour", 0], ["body_armour", 900]]}],
    "bases": {"Vaal Regalia": ["body_armour", "armour", "default"], "Two-Stone Ring": ["ring", "default"]}}


def listing(i, chaos, implicits):
    return {"id": f"l{i}", "chaos": chaos, "item": {"mods": [{"kind": "implicit", "text": t} for t in implicits]}}


class ScanModes(unittest.TestCase):
    def test_queries(self):
        cheap = watch.corrupted_query("Headhunter", "Leather Belt")
        self.assertEqual(cheap["sort"], {"price": "asc"})
        self.assertNotIn("stats", cheap["query"])
        dear = watch.corrupted_query("Headhunter", "Leather Belt", mode="dear", max_chaos=1500.7)
        self.assertEqual(dear["sort"], {"price": "desc"})
        self.assertEqual(dear["query"]["filters"]["trade_filters"]["filters"]["price"], {"max": 1500})   # no 999-mirror asks
        dbl = watch.corrupted_query("Headhunter", "Leather Belt", mode="double")
        self.assertEqual(dbl["query"]["stats"][0]["filters"],
                         [{"id": "pseudo.pseudo_number_of_implicit_mods", "value": {"min": 2}}])
        self.assertEqual(dbl["sort"], {"price": "asc"})
        for q in (cheap, dear, dbl):
            self.assertEqual(q["query"]["filters"]["misc_filters"]["filters"]["corrupted"], {"option": "true"})

    def test_double_pairs(self):
        ls = [listing(0, 500, ["+26% to Item Rarity", "12% increased Movement Speed during any Flask Effect"]),
              listing(1, 300, ["9% increased Movement Speed during any Flask Effect", "+20% to Item Rarity"]),
              listing(2, 900, ["Hatred has 15% increased Aura Effect", "Determination has 16% increased Aura Effect"]),
              listing(3, 50, ["+40 to maximum Life"]),                              # its own implicit only
              listing(4, 60, ["+40 to maximum Life", "+1 to Level of Socketed Gems"])]  # a single corruption added
        rows = watch.double_summary(ls, ["+(25-40) to maximum Life"], lambda l: l["chaos"])
        self.assertEqual(len(rows), 2)                                          # order of the two does not matter
        aura, rar = rows                                                        # dearest floor first
        self.assertEqual((aura["n"], aura["floor"]), (1, 900))
        self.assertEqual((rar["n"], rar["floor"], rar["median"], rar["top"]), (2, 300, 500, 500))
        self.assertIn("20-26% to Item Rarity", rar["implicit"])
        self.assertIn("9-12% increased Movement Speed", rar["implicit"])
        self.assertEqual(len(rar["parts"]), 2)

    def test_engine_scans_each_mode_once(self):
        import threading
        from shrimp import engine as E
        calls = []

        def fake_search(league, body, n_fetch=10, spread=False):
            calls.append((body, n_fetch, spread))
            return {"total": 1, "listings": [listing(0, 10, ["+1 to Level of Socketed Gems", "Cannot be Poisoned"])]}

        class Fake:
            DEAR_CAP, CORRUPT_CACHE_S, league = 50, 3600, "Standard"
            ninja = type("N", (), {"rates": {}, "league": "Standard"})()
            ui = type("U", (), {"post": staticmethod(lambda fn: fn())})()
            unique_base = lambda self, name: "Leather Belt"
            scan_corruptions, cached_corruptions = E.Engine.scan_corruptions, E.Engine.cached_corruptions
        f, orig, orig_chaos = Fake(), trade.search_and_fetch, trade.to_chaos
        trade.search_and_fetch, trade.to_chaos = fake_search, lambda l, rates: l["chaos"]
        try:
            got = {}
            for mode in ("cheap", "dear", "double"):
                ev = threading.Event()
                f.scan_corruptions("Headhunter", [], lambda res, rows, m=mode: (got.__setitem__(m, rows), ev.set()),
                                   mode=mode, ref_chaos=100)
                self.assertTrue(ev.wait(5))
            self.assertEqual([(c[1], c[2]) for c in calls], [(40, True), (20, False), (20, False)])
            self.assertEqual(calls[1][0]["query"]["filters"]["trade_filters"]["filters"]["price"], {"max": 5000})
            self.assertEqual(got["double"][0]["n"], 1)                          # grouped by pair
            self.assertIn(" + ", got["double"][0]["implicit"])
            self.assertIsNotNone(f.cached_corruptions("Headhunter", "dear"))
            f.scan_corruptions("Headhunter", [], lambda res, rows: None, mode="double")
            self.assertEqual(len(calls), 3)                                     # cached: no new request
        finally:
            trade.search_and_fetch, trade.to_chaos = orig, orig_chaos

    def test_summary_has_top(self):
        ls = [listing(0, 100, ["+1 to Level of Socketed Gems"]), listing(1, 140, ["+1 to Level of Socketed Gems"])]
        g = watch.corruption_summary(ls, [], lambda l: l["chaos"])[0]
        self.assertEqual((g["floor"], g["top"]), (100, 140))


class Odds(unittest.TestCase):
    def test_first_matching_tag_decides(self):
        self.assertEqual(C.weight(DATA["mods"][5], ["body_armour", "armour"]), 0)   # "armour" comes first: 0

    def test_outcomes_by_item_level(self):
        o = C.outcomes("Vaal Regalia", 84, DATA)
        self.assertEqual([r["text"] for r in o], ["(4-6)% increased maximum Life", "+1 to Level of Socketed Gems",
                                                  "(4-6)% reduced Chaos Damage taken",           # range put low-high
                                                  "+1% to all maximum Resistances"])
        self.assertAlmostEqual(sum(r["chance"] for r in o), 1.0)
        self.assertAlmostEqual(o[0]["chance"], 1000 / 3000)
        low = C.outcomes("Vaal Regalia", 40, DATA)                     # level 45 / 80 implicits need the level
        self.assertEqual(len(low), 2)
        self.assertEqual(C.outcomes("Unknown Base", 84, DATA), [])

    def test_bundled_data(self):
        d = C.load()
        self.assertGreater(len(d["mods"]), 150)
        o = C.outcomes("Vaal Regalia")
        self.assertGreater(len(o), 10)
        self.assertAlmostEqual(sum(r["chance"] for r in o), 1.0)


class Table(unittest.TestCase):
    def rows(self):
        ls = [listing(0, 100, ["+1 to Level of Socketed Gems"]), listing(1, 140, ["+1 to Level of Socketed Gems"]),
              listing(2, 60, ["5% increased maximum Life"]), listing(3, 70, ["+30 to maximum Life"]),
              listing(4, 900, ["Some old implicit"])]
        return watch.corruption_summary(ls, ["+30 to maximum Life"], lambda l: l["chaos"])

    def test_prices_joined_by_text(self):
        t = C.table("Vaal Regalia", 84, self.rows(), price_now=80, data=DATA)
        by = {o["text"]: o for o in t["outcomes"]}
        self.assertEqual((by["+1 to Level of Socketed Gems"]["n"], by["+1 to Level of Socketed Gems"]["median"]),
                         (2, 140))
        self.assertEqual(by["(4-6)% increased maximum Life"]["median"], 60)
        self.assertIsNone(by["+1% to all maximum Resistances"]["median"])          # not listed: no price, no guess
        self.assertAlmostEqual(t["coverage"], 2000 / 3000)
        self.assertAlmostEqual(t["value"], (1000 * 60 + 1000 * 140) / 2000)
        self.assertEqual(t["best"][0]["text"], "+1 to Level of Socketed Gems")
        self.assertEqual([r["implicit"] for r in t["unmatched"]], ["Some old implicit"])
        self.assertGreater(by["+1 to Level of Socketed Gems"]["vs"], 1)

    def test_too_little_priced_gives_no_value(self):
        ls = [listing(0, 500, ["+1% to all maximum Resistances"])]
        t = C.table("Vaal Regalia", 84, watch.corruption_summary(ls, [], lambda l: l["chaos"]), 100, DATA)
        self.assertIsNone(t["value"])                                   # 500 / 3000 of the odds priced

    def test_vaal_uses_the_weighted_value(self):
        r = vaal.expected(100, self.rows(), (300, "game odds x prices"))
        self.assertEqual(r["outcomes"][1][2], 300)
        self.assertEqual(r["outcomes"][1][3], "game odds x prices")


class Depth(unittest.TestCase):
    OFFERS = [{"amount": 1.0, "currency": "chaos", "stock": 100, "account": "a"},
              {"amount": 1.0, "currency": "chaos", "stock": 50, "account": "b"},
              {"amount": 1.04, "currency": "chaos", "stock": 300, "account": "c"},
              {"amount": 1.2, "currency": "chaos", "stock": 1000, "account": "d"},
              {"amount": 0.01, "currency": "divine", "stock": None, "account": "e"}]     # no stock: not counted
    RATES = {"chaos": 1, "divine": 200}

    def test_levels(self):
        d = trade.exchange_depth(self.OFFERS, self.RATES)
        self.assertEqual(d["best"], 1.0)
        self.assertEqual([(l["stock"], l["sellers"]) for l in d["levels"]], [(150, 2), (450, 3), (450, 3), (1450, 4)])
        self.assertEqual((d["offers"], d["stocked"]), (5, 4))

    def test_cost_to_buy(self):
        d = trade.exchange_depth(self.OFFERS, self.RATES)
        avg, got = trade.cost_to_buy(d, 200)
        self.assertEqual(got, 200)
        self.assertAlmostEqual(avg, (150 * 1.0 + 50 * 1.04) / 200)
        self.assertEqual(trade.cost_to_buy(d, 5000)[1], 1450)            # the offers cover only so many

    def test_text(self):
        d = trade.exchange_depth(self.OFFERS, self.RATES)
        t = trade.depth_text(d, qty=200)
        self.assertTrue(t.startswith("Depth: 150 at the best price (2 sellers)"))
        self.assertIn("450 within 5%", t)
        self.assertNotIn("within 10%", t)                               # no more than at 5%: left out
        self.assertIn("200 cost", t)
        self.assertEqual(trade.depth_text(None), "")
        self.assertIsNone(trade.exchange_depth([{"amount": 1, "currency": "chaos"}], self.RATES))


class PricePanel(unittest.TestCase):
    def test_corruptions_panel_opens(self):
        from shrimp.config import load_config
        from shrimp.ui.app import App
        from shrimp.ui.tab_price import PriceTab
        app = App(dict(load_config()))
        app.post = lambda fn, *a: fn(*a)
        tab = PriceTab(app, app.content)
        tab.state = st = {"parsed": {"rarity": "Unique", "name": "Test", "base": "Vaal Regalia", "item_level": 84,
                                     "flags": set(), "mods": []}}
        tab._vaal_price = 80
        seen = []
        orig = tab._corruptions
        tab._corruptions = lambda t: seen.append(t) or orig(t)
        tab._vaal_show(st, Table().rows())
        self.assertEqual(len(seen), 1)
        self.assertGreater(len(seen[0]["outcomes"]), 10)              # the bundled game data for Vaal Regalia
        import tkinter as tk
        tab._corruption_rows(tk.Frame(tab.vaal_box), seen[0])          # the opened table builds


if __name__ == "__main__":
    unittest.main()
