"""Tab switching without stutter: glass cards drawn narrow and stretched (same pixels), cached by size; tabs stay
laid out and the hidden ones neither refresh nor animate; list icons decode off the Tk thread."""
import os, sys, tempfile, threading, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
from PIL import Image, ImageChops
from shrimp.ui import gfx


class Cards(unittest.TestCase):
    def test_narrow_card_stretched_is_the_same_picture(self):
        for w, h, accent in ((580, 300, None), (420, 90, "#c8a14b"), (200, 40, None), (61, 30, None)):
            with self.subTest(w=w, h=h):
                fast, full = gfx._card_img(w, h, accent=accent), gfx._card_img_full(w, h, accent=accent)
                self.assertEqual(fast.size, (w, h))
                diff = ImageChops.difference(fast, full).getextrema()
                self.assertTrue(all(hi <= 1 for _lo, hi in diff), diff)

    def test_cached_by_size_and_colour(self):
        gfx._card_cache.clear()
        a = gfx.card_img(300, 80, "#1d1915", "#000000")
        self.assertIs(gfx.card_img(300, 80, "#1d1915", "#000000"), a)
        self.assertIsNot(gfx.card_img(300, 81, "#1d1915", "#000000"), a)
        self.assertIsNot(gfx.card_img(300, 80, "#1d1915", "#000000", accent="#ff0000"), a)

    def test_cache_is_bounded(self):
        gfx._card_cache.clear()
        old = gfx.CARD_CACHE_PIXELS
        gfx.CARD_CACHE_PIXELS = 300 * 100 * 3
        try:
            for h in range(100, 110):
                gfx.card_img(300, h)
            self.assertLessEqual(sum(k[0] * k[1] for k in gfx._card_cache), gfx.CARD_CACHE_PIXELS)
            self.assertIn((300, 109, None, None, None, None), gfx._card_cache)      # the newest stays
        finally:
            gfx.CARD_CACHE_PIXELS = old
            gfx._card_cache.clear()


class FakeWidget:
    def __init__(self, master=None, mapped=True):
        self.master, self.mapped = master, mapped

    def winfo_ismapped(self):
        return self.mapped


class Shown(unittest.TestCase):
    def test_a_widget_in_a_tab_underneath_is_hidden(self):
        from shrimp.ui.widgets import shown
        tab = FakeWidget(FakeWidget())
        graph = FakeWidget(FakeWidget(tab))
        self.assertTrue(shown(graph))
        tab._hidden_tab = True
        self.assertFalse(shown(graph))
        tab._hidden_tab = False
        self.assertTrue(shown(graph))
        self.assertFalse(shown(FakeWidget(tab, mapped=False)))


class LazyIcons(unittest.TestCase):
    def test_cached_file_decodes_on_a_worker_then_comes_from_memory(self):
        from shrimp import icons
        from shrimp.ui import fx
        posted = []
        store = icons.IconStore(lambda fn, *a: posted.append((fn, a)))
        url = "https://web.poecdn.com/gen/image/test.png"
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "x.png")
        Image.new("RGBA", (78, 78), (200, 100, 0, 255)).save(path)
        store.path_for = lambda u: path
        orig = fx.to_photo
        fx.to_photo = lambda img: ("photo", img.size)        # no Tk in tests
        try:
            ready, done = [], threading.Event()
            store._pool.submit = (lambda submit: lambda fn: submit(lambda: (fn(), done.set())))(store._pool.submit)
            self.assertIsNone(store.photo(url, 26, on_ready=lambda: ready.append(1), lazy=True))
            self.assertIsNone(store.photo(url, 26, on_ready=lambda: ready.append(2), lazy=True))   # joins the first
            self.assertTrue(done.wait(5))
            self.assertEqual(len(posted), 1)                  # decoded once, handed to the Tk thread
            fn, args = posted[0]
            fn(*args)
            self.assertEqual(ready, [1, 2])
            self.assertEqual(store.photo(url, 26, on_ready=lambda: None, lazy=True), ("photo", (26, 26)))
            self.assertEqual(store.photo(url, 40), ("photo", (40, 40)))          # not lazy: at once, as before
        finally:
            fx.to_photo = orig


class Sprites(unittest.TestCase):
    def test_sprite_url_crops_one_sheet(self):
        from shrimp import icons
        u = icons.sprite("https://web.poecdn.com/image/sheet.webp?1", 34, 0, 34, 34)
        self.assertEqual(icons.sheet_url(u), "https://web.poecdn.com/image/sheet.webp?1")
        self.assertEqual(icons.crop_box(u), (34, 0, 34, 34))
        self.assertIsNone(icons.crop_box("https://web.poecdn.com/image/a.png"))
        sheet = Image.new("RGBA", (68, 34), (255, 0, 0, 255))
        sheet.paste((0, 0, 255, 255), (34, 0, 68, 34))                 # the second icon is blue
        path = os.path.join(tempfile.mkdtemp(), "s.png")
        sheet.save(path)
        img = icons.IconStore._prepare(path, (u, (17, 17)))
        self.assertEqual(img.size, (17, 17))
        self.assertEqual(img.getpixel((8, 8))[:3], (0, 0, 255))
        store = icons.IconStore(lambda fn, *a: None)
        self.assertEqual(store.path_for(icons.sheet_url(u)),
                         store.path_for(icons.sheet_url(icons.sprite(icons.sheet_url(u), 0, 0, 34, 34))))  # one file


class WindowIcon(unittest.TestCase):
    def test_off_windows_does_nothing(self):
        from shrimp import winutil
        if not winutil.IS_WIN:
            self.assertFalse(winutil.set_window_icon(object(), "x.ico"))
        self.assertFalse(winutil.set_window_icon(object(), None))


if __name__ == "__main__":
    unittest.main()
