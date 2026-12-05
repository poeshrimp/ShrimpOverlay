"""Frosted-glass look: when it is used (Windows 10 / 11), the palette switch and the rounded card face."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402
from shrimp import winutil
from shrimp.ui import theme as T


class WhenGlass(unittest.TestCase):
    def test_windows_10_1803_and_11_with_transparency_on(self):
        self.assertTrue(winutil.glass_supported(19045, True))         # Windows 10 22H2
        self.assertTrue(winutil.glass_supported(22631, True))         # Windows 11 23H2
        self.assertTrue(winutil.glass_supported(26100, True))         # Windows 11 24H2
        self.assertFalse(winutil.glass_supported(16299, True))        # Windows 10 1709: no acrylic accent
        self.assertFalse(winutil.glass_supported(22631, False))       # user switched transparency effects off

    def test_windows_11_uses_blur_behind_10_uses_acrylic(self):
        self.assertEqual(winutil.accent_for(22000), winutil.ACCENT_BLURBEHIND)
        self.assertEqual(winutil.accent_for(19045), winutil.ACCENT_ACRYLIC)

    def test_off_windows_nothing_happens(self):
        if not winutil.IS_WIN:
            self.assertFalse(winutil.enable_glass(object()))
            self.assertFalse(winutil.round_corners(object()))


class Palette(unittest.TestCase):
    def tearDown(self):
        T.configure(False)

    def test_glass_base_is_black_cards_lighter(self):
        T.configure(True)
        self.assertTrue(T.GLASS_ON)
        self.assertEqual((T.BG, T.GLASS), ("#000000", "#000000"))     # black = the frosted backdrop shows
        self.assertGreater(sum(T.rgb(T.GLASS2)), sum(T.rgb(T.GLASS)))
        T.configure(False)
        self.assertFalse(T.GLASS_ON)
        self.assertNotEqual(T.GLASS, "#000000")

    def test_tint_follows_darkness_setting(self):
        from shrimp.ui.app import glass_tint
        self.assertEqual(glass_tint({"glass_darkness": 0.8}) >> 24, int(0.8 * 255))
        self.assertEqual(glass_tint({"glass_darkness": 5}) >> 24, int(0.97 * 255))       # clamped
        self.assertEqual(glass_tint({}) & 0xFFFFFF, 0x0B0908)


class CardFace(unittest.TestCase):
    def test_rounded_corners_show_the_background_and_size_is_kept(self):
        from shrimp.ui import gfx
        img = gfx.card_img(120, 50, "#1d1915", "#000000", accent="#ff0000")
        self.assertEqual(img.size, (120, 50))
        self.assertLess(sum(img.getpixel((0, 0))[:3]), 20)                 # corner: background
        self.assertGreater(sum(img.getpixel((60, 25))[:3]), 60)            # middle: card fill
        r, g, b = img.getpixel((3, 25))[:3]
        self.assertGreater(r, g + 60)                                      # the rarity strip on the left


if __name__ == "__main__":
    unittest.main()
