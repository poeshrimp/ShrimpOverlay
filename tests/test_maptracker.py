"""Map tracker: Client.txt lines -> map runs (time, side areas, hideout), loot from price checks, div/map and div/h per
strategy, persistence, and the hooks (engine, log reader, Atlas tab) - no game, no network, no display."""
import os, sys, tempfile, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import stub_tk
stub_tk.install()

from shrimp import maptracker as MT

T0 = time.mktime((2026, 12, 5, 14, 0, 0, 0, 0, -1))


def stamp(t):
    return time.strftime("%Y/%m/%d %H:%M:%S", time.localtime(t))


def gen(t, area, level=83, seed="111"):
    return f'{stamp(t)} 123 abc [DEBUG Client 99] Generating level {level} area "{area}" with seed {seed}'


def enter(t, name):
    return f"{stamp(t)} 124 abc [INFO Client 99] : You have entered {name}."


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def tracker(clock=None):
    path = os.path.join(tempfile.mkdtemp(), "mt.json")
    return MT.Tracker(path, now=clock or Clock(T0)), path


class Parsing(unittest.TestCase):
    def test_area_kind(self):
        self.assertEqual(MT.area_kind("MapWorldsCitySquare", 83), "map")
        self.assertEqual(MT.area_kind("HideoutLuxurious", 70), "rest")
        self.assertEqual(MT.area_kind("1_1_town", 1), "rest")
        self.assertEqual(MT.area_kind("AbyssLeague2", 83), "side")
        self.assertEqual(MT.area_kind("MapWorldsCitySquare", 40), "side")      # not an endgame map
        self.assertEqual(MT.map_name("MapWorldsCitySquare"), "City Square")

    def test_line_time(self):
        self.assertEqual(MT.line_time(enter(T0 + 5, "x"), 0), T0 + 5)
        self.assertEqual(MT.line_time("garbage", 7), 7)


class Runs(unittest.TestCase):
    def test_map_time_side_area_hideout_and_resume(self):
        tr, _ = tracker()
        tr.set_strategy("essence_alch")
        tr.feed(gen(T0, "MapWorldsCitySquare"))
        tr.feed(enter(T0 + 1, "City Square"))
        self.assertEqual(len(tr.runs), 1)
        r = tr.runs[0]
        self.assertEqual((r["name"], r["level"], r["strategy"]), ("City Square", 83, "essence_alch"))
        tr.feed(gen(T0 + 100, "AbyssLeague2", seed="9"))                    # a depth entered from the map counts
        tr.feed(enter(T0 + 101, "Abyssal Depths"))
        tr.feed(enter(T0 + 161, "City Square"))                           # back through the portal: no Generating
        tr.feed(gen(T0 + 300, "HideoutLuxurious", 70, "1"))
        tr.feed(enter(T0 + 301, "Luxurious Hideout"))
        self.assertAlmostEqual(r["secs"], 300)                            # 1 -> 301, depth included
        self.assertIsNone(tr.since)
        tr.feed(enter(T0 + 400, "City Square"))                           # same instance again: resumes
        tr.feed(enter(T0 + 450, "Luxurious Hideout"))
        self.assertEqual(len(tr.runs), 1)
        self.assertAlmostEqual(r["secs"], 350)

    def test_new_map_starts_a_new_run_same_seed_does_not(self):
        tr, _ = tracker()
        tr.feed(gen(T0, "MapWorldsDunes", seed="5"))
        tr.feed(enter(T0, "Dunes"))
        tr.feed(gen(T0 + 60, "MapWorldsDunes", seed="5"))                  # the same instance regenerated
        tr.feed(enter(T0 + 60, "Dunes"))
        self.assertEqual(len(tr.runs), 1)
        tr.feed(gen(T0 + 120, "MapWorldsStrand", seed="6"))
        tr.feed(enter(T0 + 120, "Strand"))
        self.assertEqual([r["name"] for r in tr.runs], ["Dunes", "Strand"])
        self.assertNotIn("open", tr.runs[0])

    def test_town_side_area_does_not_count(self):
        tr, _ = tracker()
        tr.feed(gen(T0, "HideoutX", 70))
        tr.feed(enter(T0, "X Hideout"))
        tr.feed(gen(T0 + 5, "Delve_Main", 83))                             # delve from the hideout: not a map
        tr.feed(enter(T0 + 5, "Azurite Mine"))
        self.assertEqual(tr.runs, [])
        self.assertIsNone(tr.since)


