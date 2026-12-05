"""Quick price: what the bubble says at each step, the engine's quick path and the bubble's life (no display)."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import stub_tk
stub_tk.install()
from unittest import mock

from shrimp.ui import quick, theme as T


def state(**kw):
    s = {"display_name": "Kaom's Heart", "rarity": "Unique", "item": {"category": "armour.chest"}, "quick": True}
    s.update(kw)
    return s


class BubbleText(unittest.TestCase):
    def test_before_the_item_is_read(self):
        title, col, price, sub = quick.bubble_text(None)
        self.assertEqual((title, price), ("Pricing...", None))

    def test_ninja_figure_while_trade_searches(self):
        title, col, price, sub = quick.bubble_text(state(ninja={"chaos": 420.0}))
        self.assertEqual(title, "Kaom's Heart")
        self.assertEqual(col, T.rarity_color("Unique", "armour.chest"))
        self.assertEqual(price, ("ninja", 420.0))
        self.assertIn("searching", sub)

    def test_trade_result_with_floor_and_confidence(self):
        res = {"total": 37, "confidence": "low", "valuation": {"floor": 300.0, "realistic": 380.0, "high": 500.0}}
        title, col, price, sub = quick.bubble_text(state(), res)
        self.assertEqual(price, ("trade", 380.0))
        self.assertIn("37 listed", sub)
        self.assertIn("floor 300c", sub)
        self.assertIn("low confidence", sub)

    def test_floor_in_divines_when_the_price_is(self):
        res = {"total": 9, "valuation": {"floor": 330.0, "realistic": 385.0}}
        sub = quick.bubble_text(state(), res, div=110.0)[3]
        self.assertIn("floor 3.00 div", sub)
        self.assertNotIn("330c", sub)

    def test_floor_close_to_the_price_is_not_repeated(self):
        res = {"total": 5, "confidence": "high", "valuation": {"floor": 99.0, "realistic": 100.0}}
        sub = quick.bubble_text(state(), res)[3]
        self.assertEqual(sub, "5 listed")

    def test_nothing_listed_shows_no_price(self):
        self.assertEqual(quick.bubble_text(state(), {"total": 0, "valuation": None})[2:], (None, "nothing listed"))
        self.assertEqual(quick.bubble_text(state(), {"total": 3, "valuation": None})[3], "3 listed - no usable price")

    def test_unidentified_unique_asks_for_the_window(self):
        st = state(unid={"candidates": [{"name": "a"}, {"name": "b"}], "pick": None})
        title, col, price, sub = quick.bubble_text(st)
        self.assertIsNone(price)
        self.assertIn("2 possible uniques", sub)

    def test_error(self):
        title, col, price, sub = quick.bubble_text(state(), error="The game did not copy anything.\nHover ...")
        self.assertEqual((title, col, price, sub), ("Could not price it", T.CORAL, None,
                                                    "The game did not copy anything."))


class FakeUI:
    def __init__(self):
        self.calls = []

    def post(self, fn, *a):
        self.calls.append((fn.__name__, a))

    def quick_start(self, cursor):
        pass

    def wake(self, *a):
        pass

    def price_error(self, msg):
        pass


class EngineQuickPath(unittest.TestCase):
    def setUp(self):
        from shrimp.engine import Engine
        self.ui = FakeUI()
        self.eng = Engine({"hotkeys": {}, "ninja_refresh_minutes": 60, "listings_fetch": 10}, self.ui)

    def test_quick_check_shows_the_bubble_not_the_window(self):
        self.eng.ready.set()
        with mock.patch("shrimp.engine.winutil.cursor_pos", return_value=(500, 400)), \
                mock.patch("shrimp.engine.clipboard.grab_item_text", return_value=None):
            self.eng.check(quick=True)
        names = [c[0] for c in self.ui.calls]
        self.assertEqual(names, ["quick_start", "price_error"])
        self.assertEqual(self.ui.calls[0][1], ((500, 400),))

    def test_normal_check_still_wakes_the_window(self):
        self.eng.ready.set()
        with mock.patch("shrimp.engine.winutil.cursor_pos", return_value=(500, 400)), \
                mock.patch("shrimp.engine.clipboard.grab_item_text", return_value=None):
            self.eng.check()
        self.assertEqual([c[0] for c in self.ui.calls], ["wake", "price_error"])

    def test_quick_while_loading(self):
        with mock.patch("shrimp.engine.winutil.cursor_pos", return_value=(1, 2)):
            self.eng.check(quick=True)
        self.assertEqual([c[0] for c in self.ui.calls], ["quick_start", "price_error"])

    def test_the_quick_flag_rides_on_the_state(self):
        seen = []
        self.eng.ready.set()
        with mock.patch.object(self.eng, "_price_text", side_effect=lambda *a: seen.append(a)), \
                mock.patch("shrimp.engine.winutil.cursor_pos", return_value=(1, 2)), \
                mock.patch("shrimp.engine.clipboard.grab_item_text", return_value="Rarity: Unique\n"):
            self.eng.check(quick=True)
        self.assertTrue(seen[0][-1])


class FakeEngine:
    ninja = None

    def currency_icon(self, name):
        return None


class FakePriceTab:
    state = None


class FakeApp:
    def __init__(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.icons = None
        self.engine = FakeEngine()
        self.cfg = {"leave_margin": 70}
        self.market = None
        self.woken, self.tabs = [], []

    def monitor_rect(self):
        return {"left": 0, "top": 0, "width": 1920, "height": 1080}

    def wake(self, cursor, mon, locked):
        self.woken.append(cursor)

    def show_tab(self, key):
        self.tabs.append(key)

    def _price(self):
        return FakePriceTab()


class Bubble(unittest.TestCase):
    def setUp(self):
        self.app = FakeApp()
        self.b = quick.QuickBubble(self.app)
        self.shown = []
        self.b._render = lambda what: self.shown.append(what)
        self.b._place = lambda cursor: None

    def test_fills_in_and_finishes(self):
        self.b.start((100, 200))
        self.assertTrue(self.b.visible)
        self.assertEqual(self.shown[-1][0], "Pricing...")
        st = state(ninja={"chaos": 50.0})
        self.b.update(st)
        self.assertEqual(self.shown[-1][2], ("ninja", 50.0))
        self.assertIsNone(self.b._done_at)                 # still searching: the timer has not started
        self.b.update(st, {"total": 4, "valuation": {"floor": 40.0, "realistic": 42.0}})
        self.assertEqual(self.shown[-1][2], ("trade", 42.0))
        self.assertIsNotNone(self.b._done_at)

    def test_an_error_without_state_keeps_the_items_name_out(self):
        self.b.start((1, 1))
        self.b.update(None, error="boom")
        self.assertEqual(self.shown[-1][0], "Could not price it")

    def test_hidden_bubble_ignores_late_results(self):
        self.b.update(state())
        self.assertEqual(self.shown, [])

    def test_closes_when_the_cursor_leaves_after_it_is_done(self):
        self.b.start((100, 200))
        self.b.update(state(), {"total": 1, "valuation": {"realistic": 5.0}})
        self.b.rect = lambda: (122, 218, 200, 80)
        with mock.patch("shrimp.ui.quick.winutil.cursor_pos", return_value=(900, 900)), \
                mock.patch("shrimp.ui.quick.winutil.ctrl_held", return_value=False):
            self.b._poll()
        self.assertFalse(self.b.visible)

    def test_holding_ctrl_keeps_it(self):
        self.b.start((100, 200))
        self.b.rect = lambda: (122, 218, 200, 80)
        with mock.patch("shrimp.ui.quick.winutil.cursor_pos", return_value=(900, 900)), \
                mock.patch("shrimp.ui.quick.winutil.ctrl_held", return_value=True):
            self.b._poll()
        self.assertTrue(self.b.visible)

    def test_click_opens_the_window_with_this_check(self):
        self.b.start((100, 200))
        st = state()
        self.b.update(st)
        self.b.open_full()
        self.assertFalse(self.b.visible)
        self.assertEqual(self.app.woken, [(100, 200)])
        self.assertEqual(self.app.tabs, ["price"])
        self.assertFalse(st["quick"])                      # later steps of this check go to the window only


class AppRouting(unittest.TestCase):
    """The app sends a quick check's steps to the bubble, and only a quick check's."""
    def setUp(self):
        from shrimp.config import load_config
        from shrimp.ui.app import App
        self.app = App(dict(load_config()))
        self.got = []
        self.app.quick.update = lambda st, res=None, error=None: self.got.append((st, res, error))
        self.app.quick.start = lambda cursor: setattr(self.app.quick, "visible", True)

    def test_routing(self):
        self.app._to_bubble(state(quick=False))
        self.assertEqual(self.got, [])
        st = state()
        self.app._to_bubble(st, {"total": 1})
        self.assertEqual(self.got, [(st, {"total": 1}, None)])

    def test_escape_hides_the_bubble_first(self):
        self.app.quick_start((5, 5))
        hidden = []
        self.app.quick.hide = lambda: (hidden.append(1), setattr(self.app.quick, "visible", False))
        self.app.escape()
        self.assertEqual(hidden, [1])

    def test_hotkey_is_listed_in_settings(self):
        from shrimp.config import DEFAULT_CONFIG
        from shrimp.ui.tab_misc import SettingsTab
        self.assertEqual(DEFAULT_CONFIG["hotkeys"]["quick"], "alt+d")
        self.assertIn("quick", dict(SettingsTab.HOTKEYS))


if __name__ == "__main__":
    unittest.main()
