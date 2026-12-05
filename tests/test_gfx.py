import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
from PIL import Image
from shrimp.ui import gfx, theme as T
from shrimp.ui.graphmodel import GraphModel


class Renders(unittest.TestCase):
    def test_sizes_and_alpha(self):
        for im, size in [(gfx.button_img(100, 30, "gold"), (100, 30)),
                         (gfx.button_img(100, 30, "glass", hover=.5, pressed=True), (100, 30)),
                         (gfx.button_img(80, 24, "glass", hover=1, color=gfx.rgb(T.EMERALD), radius=12), (80, 24)),
                         (gfx.chip_img(90, 24, T.GOLD, on=1.0, hover=.5), (90, 24)),
                         (gfx.check_img(18, 1.0), (18, 18)), (gfx.check_img(18, 0.0), (18, 18)),
                         (gfx.switch_img(38, 20, 0.0), (38, 20)), (gfx.switch_img(38, 20, 1.0, hover=1), (38, 20)),
                         (gfx.slider_img(300, 22, 40, 200, True, False), (300, 22)),
                         (gfx.header_img(600, 46), (600, 46)), (gfx.shine_img(90, 46), (90, 46)),
                         (gfx.placeholder_icon(28), (28, 28)), (gfx.card_glyph(20, 28), (20, 28)),
                         (gfx.dot_sprite(T.EMERALD, .4), (44, 44)), (gfx.badge_img(86, 20, T.CORAL, T.GLASS), (86, 20))]:
            self.assertEqual(im.size, size)
            self.assertEqual(im.mode, "RGBA")

    def test_rounded_corners_are_transparent(self):
        im = gfx.button_img(100, 30, "gold")
        self.assertEqual(im.getpixel((0, 0))[3], 0)               # corner is cut away
        self.assertGreater(im.getpixel((50, 15))[3], 250)          # body is solid

    def test_hover_warms_the_border_and_fill(self):
        lo = gfx.button_img(100, 30, "glass", hover=0.0)
        hi = gfx.button_img(100, 30, "glass", hover=1.0)
        warm = lambda im, xy: im.getpixel(xy)[0] - im.getpixel(xy)[2]              # r - b: gold is warm
        self.assertGreater(warm(hi, (50, 0)), warm(lo, (50, 0)) + 25)              # the top border turns gold
        self.assertGreater(sum(hi.getpixel((50, 15))[:3]), sum(lo.getpixel((50, 15))[:3]))   # and the fill lifts

    def test_chip_on_is_tinted_with_its_colour(self):
        off = gfx.chip_img(90, 24, T.CYAN, on=0.0).getpixel((45, 12))
        on = gfx.chip_img(90, 24, T.CYAN, on=1.0).getpixel((45, 12))
        self.assertGreater(on[2] - on[0], off[2] - off[0] + 10)    # more blue than red once on

    def test_check_and_switch_levels(self):
        off, on = gfx.check_img(18, 0.0).getpixel((9, 3)), gfx.check_img(18, 1.0).getpixel((9, 3))
        self.assertGreater(on[0] - on[2], off[0] - off[2] + 30)    # gold fill appears
        a, b = gfx.switch_img(38, 20, 0.0), gfx.switch_img(38, 20, 1.0)
        self.assertNotEqual(a.tobytes(), b.tobytes())

    def test_gold_button_is_gold_and_disabled_is_dimmer(self):
        a = gfx.button_img(100, 30, "gold").getpixel((50, 15))
        d = gfx.button_img(100, 30, "gold", disabled=True).getpixel((50, 15))
        self.assertGreater(a[0], 180)
        self.assertLess(d[3], a[3])

    def test_slider_thumbs_active_vs_inactive(self):
        on = gfx.slider_img(300, 22, 60, 200, True, True).getpixel((60, 11))
        off = gfx.slider_img(300, 22, 60, 200, False, True).getpixel((60, 11))
        self.assertGreater(on[0] - on[2], off[0] - off[2] + 20)

    def test_graph_frames(self):
        m = GraphModel([100, 95, 110, 130], 560, 150)
        grid = [m.y0 + (m.y1 - m.y0) * k / 3 for k in range(4)]
        a = gfx.graph_base_img(560, 150, m.upto(0.3)[0], m.y1, T.EMERALD, grid, T.GLASS)
        b = gfx.graph_base_img(560, 150, m.upto(1.0)[0], m.y1, T.EMERALD, grid, T.GLASS)
        self.assertEqual(a.size, (560, 150))
        self.assertNotEqual(a.tobytes(), b.tobytes())             # animation actually changes the picture
        empty = gfx.graph_base_img(560, 150, [], m.y1, T.EMERALD, grid, T.GLASS)
        self.assertEqual(empty.size, (560, 150))

    def test_flash_changes_the_picture_and_stays_in_budget(self):
        import time
        m = GraphModel([100, 95, 110, 130, 150], 560, 150)
        grid = [m.y0 + (m.y1 - m.y0) * k / 3 for k in range(4)]
        pts = m.upto(1.0)[0]
        calm = gfx.graph_base_img(560, 150, pts, m.y1, T.EMERALD, grid, T.GLASS)
        flash = gfx.graph_base_img(560, 150, pts, m.y1, T.EMERALD, grid, T.GLASS, shine=(0.5, 1.0), phase=1.0)
        self.assertNotEqual(calm.tobytes(), flash.tobytes())
        # rainbow tint: the area under the line near the flash has several hues (r, g and b all well above 0)
        px = flash.getpixel((280, 120))
        self.assertGreater(max(px[:3]) - min(px[:3]), 10)
        gfx.graph_base_img(560, 150, pts, m.y1, T.EMERALD, grid, T.GLASS, shine=(0.2, 1.0), phase=1.0)
        t = time.time()
        for i in range(15):
            gfx.graph_base_img(560, 150, pts, m.y1, T.EMERALD, grid, T.GLASS, shine=(0.2 + i * 0.04, 0.9), phase=i)
        self.assertLess((time.time() - t) / 15 * 1000, 40)

    def test_render_speed_budget(self):
        import time
        m = GraphModel([100, 95, 110, 130], 560, 150)
        grid = [m.y0 + (m.y1 - m.y0) * k / 3 for k in range(4)]
        gfx.graph_base_img(560, 150, m.upto(0.5)[0], m.y1, T.EMERALD, grid, T.GLASS)
        t = time.time()
        for i in range(15):
            gfx.graph_base_img(560, 150, m.upto(0.3 + i * 0.04)[0], m.y1, T.EMERALD, grid, T.GLASS)
        graph_ms = (time.time() - t) / 15 * 1000
        t = time.time()
        for _ in range(15):
            gfx.slider_img(520, 22, 60, 300, True, True)
        slider_ms = (time.time() - t) / 15 * 1000
        self.assertLess(graph_ms, 40)                               # must stay within a 30 fps frame
        self.assertLess(slider_ms, 30)