class Loot(unittest.TestCase):
    def setUp(self):
        self.clock = Clock(T0)
        self.tr, self.path = tracker(self.clock)
        self.tr.feed(gen(T0, "MapWorldsCitySquare"))
        self.tr.feed(enter(T0, "City Square"))

    def test_loot_in_map_and_within_grace_only(self):
        tr = self.tr
        self.clock.t = T0 + 30
        self.assertTrue(tr.loot("Divine Orb", 200))
        tr.feed(enter(T0 + 60, "Luxurious Hideout"))
        self.clock.t = T0 + 60 + MT.LOOT_GRACE - 1
        self.assertTrue(tr.loot("Essence of Envy", 5))
        self.clock.t = T0 + 60 + MT.LOOT_GRACE + 1
        self.assertFalse(tr.loot("late", 5))
        self.assertEqual([x["name"] for x in tr.runs[0]["loot"]], ["Divine Orb", "Essence of Envy"])

    def test_switch_off_manual_still_counts_and_removal(self):
        tr = self.tr
        tr.set_log_checks(False)
        self.assertFalse(tr.loot("Chaos", 1))
        self.assertTrue(tr.loot("added by hand", 50, manual=True))
        rid = tr.runs[0]["id"]
        tr.remove_loot(rid, 0)
        self.assertEqual(tr.runs[0]["loot"], [])
        self.assertFalse(tr.loot("zero", 0, manual=True))
        tr.remove_run(rid)
        self.assertEqual(tr.runs, [])
        self.assertIsNone(tr.cur)

    def test_finish_stops_counting(self):
        self.clock.t = T0 + 50
        self.tr.finish()
        self.assertFalse(self.tr.loot("x", 10))
        self.assertAlmostEqual(self.tr.runs[0]["secs"], 50)

    def test_persists(self):
        self.tr.loot("Divine Orb", 200)
        self.tr.set_strategy("ritual_ten")
        again = MT.Tracker(self.path, now=self.clock)
        self.assertEqual(again.strategy, "ritual_ten")
        self.assertEqual(again.runs[0]["loot"][0]["chaos"], 200)
        self.assertIs(again.cur, again.runs[-1])                          # the open run is still open
        self.assertTrue(again.loot("more", 1))


class Stats(unittest.TestCase):
    def test_per_map_per_hour_session_and_cost(self):
        clock = Clock(T0)
        tr, _ = tracker(clock)
        tr.set_strategy("a")
        t = T0
        for i in range(3):                                                # three 5-minute maps, 2 minutes apart
            tr.feed(gen(t, "MapWorldsDunes", seed=str(i)))
            tr.feed(enter(t, "Dunes"))
            clock.t = t + 10
            tr.loot("loot", 100)
            tr.feed(enter(t + 300, "My Hideout"))
            t += 420
        tr.set_strategy("b")
        tr.feed(gen(t + 3600, "MapWorldsStrand", seed="x"))               # an hour later, other strategy
        tr.feed(enter(t + 3600, "Strand"))
        tr.feed(enter(t + 3660, "My Hideout"))
        s = tr.stats("a", cost=10)
        self.assertEqual(s["maps"], 3)
        self.assertAlmostEqual(s["secs"], 900)
        self.assertAlmostEqual(s["session"], 900 + 2 * 120)              # the short gaps count
        self.assertAlmostEqual(s["net"], 300 - 30)
        self.assertAlmostEqual(s["per_map"], 90)
        self.assertAlmostEqual(s["per_hour"], 270 / 900 * 3600)
        self.assertAlmostEqual(s["per_hour_session"], 270 / 1140 * 3600)
        per = tr.by_strategy({"a": 10})
        self.assertEqual(set(per), {"a", "b"})
        self.assertEqual(per["b"]["maps"], 1)
        self.assertEqual(MT.fmt_secs(3725), "1h 02m")
        self.assertEqual(MT.fmt_secs(65), "1m 05s")


