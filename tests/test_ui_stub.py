"""Headless checks of the UI plumbing (queue bridge, safe quit, tab bar) with a stub Tk."""
import os, sys, threading, time, types, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import stub_tk
stub_tk.install()
from shrimp.config import load_config


class Plumbing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from shrimp.ui.app import App
        cls.App = App
        cls.cfg = load_config()

    def make(self):
        return self.App(dict(self.cfg))

    def test_worker_threads_only_queue_work(self):
        app = self.make()
        out = []
        t = threading.Thread(target=lambda: [app.post(out.append, i) for i in range(5)])
        t.start(); t.join()
        self.assertEqual(out, [])                 # nothing ran off-thread
        app._drain()
        self.assertEqual(out, [0, 1, 2, 3, 4])    # all ran on the "Tk" thread

    def test_failing_task_does_not_kill_the_queue(self):
        app = self.make()
        out = []
        app.post(lambda: 1 / 0)
        app.post(out.append, "after")
        app._drain()
        self.assertEqual(out, ["after"])

    def test_quit_from_another_thread(self):
        import shrimp.ui.app as A
        app = self.make()
        hooks = []
        app.on_quit.append(lambda: hooks.append("cleanup"))
        real = A.os._exit
        A.os._exit = lambda code: hooks.append(("exit", code))
        try:
            threading.Thread(target=app.quit).start()
            time.sleep(0.05)
            app._drain()
            self.assertEqual(hooks[0], "cleanup")
            self.assertTrue(app._quitting)
            app.quit(); app._drain()               # a second quit is harmless
        finally:
            A.os._exit = real

    def test_title_bar_icon_buttons_select_tabs(self):
        app = self.make()
        hb = app.header
        self.assertIs(app.tabbar, hb)
        hb._layout()
        picked = []
        hb.on_select = picked.append
        c = hb._centers()
        self.assertEqual([z for z in c if z.startswith("tab:")][::-1],
                         ["tab:price", "tab:economy", "tab:trends", "tab:items", "tab:cards", "tab:atlas", "tab:regex", "tab:live", "tab:history", "tab:settings"])
        self.assertLess(c["tab:settings"], c["hide"])                   # window buttons stay right-most
        y = hb.H / 2
        self.assertEqual(hb._zone(c["tab:economy"], y), "tab:economy")
        self.assertIsNone(hb._zone(40, y))                               # the brand area drags the window
        hb._click(types.SimpleNamespace(x=c["tab:economy"], y=y))
        self.assertEqual((hb.current, picked), ("economy", ["economy"]))
        closed = []
        hb.on_close = lambda: closed.append(1)
        hb._click(types.SimpleNamespace(x=c["close"], y=y))
        self.assertEqual(closed, [1])

    def test_hover_shows_the_tab_name_and_sweeps_once(self):
        app = self.make()
        hb = app.header
        hb._layout()
        hb.select("price", notify=False)
        self.assertEqual(hb._label_text()[0], "PRICE CHECK")
        hb._set_hover("tab:history")
        self.assertEqual(hb._label_text()[0], "HISTORY")
        n = 0
        while hb._sheen_run and n < 50:
            hb._sheen_step()
            n += 1
        self.assertFalse(hb._sheen_run)                                  # the sweep stops by itself
        hb._set_hover(None)
        self.assertEqual(hb._label_text()[0], "PRICE CHECK")

    def test_clicking_a_header_button_does_not_drag_or_pin(self):
        app = self.make()
        app.header._layout()
        app.set_locked(False)
        c = app.header._centers()
        app._drag_start(types.SimpleNamespace(x=c["tab:cards"], y=app.header.H / 2, x_root=0, y_root=0))
        self.assertIsNone(app._drag)
        self.assertFalse(app.locked)

    def test_header_shine_reports_progress(self):
        app = self.make()
        pushed = []
        app.header.on_shine = pushed.append
        app.header._layout()
        t0 = app.header._t0
        for k in range(10):
            app.header._tick(t0 + 0.2 * k)
        self.assertTrue(pushed and all(0.0 <= p <= 1.0 for p in pushed))
        app.header._tick(t0 + 5.0)                  # resting phase: shine hidden, no push
        self.assertTrue(app.header._shine_on is False)

    def test_transient_window_closes_when_the_mouse_moves_away(self):
        import shrimp.ui.app as A
        app = self.make()
        hides = []
        app.hide = lambda *a, **k: hides.append(1)
        app.visible, app.locked = True, False
        app._anchor = (100, 100)
        app._wake_time = time.time() - 5
        A.winutil.key_down = lambda vk: False
        # window is at (10,10) 600x500 in the stub; the item was at (100, 100)
        A.winutil.cursor_pos = lambda: (200, 200)                  # inside the window
        app._poll_leave()
        self.assertEqual(hides, [])
        A.winutil.cursor_pos = lambda: (4000, 3000)                # far from window AND item
        app._poll_leave()
        self.assertEqual(hides, [1])

    def test_ctrl_held_locked_and_grace_period_keep_it_open(self):
        import shrimp.ui.app as A
        app = self.make()
        hides = []
        app.hide = lambda *a, **k: hides.append(1)
        app.visible, app.locked, app._anchor = True, False, (100, 100)
        A.winutil.cursor_pos = lambda: (4000, 3000)
        app._wake_time = time.time()                               # just opened: grace period
        A.winutil.key_down = lambda vk: False
        app._poll_leave()
        app._wake_time = time.time() - 5
        A.winutil.ctrl_held = lambda: True                         # Ctrl held (holding Ctrl keeps it open)
        app._poll_leave()
        A.winutil.ctrl_held = lambda: False
        app.locked = True                                          # Ctrl+Alt+D
        app._poll_leave()
        self.assertEqual(hides, [])

    def test_after_entering_the_window_leaving_it_closes_it_even_near_the_item(self):
        import shrimp.ui.app as A
        app = self.make()
        hides = []
        app.hide = lambda *a, **k: hides.append(1)
        app.visible, app.locked, app._entered = True, False, False
        app._wake_time = time.time() - 5
        A.winutil.ctrl_held = lambda: False
        r = app.root
        x, y, w, h = r.winfo_rootx(), r.winfo_rooty(), r.winfo_width(), r.winfo_height()
        app._anchor = (x + w + 150, y + 20)                        # the item, right of the window
        A.winutil.cursor_pos = lambda: (x + w + 150, y + 20)       # still over the item: stays
        app._poll_leave()
        A.winutil.cursor_pos = lambda: (x + 5, y + 5)              # into the window
        app._poll_leave()
        self.assertEqual((hides, app._entered), ([], True))
        A.winutil.cursor_pos = lambda: (x + w + 150, y + 20)       # back over the item, away from the window
        app._poll_leave()
        self.assertEqual(hides, [1])

    def test_typing_does_not_pin_the_window_for_good(self):
        app = self.make()
        app.wake((300, 300), {"left": 0, "top": 0, "width": 1920, "height": 1080}, locked=False)
        app.begin_text()
        app.end_text()
        self.assertFalse(app.locked)

    def test_pin_label_toggles_the_lock(self):
        app = self.make()
        app.set_locked(False)
        self.assertIn("pin", app.lock_text.cget("text"))
        app.set_locked(not app.locked)
        self.assertTrue(app.locked)
        self.assertIn("PINNED", app.lock_text.cget("text"))

    def test_wake_sets_locked_state_and_label(self):
        app = self.make()
        app.wake((300, 300), {"left": 0, "top": 0, "width": 1920, "height": 1080}, locked=True)
        self.assertTrue(app.locked)
        app.wake((300, 300), {"left": 0, "top": 0, "width": 1920, "height": 1080}, locked=False)
        self.assertFalse(app.locked)

    def test_flash_reaches_every_graph(self):
        from shrimp.ui.widgets import TrendGraph
        app = self.make()
        g1, g2 = TrendGraph(app.content, app.anim), TrendGraph(app.content, app.anim)
        seen = []
        g1.shine = seen.append
        g2.shine = seen.append
        app._on_shine(0.4)
        app._on_shine(None)
        self.assertEqual(seen, [0.4, 0.4, None, None])


