"""Themes, UI scale and the restart that applies them (no display)."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import stub_tk
stub_tk.install()

from shrimp import winutil
from shrimp.ui import theme as T


class Themes(unittest.TestCase):
    def tearDown(self):
        T.configure(False)

    def test_every_theme_is_complete(self):
        for key, th in T.THEMES.items():
            self.assertEqual(len(th["accent"]), 4, key)
            self.assertEqual(len(th["solid"]), 5, key)
            self.assertEqual(len(th["glass"]), 3, key)
            self.assertEqual(len(th["text"]), 3, key)
            self.assertIsInstance(th["tint"], int)
            for c in (*th["accent"], *th["solid"], *th["glass"], *th["text"]):
                T.rgb(c)                                    # every colour parses

    def test_configure_switches_accent_surfaces_and_text(self):
        T.configure(False, "frost")
        self.assertEqual((T.THEME, T.GOLD, T.GLASS2), ("frost", "#9cc4ea", "#161a1f"))
        self.assertEqual(T.CYAN, "#6fd3c3")                 # moved out of the frost accent's way
        T.configure(True, "frost")
        self.assertEqual((T.BG, T.GLASS), ("#000000", "#000000"))
        self.assertEqual(T.GLASS2, T.THEMES["frost"]["glass"][0])
        T.configure(False, "gold")
        self.assertEqual((T.GOLD, T.CYAN, T.TEXT), ("#d9b36a", "#7cc4e4", "#ece4d4"))   # the fix is undone

    def test_unknown_theme_is_gold(self):
        T.configure(False, "neon")
        self.assertEqual((T.THEME, T.GOLD), ("gold", "#d9b36a"))

    def test_accent_stays_apart_from_the_meaning_colours(self):
        """Prices are in the accent; up / down and computed values must not look like a price."""
        def dist(a, b):
            return sum((x - y) ** 2 for x, y in zip(T.rgb(a), T.rgb(b))) ** 0.5
        for key in T.THEMES:
            T.configure(False, key)
            for c in (T.EMERALD, T.CORAL, T.CYAN):
                self.assertGreater(dist(T.GOLD, c), 45, (key, c))

    def test_glass_tint_follows_theme(self):
        from shrimp.ui.app import glass_tint
        self.assertEqual(glass_tint({}) & 0xFFFFFF, 0x0B0908)
        self.assertEqual(glass_tint({"theme": "frost"}) & 0xFFFFFF, T.THEMES["frost"]["tint"])


class Scale(unittest.TestCase):
    def tearDown(self):
        T.set_scale(1.0)

    def test_scale_is_clamped_and_px_rounds(self):
        T.set_scale(1.25)
        self.assertEqual(T.px(30), 38)
        T.set_scale("nonsense")
        self.assertEqual(T.SCALE, 1.0)
        T.set_scale(9)
        self.assertEqual(T.SCALE, 2.5)

    def test_windows_display_scale_multiplies(self):
        """A 4K screen at Windows' 150%: the overlay was drawn at the 100% size (the app is DPI-aware, so Windows
        does not enlarge it). Now the UI scale sits on top of Windows' own."""
        font = T.DISPLAY
        T.set_scale(1.0, 1.5)
        self.assertEqual(T.DISPLAY, font)                   # the heading font: once overwritten by the scale
        self.assertEqual((T.SCALE, T.SCREEN, T.px(20)), (1.5, 1.5, 30))
        T.set_scale(2.5, 2.0)
        self.assertEqual(T.SCALE, 5.0)
        T.set_scale(1.0, "?")
        self.assertEqual(T.SCALE, 1.0)
        T.set_scale(1.0, 0.5)                                 # never under Windows' 100%
        self.assertEqual(T.SCALE, 1.0)

    def test_saved_window_follows_a_new_display_scale(self):
        from shrimp.ui import app as A
        saved, orig = [], A.save_config
        A.save_config = lambda c: saved.append(dict(c))
        try:
            cfg = {"win_w": 600, "win_h": 800}                   # saved before this rule: at 1.0
            self.assertTrue(A.follow_display(cfg, 1.5))
            self.assertEqual((cfg["win_w"], cfg["win_h"], cfg["display_scale"]), (900, 1200, 1.5))
            self.assertFalse(A.follow_display(cfg, 1.5))         # the next start: nothing changes
            self.assertEqual(len(saved), 1)
            fresh = {"win_w": 0, "win_h": 0}
            A.follow_display(fresh, 2.0)
            self.assertEqual((fresh["win_w"], fresh["display_scale"]), (0, 2.0))   # unset size: the default, scaled by px()
        finally:
            A.save_config = orig

    def test_display_scale_is_1_off_windows(self):
        import _isolate
        from shrimp import winutil
        real = _isolate._real_display_scale()
        if not winutil.IS_WIN:
            self.assertEqual(real, 1.0)
        else:
            self.assertTrue(1.0 <= real <= 4.0)

    def test_controls_follow_the_scale(self):
        import tkinter as tk
        from shrimp.ui import fx
        root = tk.Tk()
        T.set_scale(1.5)
        b = fx.Button(root, "Search", height=30)
        c = fx.Check(root, tk.BooleanVar(value=True))
        s = fx.Switch(root)
        self.assertEqual((b.h, c._csz, s.w, s.h), (45, 27, 57, 30))
        T.set_scale(1.0)
        self.assertEqual(fx.Button(root, "Search", height=30).h, 30)

    def test_label(self):
        from shrimp.ui.tab_misc import scale_label
        self.assertEqual([scale_label(v) for v in T.SCALES], ["90%", "100%", "110%", "125%", "150%", "175%", "200%", "250%"])
        self.assertEqual(scale_label(None), "100%")


