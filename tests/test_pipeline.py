"""Search pipeline, Threads / empty categories, card icon discovery, history snapshots, colours, fonts."""
import os, sys, tempfile, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import samples as S
from shrimp import icons, itemtext, ninja as nj
from shrimp.ui import fonts, theme as T

EXCHANGE = {"core": {"primary": "chaos"},
            "items": [{"id": "thread-a", "name": "Thread of Fortune", "image": "/img/a.png"}],
            "lines": [{"id": "thread-a", "primaryValue": 12.0, "sparkline": {"data": [0, 1, 2, 3, 4, 5, 6], "totalChange": 6}}]}


class FakeHTTPError(Exception):
    pass


def store(handler):
    s = nj.NinjaStore()
    s.league = "Covens of Umbra"
    calls = []

    def get(url, typ, force):
        calls.append(url)
        return handler(url), False
    s._get = get
    s._calls = calls
    return s


class Threads(unittest.TestCase):
    def test_scarab_is_gone_and_threads_are_core(self):
        self.assertNotIn("Scarab", nj.ALL_TYPES)
        self.assertNotIn("Scarab", nj.CORE_TYPES)
        self.assertIn("Thread", nj.CORE_TYPES)
        self.assertEqual(nj.TYPE_LABELS["Thread"], "Threads")

    def test_first_working_api_name_is_used_and_remembered(self):
        def handler(url):
            if "type=ThreadOfCreation" in url and "exchange" in url:
                return EXCHANGE
            raise FakeHTTPError("404")
        s = store(handler)
        items = s.load_type("Thread")
        self.assertEqual([i["name"] for i in items], ["Thread of Fortune"])
        self.assertEqual(s.api_name["Thread"], "ThreadOfCreation")
        self.assertEqual(s.last_error, "")
        self.assertIn("Thread", s.available_types())
        n = len(s._calls)
        s.load_type("Thread", force=True)                         # the known name is tried first
        self.assertIn("type=ThreadOfCreation", s._calls[n])

    def test_missing_optional_category_is_quiet_hidden_and_not_hammered(self):
        def handler(url):
            raise FakeHTTPError("404")
        s = store(handler)
        self.assertEqual(s.load_type("Thread"), [])
        self.assertEqual(s.last_error, "")                        # not an error
        self.assertNotIn("Thread", s.available_types())           # hidden from the Economy list
        n = len(s._calls)
        self.assertEqual(s.load_type("Thread"), [])               # remembered: no new requests
        s.ensure("Thread")
        self.assertEqual(len(s._calls), n)

    def test_a_missing_normal_category_still_reports_an_error(self):
        def handler(url):
            raise FakeHTTPError("boom")
        s = store(handler)
        s.load_type("Currency")
        self.assertIn("Currency", s.last_error)


class CardIcon(unittest.TestCase):
    def test_recognises_and_remembers_the_inventory_icon(self):
        self.assertTrue(icons.is_card_icon(icons.DEFAULT_CARD_ICON))
        other = "https://web.poecdn.com/gen/image/WzI1LDE0LHsiZiI6IjJESXRlbXMvSmV3ZWxzL0dvbGVtVGVtcGVzdCIsInciOjEsImgiOjEsInNjYWxlIjoxfV0/aac7579ae7/GolemTempest.png"
        self.assertFalse(icons.is_card_icon(other))
        self.assertFalse(icons.is_card_icon(None))
        icons.set_card_icon(other)                                # not a card icon: ignored
        self.assertEqual(icons.card_icon(), icons.DEFAULT_CARD_ICON)
        self.assertEqual(icons.DEFAULT_CARD_ICON, "https://web.poecdn.com/image/Art/2DItems/Divination/InventoryIcon.png")
        learned = ("https://web.poecdn.com/gen/image/WzI4LDE0LHsiZiI6IjJESXRlbXMvRGl2aW5hdGlvbi9JbnZlbnRvcnlJY29uIiwidy"
                   "I6MSwiaCI6MSwic2NhbGUiOjF9XQ/0123456789/InventoryIcon.png")
        icons.set_card_icon(learned)
        self.assertEqual(icons.card_icon(), learned)
        icons.set_card_icon(icons.DEFAULT_CARD_ICON)

    def test_failed_download_is_reported(self):
        st = icons.IconStore.__new__(icons.IconStore)
        st._bad = {"https://web.poecdn.com/x.png": time.time()}
        self.assertTrue(st.failed("https://web.poecdn.com/x.png"))
        self.assertFalse(st.failed("https://web.poecdn.com/y.png"))


