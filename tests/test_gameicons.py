"""Game icons: mechanic / map tier / special map -> the trade site's static item art; the tabs that show them."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import stub_tk
stub_tk.install()
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shrimp import atlas_guide as G, gameicons as GI, trends  # noqa: E402

CDN = "https://web.poecdn.com"
STATIC = {name: {"id": name.replace(" ", "-"), "image": f"/image/{i}.png"}
          for i, name in enumerate(list(GI.MECHANIC_ITEMS.values()) + [f"map (tier {t})" for t in range(1, 17)]
                                   + [n for _k, _l, n in GI.SPECIAL_MAPS])}


class Lookups(unittest.TestCase):
    def test_mechanics(self):
        self.assertTrue(GI.mechanic(STATIC, "essence").startswith(CDN))
        self.assertIn("#crop=", GI.mechanic(STATIC, "strongbox"))       # the atlas tree's own emblem (sprite sheet)
        self.assertIsNone(GI.mechanic(STATIC, "no_such_mechanic"))    # unknown: no icon, not a made-up one
        self.assertEqual(GI.mechanic({}, "essence"), GI.emblem("essence"))   # emblems need no trade data
        self.assertIsNone(GI.mechanic(None, "no_such_mechanic"))

    def test_every_atlas_mechanic_has_an_emblem(self):
        for m in G.MECHANICS:
            self.assertIsNotNone(GI.emblem(m["id"]), m["id"])
        self.assertIsNotNone(GI.emblem("niche"))
        self.assertEqual(len({GI.emblem(m["id"]) for m in G.MECHANICS}), len(G.MECHANICS))   # no two share one

    def test_special_falls_back_to_ninja(self):
        class Ninja:
            def icon_for(self, name):
                return "https://web.poecdn.com/gen/image/x/" + name.replace(" ", "")
        self.assertIsNone(GI.special({}, "guardian"))
        self.assertIn("ShaperGuardianMap", GI.special({}, "guardian", Ninja()))
        self.assertIn("Blight-ravagedMap", GI.special({}, "ravaged", Ninja()))

    def test_every_trends_mechanic_has_an_item(self):
        self.assertEqual({k for k, _l, _s in trends.MECHANICS} - set(GI.MECHANIC_ITEMS), set())

    def test_atlas_ids_are_known(self):
        ids = {m["id"] for m in G.MECHANICS} | {k for k, _l, _s in trends.MECHANICS}
        self.assertEqual(set(GI.MECHANIC_ITEMS) - ids, set())             # no stale keys

    def test_map_tiers(self):
        self.assertEqual(GI.map_tier(STATIC, 16), GI.map_tier(STATIC, 99))
        self.assertEqual(GI.map_tier(STATIC, 1), GI.map_tier(STATIC, 0))
        self.assertIsNone(GI.map_tier(STATIC, None))
        self.assertEqual([GI.tier_band(t) for t in (1, 5, 6, 10, 11, 16)],
                         ["white", "white", "yellow", "yellow", "red", "red"])
        self.assertEqual([GI.tier_from_level(x) for x in (68, 72, 83, 84, 60, None)], [1, 5, 16, 17, 1, None])
        self.assertTrue(all(GI.special(STATIC, k) for k in GI.SPECIAL_KEYS))


def _img(params):
    import base64, json
    seg = base64.urlsafe_b64encode(json.dumps([28, 14, params]).encode()).decode().rstrip("=")
    return f"{CDN}/gen/image/{seg}/abc/x.png"


class OriginatorArt(unittest.TestCase):
    """The trade site's and poe.ninja's 'Map (Tier N)' pictures are the Originator art ('mm'): never a plain map's."""

    def test_shipped_plain_art_for_every_tier(self):
        icons = GI._map_icons()
        self.assertEqual(sorted(icons, key=int), [str(t) for t in range(1, 17)])
        for t, url in icons.items():
            p = GI.image_params(url)
            self.assertTrue(p["f"].endswith(f"MapNumbers{t}"), t)
            self.assertFalse(any(p.get(k) for k in ("mm", "mb", "mub", "mc", "mg", "mi")), t)
        self.assertEqual(GI.map_tier({}, 16), icons["16"])

    def test_originator_static_art_is_refused(self):
        orig = _img({"f": "2DItems/Maps/Atlas2Maps/New/MapNumbers16", "mm": True})
        self.assertTrue(GI.is_originator(orig))
        self.assertFalse(GI.is_originator(_img({"f": "2DItems/Maps/Atlas2Maps/New/MapNumbers16"})))
        saved, GI._MAP_ICONS = GI._MAP_ICONS, {}
        try:
            self.assertIsNone(GI.map_tier({"map (tier 16)": {"id": "m", "image": orig}}, 16))
        finally:
            GI._MAP_ICONS = saved

    def test_price_check_of_a_map_swaps_the_originator_art(self):
        import types
        from shrimp.engine import Engine
        orig = _img({"f": "2DItems/Maps/Atlas2Maps/New/MapNumbers16", "mm": True})
        eng = types.SimpleNamespace(_icon_source=lambda state, hit: orig)
        st = {"category": "maps", "ctx": {"map_tier": 16, "flags": set()}}
        self.assertEqual(Engine._icon_for(eng, st, None), GI._map_icons()["16"])
        unique_art = _img({"f": "2DItems/Maps/musicbox"})
        eng._icon_source = lambda state, hit: unique_art
        self.assertEqual(Engine._icon_for(eng, st, None), unique_art)          # a unique map keeps its own art