class NavGlyphs(unittest.TestCase):
    def test_every_glyph_and_button_state_renders(self):
        from shrimp.ui import gfx
        for k in gfx.NAV_GLYPHS:
            im = gfx.nav_icon(k, 16)
            self.assertEqual(im.size, (16, 16))
            self.assertIsNotNone(im.getbbox(), k)
        for st in ("idle", "active", "ghost"):
            self.assertEqual(gfx.nav_button_img(30, st, 1.0).size, (30 + 2 * gfx.GLOW_PAD,) * 2)
        self.assertIsNone(gfx.nav_button_img(30, "ghost", 0.0).getbbox())      # ghost buttons are clear at rest
        with self.assertRaises(ValueError):
            gfx.nav_icon("nope", 16)


class AppIcon(unittest.TestCase):
    def test_logo_sizes(self):
        self.assertEqual(gfx.logo_img(24).size, (24, 24))
        self.assertEqual(gfx.logo_img(48).size, (48, 48))
        self.assertEqual(gfx.logo_img(32).size, (32, 32))
        self.assertGreater(gfx.logo_img(24).getchannel("A").getextrema()[1], 200)   # a real picture, not blank

    def test_exe_icon_has_the_windows_sizes(self):
        ico = Image.open(gfx.asset_path("shrimp.ico"))
        self.assertTrue({(16, 16), (24, 24), (32, 32), (48, 48), (256, 256)} <= set(ico.info["sizes"]))


if __name__ == "__main__":
    unittest.main()