class Controls(unittest.TestCase):
    """The controls: interaction logic runs headless (rendering itself is covered by test_gfx)."""

    def setUp(self):
        from shrimp.ui import fx
        from shrimp.ui.app import App
        self.fx = fx
        self.root = App(dict(load_config())).content
        self.ev = lambda x=5, y=5: type("E", (), {"x": x, "y": y})()

    def test_button_click_only_inside_and_when_enabled(self):
        hits = []
        b = self.fx.Button(self.root, "Search", lambda: hits.append(1), kind="gold", width=100, height=30)
        b._press(self.ev()); b._release(self.ev(50, 10))
        self.assertEqual(hits, [1])
        b._press(self.ev()); b._release(self.ev(500, 10))          # released outside: no click
        self.assertEqual(hits, [1])
        b.configure(text="Searching...", state="disabled")
        b._press(self.ev()); b._release(self.ev(50, 10))
        self.assertEqual(hits, [1])
        self.assertEqual(b.cget("text"), "Searching...")

    def test_button_hover_eases_in_and_out(self):
        b = self.fx.Button(self.root, "Reset", None, kind="glass")
        b._enter(None)
        for _ in range(60):
            b._tick()
        self.assertAlmostEqual(b.fl.f, 1.0, places=2)
        b._leave(None)
        for _ in range(60):
            b._tick()
        self.assertAlmostEqual(b.fl.f, 0.0, places=2)

    def test_chip_toggle_api_used_by_the_tabs(self):
        seen = []
        c = self.fx.Chip(self.root, "Online only", False, seen.append)
        c._toggle(None)
        self.assertEqual((c.on, seen), (True, [True]))
        for _ in range(60):
            c._tick()
        self.assertAlmostEqual(c.fl.f, 1.0, places=2)
        c.on = False; c._style()                                      # external radio-style reset
        for _ in range(60):
            c._tick()
        self.assertAlmostEqual(c.fl.f, 0.0, places=2)
        c.configure(text="Corrupted: yes")
        self.assertEqual(c.cget("text"), "Corrupted: yes")

    def test_check_follows_variable(self):
        import tkinter as tk
        var = tk.BooleanVar(value=False)
        hits = []
        c = self.fx.Check(self.root, var, lambda: hits.append(1))
        c._click(None)
        self.assertEqual(hits, [1])

    def test_switch_flips_and_reports(self):
        seen = []
        sw = self.fx.Switch(self.root, False, seen.append)
        sw._click(None)
        self.assertEqual((sw.on, seen), (True, [True]))
        for _ in range(60):
            sw._tick()
        self.assertAlmostEqual(sw.fl.f, 1.0, places=2)
        sw.set(False)
        self.assertFalse(sw.on)

    def test_slider_drag_semantics(self):
        got = []
        sl = self.fx.RangeSlider(self.root, 0, 100, 20, None, lambda a, b: got.append((a, b)), width=300)
        sl._press(self.ev(sl._x(20), 8))
        sl._move(self.ev(sl._x(35), 8)); sl._release(None)
        self.assertAlmostEqual(got[-1][0], 35, delta=1.5)
        sl._press(self.ev(sl._x(100), 8))                            # grab the max thumb and drag to the end
        sl._move(self.ev(sl._x(100) + 50, 8))
        self.assertIsNone(got[-1][1])                                # far right = no maximum


if __name__ == "__main__":
    unittest.main()