class ItemArt(unittest.TestCase):
    """Every item shows its own art: a rare its base's (never another ring's), a unique its own."""

    def setUp(self):
        self.saved = GI._ART
        GI._ART = ({"coral ring": "coral.png", "iron ring": "iron.png"}, {"acton's nightmare": "musicbox.png"})

    def tearDown(self):
        GI._ART = self.saved

    def icon(self, item, category, hit=None):
        import types
        from shrimp.engine import Engine
        eng = types.SimpleNamespace(static={}, ninja=types.SimpleNamespace(icon_for=lambda n: None))
        st = {"item": item, "category": category, "display_name": item.get("name") or item.get("type"),
              "parsed": {}, "ctx": {"map_tier": 16, "flags": set()}}
        return Engine._icon_source(eng, st, hit)

    def test_a_rare_shows_its_own_base(self):
        self.assertEqual(self.icon({"type": "Coral Ring", "unique": False}, "accessories"), "coral.png")
        self.assertIsNone(self.icon({"type": "Unknown Ring", "unique": False}, "accessories"))   # no guess

    def test_a_unique_shows_its_own_art(self):
        u = {"name": "Acton's Nightmare", "type": "Map", "unique": True}
        self.assertEqual(self.icon(u, "maps"), "musicbox.png")                       # not on poe.ninja: the table
        self.assertEqual(self.icon(u, "maps", {"icon": "ninja.png"}), "ninja.png")   # poe.ninja's when it has it

    def test_shipped_table_is_real_cdn_art(self):
        GI._ART = None
        bases, uniques = GI._art()
        self.assertGreater(len(bases), 800)
        self.assertTrue(GI.image_params(GI.base_icon("Coral Ring"))["f"].endswith("Rings/Ring2"))
        self.assertTrue(GI.image_params(GI.base_icon("Iron Ring"))["f"].endswith("Rings/Ring1"))
        self.assertTrue(all(u.startswith(CDN + "/gen/image/") for u in list(bases.values()) + list(uniques.values())))


class NinjaMaps(unittest.TestCase):
    def setUp(self):
        from shrimp import ninja
        self.store = ninja.NinjaStore.__new__(ninja.NinjaStore)
        self.types = []
        self.store.ensure = self.types.append
        k = ninja.key
        plain = {"name": "Map (Tier 16)", "tier": 16, "chaos": 3.0, "icon": "plain"}
        self.store.by_name = {
            k("Map (Tier 16)"): [plain], k("Map (Tier 12)"): [{**plain, "name": "Map (Tier 12)", "tier": 12}],
            k("Blighted Map (Tier 4)"): [{"name": "Blighted Map (Tier 4)", "tier": 4, "chaos": 9.0, "icon": "b"}],
            k("Acton's Nightmare"): [{"name": "Acton's Nightmare", "tier": 16, "chaos": 1.0, "icon": "musicbox",
                                      "base": "Map (Tier 16)"}]}

    def test_a_unique_map_is_its_own_entry_never_the_plain_map(self):
        item = {"category": "maps", "unique": True, "name": "Acton's Nightmare", "text": "Acton's Nightmare Map",
                "type": "Map"}
        self.assertEqual(self.store.lookup_item(item, {"map_tier": 16})["icon"], "musicbox")
        self.assertIn("UniqueMap", self.types)
        other = {**item, "name": "Poorjoy's Asylum", "text": "Poorjoy's Asylum Map"}
        self.assertIsNone(self.store.lookup_item(other, {"map_tier": 12}))      # not on poe.ninja: no price at all

    def test_blighted_maps_are_priced_from_the_blighted_list(self):
        item = {"category": "maps", "unique": False, "text": "Map", "type": "Map"}
        hit = self.store.lookup_item(item, {"map_tier": 4, "flags": {"blighted"}})
        self.assertEqual((hit["name"], self.types[-1]), ("Blighted Map (Tier 4)", "BlightedMap"))
        self.assertEqual(self.store.lookup_item(item, {"map_tier": 16})["name"], "Map (Tier 16)")