class Colours(unittest.TestCase):
    def test_rarity_colours_follow_the_game(self):
        self.assertEqual(T.rarity_color("Rare"), "#ffff77")
        self.assertEqual(T.rarity_color("magic"), "#8888ff")
        self.assertEqual(T.rarity_color("Unique"), T.RARITY["unique"])
        self.assertEqual(T.rarity_color("normal"), "#c8c8c8")
        self.assertEqual(T.rarity_color("rare", "gems"), T.RARITY["gem"])         # gems keep their own colour
        self.assertEqual(T.rarity_color("card"), T.RARITY["card"])
        self.assertEqual(T.rarity_color(None), T.TEXT)
        r, g, b = T.rgb(T.RARITY["unique"])
        self.assertTrue(r > g > b and r > 150)                                     # an orange

    def test_hotkey_caps(self):
        self.assertEqual(T.keycaps("ctrl+d"), ["Ctrl", "D"])
        self.assertEqual(T.keycaps("ctrl+alt+d"), ["Ctrl", "Alt", "D"])
        self.assertEqual(T.keycaps("f6"), ["F6"])
        self.assertEqual(T.keycaps(""), [])

    def test_blend_endpoints(self):
        self.assertEqual(T.blend("#000000", "#ffffff", 0), "#000000")
        self.assertEqual(T.blend("#000000", "#ffffff", 1), "#ffffff")


class Fonts(unittest.TestCase):
    def setUp(self):
        self.saved = (T.FONT, T.DISPLAY, T.MONO)

    def tearDown(self):
        T.FONT, T.DISPLAY, T.MONO = self.saved

    def test_picks_installed_families(self):
        fonts.resolve(installed=["Segoe UI", "Alegreya SC", "Consolas"])
        self.assertEqual((T.FONT, T.DISPLAY, T.MONO), ("Segoe UI", "Alegreya SC", "Consolas"))

    def test_fontin_wins_when_installed(self):
        fonts.resolve(installed=["Segoe UI", "Alegreya SC", "Fontin SmallCaps"])
        self.assertEqual(T.DISPLAY, "Fontin SmallCaps")

    def test_falls_back_to_the_ui_font(self):
        fonts.resolve(installed=["Arial"])
        self.assertEqual((T.FONT, T.DISPLAY), ("Arial", "Arial"))

    def test_bundled_fonts_ship_with_their_licence(self):
        names = [os.path.basename(p) for p in fonts.font_files()]
        self.assertIn("AlegreyaSC-Bold.ttf", names)
        self.assertTrue(os.path.exists(os.path.join(fonts.ASSET_DIR, "OFL-AlegreyaSC.txt")))