class Settings(unittest.TestCase):
    def setUp(self):
        from shrimp.config import load_config
        from shrimp.ui.app import App
        from shrimp.ui.tab_misc import SettingsTab
        import shrimp.ui.tab_misc as TM
        self.saved = []
        self._orig_save = TM.save_config
        TM.save_config = lambda cfg: self.saved.append(dict(cfg))
        self.app = App(dict(load_config()))
        self.tab = SettingsTab(self.app, self.app.content)
        self.offered = []
        self.tab._offer_restart = lambda: self.offered.append(1)

    def tearDown(self):
        import shrimp.ui.tab_misc as TM
        TM.save_config = self._orig_save
        T.set_scale(1.0)

    def test_scale_change_grows_the_saved_window_and_offers_a_restart(self):
        self.app.cfg.update(win_w=600, win_h=800, ui_scale=1.0)
        self.tab.scale.get = lambda: "125%"
        self.tab._scale_changed()
        self.assertEqual((self.app.cfg["ui_scale"], self.app.cfg["win_w"], self.app.cfg["win_h"]), (1.25, 750, 1000))
        self.assertEqual(self.offered, [1])
        self.assertTrue(self.saved)

    def test_theme_change_is_saved_and_offers_a_restart(self):
        self.tab.theme.get = lambda: "Ember"
        self.tab._theme_changed()
        self.assertEqual(self.app.cfg["theme"], "ember")
        self.assertEqual(self.offered, [1])

    def test_defaults(self):
        from shrimp.config import DEFAULT_CONFIG
        self.assertEqual((DEFAULT_CONFIG["theme"], DEFAULT_CONFIG["ui_scale"]), ("gold", 1.0))


class ClickAway(unittest.TestCase):
    """A Ctrl+Alt+D window closes on a click outside it (the rule itself: test_overlay_behaviour)."""

    def test_only_the_hotkey_window_closes_on_a_click(self):
        from shrimp.config import load_config
        from shrimp.ui.app import App
        app = App(dict(load_config()))
        app.wake((600, 400), None, True)                       # Ctrl+Alt+D
        self.assertTrue(app.locked and app._click_away)
        app.set_locked(True)                                   # the pin / moving it by hand: it stays
        self.assertFalse(app._click_away)
        app.wake((600, 400), None, True)
        app._wake_time -= 5
        from shrimp import winutil as W
        orig = (W.key_down, W.cursor_pos)
        try:
            W.cursor_pos = lambda: (5000, 5000)
            app.root.winfo_containing = lambda *a: None
            W.key_down = lambda vk: False
            app._poll_click_away()
            self.assertTrue(app.visible)
            W.key_down = lambda vk: vk == W.VK_LBUTTON
            hidden = []
            app.hide = lambda *a: hidden.append(1)
            app._poll_click_away()
            self.assertEqual(hidden, [1])
            app.wake_manual()                                  # opened by hand (F4 / tray): no click rule
            self.assertFalse(app._click_away)
        finally:
            W.key_down, W.cursor_pos = orig


class Restart(unittest.TestCase):
    def test_command_installed_and_from_source(self):
        self.assertEqual(winutil.restart_command(frozen=True, executable="C:/x/ShrimpOverlay.exe"),
                         ["C:/x/ShrimpOverlay.exe", "--restarted"])
        cmd = winutil.restart_command("shrimp_overlay.py", frozen=False, executable="python")
        self.assertEqual((cmd[0], os.path.basename(cmd[1]), cmd[2]), ("python", "shrimp_overlay.py", "--restarted"))

    def test_app_restart_launches_then_quits(self):
        from shrimp.config import load_config
        from shrimp.ui import app as A
        app = A.App(dict(load_config()))
        launched, quit_ = [], []
        app.quit = lambda: quit_.append(1)
        orig = A.save_config
        A.save_config = lambda cfg: None
        try:
            self.assertTrue(app.restart(launch=launched.append))
            self.assertEqual(launched[0][-1], "--restarted")
            self.assertEqual(quit_, [1])

            def boom(cmd):
                raise OSError("no")
            quit_.clear()
            self.assertFalse(app.restart(launch=boom))       # could not start a new copy: keep this one
            self.assertEqual(quit_, [])
        finally:
            A.save_config = orig

    def test_single_instance_off_windows(self):
        if not winutil.IS_WIN:
            self.assertTrue(winutil.single_instance(wait=1.0))


if __name__ == "__main__":
    unittest.main()