class StrategyTiers(unittest.TestCase):
    def test_labels(self):
        self.assertEqual(G.map_tiers("boss_rush"), {"lo": 16, "hi": 16, "special": "", "label": "T16"})
        self.assertEqual(G.map_tiers("essence_yellow")["label"], "T6-7")
        self.assertEqual(G.map_tiers("merc_fast")["label"], "any tier")
        self.assertEqual(G.map_tiers("boss_nightmare")["label"], "Nightmare maps")
        self.assertEqual(G.map_tiers("sustain_maven")["label"], "T14-16 + Guardian maps")
        self.assertEqual(G.map_tiers(G.STRATEGIES["blight_essence"])["special"], "blighted")

    def test_keys_are_real_strategies(self):
        self.assertEqual(set(G.MAP_TIERS) - set(G.STRATEGIES), set())
        for lo, hi, sp in G.MAP_TIERS.values():
            self.assertTrue(1 <= lo <= hi <= 16)
            self.assertIn(sp, ("",) + GI.SPECIAL_KEYS)


class Icons:
    """Fake icon cache: every url is 'downloaded' later."""
    def __init__(self):
        self.asked, self.waiting = [], []

    def photo(self, url, size=28, on_ready=None, cover=False, lazy=False):
        self.asked.append(url)
        if on_ready:
            self.waiting.append(on_ready)
        return None


class Tabs(unittest.TestCase):
    def setUp(self):
        from shrimp.config import load_config
        from shrimp.ui.app import App
        self.app = App(dict(load_config()))
        self.app.post = lambda fn, *a: fn(*a)
        self.app.icons = Icons()

        class Eng:
            static = STATIC
            divcards = {"maps": {"Dunes": {"name": "Dunes", "type": "map", "atlas": True, "levels": [72, 83], "rating": {"layout": 9, "density": 8,
                                                                                          "boss": 9},
                                           "tags": {"boss_rushable": True}}}}
        self.app.engine = Eng()

    def test_atlas_asks_for_mechanic_and_map_icons(self):
        from shrimp.ui.tab_atlas import AtlasTab
        tab = AtlasTab(self.app, self.app.content)
        tab.after = lambda ms, fn=None, *a: fn(*a) if fn else None     # the later cards render at once here
        tab.set_mech("essence")
        tab.invalidate()                                                # the start page was built before the patch
        asked = set(self.app.icons.asked)
        self.assertIn(GI.mechanic(STATIC, "essence"), asked)
        self.assertIn(GI.map_tier(STATIC, 16), asked)                   # T16 strategies
        self.assertIn(GI.map_tier(STATIC, 6), asked)                    # the yellow-map one
        tab.set_view("maps")
        self.assertIn(GI.map_tier(STATIC, 16), self.app.icons.asked)    # every map at T16 (voidstones)
        for cb in list(self.app.icons.waiting):
            cb()                                                        # late pictures never break the tab

    def test_regex_tier_row(self):
        from shrimp.ui.tab_regex import RegexTab
        tab = RegexTab(self.app, self.app.content, fams={})
        self.assertEqual(sorted(tab.tier_btns), list(range(1, 17)))
        tab._tier_clicked(tab.tier_btns[14])
        tab._tier_clicked(tab.tier_btns[16], shift=True)               # shift: the range from the last click
        self.assertEqual(tab.sel.tiers, {14, 15, 16})
        self.assertEqual(tab.out_var.get(), '"tier 1[4-6]"')
        tab._special("blighted", True)
        self.assertEqual(tab.out_var.get(), '"tier 1[4-6]" "blighted"')
        self.assertEqual(self.app.cfg["regex_current"]["tiers"], [14, 15, 16])
        tab.clear()
        self.assertEqual((tab.out_var.get(), [t for t, b in tab.tier_btns.items() if b.on]), ("", []))
        tab.on_show()

    def test_trends_mechanic_rows_have_icons(self):
        rows = []
        for m in trends.MECHANICS:
            url = GI.mechanic(STATIC, m[0])
            self.assertTrue(url, m[0])
            rows.append(url)
        self.assertEqual(len(set(rows)), len(rows))                     # one picture per mechanic


if __name__ == "__main__":
    unittest.main()