class HistoryAndLookup(unittest.TestCase):
    def setUp(self):
        from test_core import EngineFlow
        EngineFlow.setUp(self)
        test = self

        class Rec:
            def post(self, fn, *a):
                fn(*a)

            def __getattr__(self, name):
                def f(*a, **k):
                    test.posted.append(name)
                return f
        self.posted = []
        self.eng.ui = Rec()

    def state(self, text):
        p = itemtext.parse(text)
        item, how = self.eng.item_idx.resolve(p)
        return self.eng.build_state(p, item, how)

    def test_snapshot_keeps_what_the_history_panel_needs(self):
        from shrimp.engine import Engine
        st = self.state(S.RARE_GLOVES)
        st["raw"] = S.RARE_GLOVES
        res = {"valuation": {"floor": 6.0, "realistic": 8.0}, "total": 118, "stage": "all filters", "div_rate": 122.0,
               "listings": [{"amount": 6, "currency": "chaos", "account": "a", "indexed": "x", "status": "online",
                             "stock": None, "whisper": "secret"}] * 7}
        snap = Engine.snapshot(st, res)
        self.assertEqual(snap["name"], "Havoc Nails")
        self.assertEqual(snap["rarity"], "rare")
        self.assertEqual(len(snap["listings"]), 5)
        self.assertNotIn("whisper", snap["listings"][0])                         # whispers are not stored
        texts = [m["text"] for m in snap["mods"]]
        self.assertIn("+28 to maximum Life", texts)
        self.assertEqual(snap["raw"], S.RARE_GLOVES)
        self.assertEqual(snap["total"], 118)
        import json
        json.dumps(snap)                                                         # must be JSON-serialisable

    def test_remember_stores_detail_with_the_entry(self):
        st = self.state(S.RARE_GLOVES)
        st["raw"] = S.RARE_GLOVES
        self.eng.history = []
        self.eng._remember(st, {"valuation": {"realistic": 8.0, "values": [1, 2]}, "total": 3, "url": "u", "stage": "s"})
        h = self.eng.history[0]
        self.assertEqual(h["detail"]["raw"], S.RARE_GLOVES)
        self.assertEqual(h["chaos"], 8.0)
        self.assertEqual(h["category"], st.get("category"))

    def test_recheck_prices_the_stored_text(self):
        self.eng.ready.set()
        seen = []
        self.eng.price_state = lambda state: seen.append(state["display_name"])
        self.eng._price_text(S.RARE_GLOVES, False, time.time(), 0.0)
        self.assertEqual(seen, ["Havoc Nails"])
        self.assertIn("price_show_item", self.posted)

    def test_lookup_name_by_rarity(self):
        self.assertEqual(self.eng.lookup_name(S.UNIQUE), "Kaom's Heart")
        self.assertEqual(self.eng.lookup_name(S.RARE_GLOVES), "Apothecary's Gloves")      # rares: the base type
        self.assertEqual(self.eng.lookup_name(S.CARD), "The Doctor")
        self.assertIsNone(self.eng.lookup_name("not an item"))



BISCO = """Item Class: Amulets
Rarity: Unique
Bisco's Collar
Citrine Amulet
--------
Requirements:
Level: 56
--------
Item Level: 84
--------
{ Corruption Implicit Modifier }
30(25-30)% increased Rarity of Items found
--------
Corrupted
"""

FLASK = """Item Class: Utility Flasks
Rarity: Magic
Abecedarian's Quicksilver Flask of Heat
--------
Quality: +20% (augmented)
Lasts 4.80 Seconds
Consumes 30 of 50 Charges on use
Currently has 50 Charges
+40% increased Movement Speed
--------
Requirements:
Level: 27
--------
Item Level: 83
--------
{ Prefix Modifier "Abecedarian's" (Tier: 3) \u2014 Flask }
26(24-28)% increased Charge Recovery
{ Suffix Modifier "of Heat" (Tier: 1) \u2014 Flask }
Immunity to Freeze and Chill during Flask Effect
"""