class Hooks(unittest.TestCase):
    def test_engine_counts_price_x_stack(self):
        from shrimp.engine import Engine
        got = []

        class Tr:
            def loot(self, name, chaos):
                got.append((name, chaos))
        eng = Engine.__new__(Engine)
        eng.tracker = Tr()
        eng._track_loot({"parsed": {"stack": 7}}, {"name": "Essence of Envy", "chaos": 3.0})
        eng._track_loot({"parsed": {}, "ninja": {"chaos": 2.0}}, {"name": "Card", "chaos": None})
        eng._track_loot({"parsed": {}}, {"name": "unpriced", "chaos": None})
        self.assertEqual(got, [("Essence of Envy", 21.0), ("Card", 2.0)])

    def test_log_reader_feeds_listeners_with_companion_off(self):
        from shrimp.config import load_config
        from shrimp.ui.app import App
        from shrimp.ui.trade_popup import TradeCompanion
        app = App(dict(load_config()))
        app.cfg["trade_companion"] = False
        tc = TradeCompanion(app, find_exe=lambda: None, tail_cls=None)
        seen, fed = [], []
        tc.companion.feed = fed.append
        tc.listeners.append(seen.append)
        tc._feed("a line")
        self.assertEqual((seen, fed), (["a line"], []))
        app.cfg["trade_companion"] = True
        tc._feed("b")
        self.assertEqual((seen, fed), (["a line", "b"], ["b"]))

    def test_atlas_tab_tracker_view(self):
        from shrimp.config import load_config
        from shrimp.ui.app import App
        from shrimp.ui.tab_atlas import AtlasTab
        from shrimp import atlas_guide as G
        app = App(dict(load_config()))
        app.post = lambda fn, *a: fn(*a)

        class Eng:
            divcards = None

            class ninja:
                rates = {"divine": 200.0}
        app.engine = Eng()
        clock = Clock(T0)
        app.tracker, _ = tracker(clock)
        tab = AtlasTab(app, app.content)
        tab.track("essence_alch")
        self.assertEqual(app.tracker.strategy, "essence_alch")
        app.tracker.feed(gen(T0, "MapWorldsDunes"))
        app.tracker.feed(enter(T0, "Dunes"))
        clock.t = T0 + 600
        app.tracker.loot("Divine Orb", 200)
        tab.set_view("tracker")
        self.assertEqual(tab.money(400), "2.00 div")
        self.assertIn("1 maps", tab.stats_line(app.tracker.stats("essence_alch")))
        var = type("V", (), {"v": "1.5div", "get": lambda s: s.v, "set": lambda s, x: setattr(s, "v", x)})()
        tab._add_manual(var)
        self.assertEqual(app.tracker.runs[0]["loot"][-1]["chaos"], 300.0)
        self.assertEqual(var.v, "")
        cv = type("V", (), {"get": lambda s: "25c"})()
        tab._set_cost("essence_alch", cv)
        self.assertEqual(tab.cost("essence_alch"), 25.0)
        tab._toggle_run(app.tracker.runs[0]["id"])
        tab.track("essence_alch")                                       # pressing again stops tracking it
        self.assertIsNone(app.tracker.strategy)
        self.assertIn("essence_alch", G.STRATEGIES)


if __name__ == "__main__":
    unittest.main()