class SearchPipeline(unittest.TestCase):
    """The price must reflect the ticked modifiers: no silent fall-back to a bare base price."""

    def setUp(self):
        from test_core import EngineFlow
        from shrimp import items, trade
        from shrimp.statmatch import StatIndex
        EngineFlow.setUp(self)
        self.trade = trade
        eng = self.eng
        stats = [
            {"id": "implicit.stat_rarity", "text": "#% increased Rarity of Items found", "group": "Implicit"},
            {"id": "explicit.stat_rarity", "text": "#% increased Rarity of Items found", "group": "Explicit"},
            {"id": "explicit.stat_recovery", "text": "#% increased Charge Recovery", "group": "Explicit"},
            {"id": "explicit.stat_freeze", "text": "Immunity to Freeze and Chill during Flask Effect", "group": "Explicit"}]
        eng.stat_idx = StatIndex(stats)
        eng.item_idx = items.ItemIndex([
            {"text": "Bisco's Collar", "name": "Bisco's Collar", "type": "Citrine Amulet", "unique": True,
             "category": "accessories", "disc": None},
            {"text": "Quicksilver Flask", "name": "", "type": "Quicksilver Flask", "unique": False,
             "category": "flasks", "disc": None}])
        self.bodies = []
        self.totals = []

        def fake(league, body, n_fetch=10):
            self.bodies.append(body)
            total = self.totals.pop(0) if self.totals else 5
            lst = [{"amount": 3.0 + i, "currency": "chaos", "account": "a", "whisper": "", "status": "online",
                    "indexed": "", "stock": None, "icon": None} for i in range(min(total, 5))]
            return {"id": "sid", "total": total, "listings": lst, "icon": None, "url": "u"}
        trade.search_and_fetch = fake
        self._orig = trade.search_and_fetch

    def state(self, text):
        p = itemtext.parse(text)
        item, how = self.eng.item_idx.resolve(p)
        st = self.eng.build_state(p, item, how)
        return st

    def stat_ids(self, body):
        return [f["id"] for g in body["query"]["stats"] for f in g["filters"]]

    def test_white_cluster_jewel_is_searched_as_a_white_base_with_its_exact_passive_count(self):
        """A white 12-passive Large Cluster Jewel was priced 5c (it sells for 20c): 8-12 passive jewels and rare /
        fractured bricked ones were in the search."""
        from shrimp import items
        from shrimp.statmatch import StatIndex
        self.eng.stat_idx = StatIndex([
            {"id": "enchant.stat_count", "text": "Adds # Passive Skills", "group": "Enchant"},
            {"id": "enchant.stat_sockets", "text": "# Added Passive Skills are Jewel Sockets", "group": "Enchant"}])
        self.eng.item_idx = items.ItemIndex([{"text": "Large Cluster Jewel", "name": "", "type": "Large Cluster Jewel",
                                              "unique": False, "category": "jewels", "disc": None}])
        text = "\n".join(["Item Class: Jewels", "Rarity: Normal", "Large Cluster Jewel", "--------", "Item Level: 84",
                          "--------", "Adds 12 Passive Skills (enchant)",
                          "2 Added Passive Skills are Jewel Sockets (enchant)", "--------",
                          "Place into an allocated Large Jewel Socket on the Passive Skill Tree.", ""])
        st = self.state(text)
        count = next(r for r in st["rows"] if r.get("id") == "enchant.stat_count")
        self.assertEqual((count["enabled"], count["min"], count["max"]), (True, 12, 12))
        res = self.eng._search(st)
        q = self.bodies[0]["query"]
        self.assertEqual(q["filters"]["type_filters"]["filters"]["rarity"]["option"], "normal")
        self.assertEqual(res["rarity"], "normal")
        rare = self.state(text.replace("Rarity: Normal", "Rarity: Rare\nCrimson Spiral"))
        count = next(r for r in rare["rows"] if r.get("id") == "enchant.stat_count")
        self.assertEqual((count["min"], count["max"]), (None, 12))         # a finished one: fewer passives is better
        self.eng._search(rare)
        self.assertEqual(self.bodies[-1]["query"]["filters"]["type_filters"]["filters"]["rarity"]["option"],
                         "nonunique")

    def test_corrupted_unique_implicit_is_part_of_the_search(self):
        st = self.state(BISCO)
        row = next(r for r in st["rows"] if r["kind"] == "stat")
        self.assertEqual(row["id"], "implicit.stat_rarity")
        self.assertTrue(row["enabled"])
        self.assertEqual(row["min"], 30)                                # 30(25-30): a perfect roll is searched as perfect
        self.totals = [1]                                              # one listing: still the answer
        res = self.eng._search(st)
        self.assertEqual(len(self.bodies), 1)                           # no further "fallback" queries
        self.assertIn("implicit.stat_rarity", self.stat_ids(self.bodies[0]))
        self.assertEqual(self.bodies[0]["query"]["name"], "Bisco's Collar")
        self.assertEqual(res["stage"], "exact")
        self.assertEqual(res["confidence"], "low")

    def test_zero_results_relax_rolls_but_never_drop_the_modifier(self):
        st = self.state(BISCO)
        self.totals = [0, 0]
        res = self.eng._search(st)
        self.assertEqual(len(self.bodies), 2)
        for b in self.bodies:
            self.assertIn("implicit.stat_rarity", self.stat_ids(b))     # the modifier is in every query
        self.assertEqual(self.bodies[1]["query"]["stats"][0]["filters"][0]["value"]["min"], 24)          # 30 x 0.8
        self.assertEqual(res["total"], 0)
        self.assertEqual(res["confidence"], "none")
        self.assertIsNone(res["valuation"])                              # nothing to price: not a base price

    def test_relaxed_rolls_are_labelled(self):
        st = self.state(BISCO)
        self.totals = [0, 4]
        res = self.eng._search(st)
        self.assertEqual(res["stage"], "rolls relaxed 20%")

    def test_magic_flask_ticks_every_mod_and_searches_by_category(self):
        st = self.state(FLASK)
        stat_rows = [r for r in st["rows"] if r["kind"] == "stat"]
        self.assertTrue(stat_rows and all(r["enabled"] for r in stat_rows))
        self.eng._search(st)
        q = self.bodies[0]["query"]
        self.assertNotIn("type", q)                                     # not pinned to one base type ...
        tf = q["filters"]["type_filters"]["filters"]
        self.assertEqual(tf["category"]["option"], "flask")              # ... but the whole flask category,
        self.assertEqual(tf["rarity"]["option"], "nonunique")            # any non-unique rarity
        self.assertIn("explicit.stat_recovery", self.stat_ids(self.bodies[0]))
        self.assertIn("explicit.stat_freeze", self.stat_ids(self.bodies[0]))           # value-less mods count too
        self.assertEqual(q["status"]["option"], "securable")            # instant buyouts only by default
        st["instant"] = False                                             # 'Instant buyout' off: whispers too
        self.eng._search(st)
        self.assertEqual(self.bodies[-1]["query"]["status"]["option"], "available")

    def test_no_modifier_selected_prices_the_base_and_says_so(self):
        st = self.state(FLASK)
        for r in st["rows"]:
            r["enabled"] = False
        res = self.eng._search(st)
        q = self.bodies[0]["query"]
        self.assertEqual(q["type"], "Quicksilver Flask")
        self.assertEqual(res["scope"], "base")
        self.assertEqual(res["n_filters"], 0)

    def test_exact_base_option_pins_the_base_type(self):
        st = self.state(FLASK)
        st["exact_base"] = True
        res = self.eng._search(st)
        self.assertEqual(self.bodies[0]["query"]["type"], "Quicksilver Flask")
        self.assertEqual(res["scope"], "base")


class Category(unittest.TestCase):
    def test_trade_category_table(self):
        from shrimp import items
        self.assertEqual(items.trade_category("Utility Flasks"), "flask")
        self.assertEqual(items.trade_category("Body Armours"), "armour.chest")
        self.assertEqual(items.trade_category("Jewels", "Medium Cluster Jewel"), "jewel.cluster")
        self.assertIsNone(items.trade_category("Stackable Currency"))
        self.assertIsNone(items.trade_category(""))

if __name__ == "__main__":
    unittest.main()
