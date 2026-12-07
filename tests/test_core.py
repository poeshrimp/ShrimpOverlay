import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)

import samples as S
from shrimp import clipboard, icons, itemtext, items, ninja as nj, trade
from shrimp.filters import build_chips, compute_equipment_filters
from shrimp.gamedata import build_compact, enrich, tier_for, value_range
from shrimp.statmatch import MatchCtx, StatIndex, norm_stat, resolve_duplicates, strip_alt_range
from shrimp.ui.graphmodel import GraphModel, smooth_samples
from shrimp.winutil import parse_hotkey


class ParserTests(unittest.TestCase):
    def test_rare_with_implicits_and_corruption(self):
        p = itemtext.parse(S.RARE_GLOVES)
        self.assertEqual((p["rarity"], p["name"], p["base"], p["item_class"]), ("Rare", "Havoc Nails", "Apothecary's Gloves", "Gloves"))
        kinds = [(m["text"], m["kind"]) for m in p["mods"]]
        self.assertIn(("+6% to Chaos Damage over Time Multiplier", "implicit"), kinds)
        self.assertIn(("+28 to maximum Life", "explicit"), kinds)
        self.assertEqual((p["item_level"], p["quality"], p["links"], p["socket_count"]), (86, 20, 4, 4))
        self.assertIn("corrupted", p["flags"])
        self.assertTrue(p["is_armour"] and not p["is_weapon"])

    def test_unique(self):
        p = itemtext.parse(S.UNIQUE)
        self.assertEqual((p["name"], p["base"]), ("Kaom's Heart", "Glorious Plate"))

    def test_gem_level_quality_and_not_requirement_level(self):
        p = itemtext.parse(S.GEM)
        self.assertEqual((p["name"], p["gem_level"], p["quality"]), (None, 20, 20))
        self.assertEqual(p["base"], "Anomalous Cleave")
        self.assertEqual(p["requirements"].get("Level"), "70")      # requirement level is separate

    def test_currency_card_map_magic(self):
        c = itemtext.parse(S.CURRENCY)
        self.assertEqual((c["base"], c["stack"], c["stack_max"]), ("Divine Orb", 12, 10))
        d = itemtext.parse(S.CARD)
        self.assertEqual((d["base"], d["stack"], d["stack_max"]), ("The Doctor", 1, 8))
        m = itemtext.parse(S.MAP)
        self.assertEqual((m["map_tier"], m["item_level"]), (16, 83))
        g = itemtext.parse(S.MAGIC)
        self.assertEqual((g["rarity"], g["base"]), ("Magic", "Rustic Sash of the Whelpling"))
        self.assertEqual([x["kind"] for x in g["mods"]], ["implicit", "explicit"])

    def test_advanced_text_tiers_names_ranges(self):
        p = itemtext.parse(S.ADVANCED)
        self.assertTrue(p["advanced"])
        by = {m["text"]: m for m in p["mods"]}
        hale = by["+77(70-79) to maximum Life"]
        self.assertEqual((hale["mod_name"], hale["tier"], hale["affix"], hale["kind"]), ("Hale", 4, "prefix", "explicit"))
        self.assertEqual(by["+12(10-14)% to Fire Resistance"]["kind"], "crafted")
        self.assertEqual(by["+30(20-30) to maximum Life"]["kind"], "implicit")

    def test_weapon_props_feed_dps(self):
        p = itemtext.parse(S.WAND)
        self.assertTrue(p["is_weapon"])
        rows = compute_equipment_filters(p["prop_lines"])
        self.assertEqual(rows[0]["equip"], "dps")
        self.assertEqual(p["links"], 2)
        self.assertIn("crucible", [m["kind"] for m in p["mods"]])

    def test_garbage_and_empty(self):
        self.assertFalse(itemtext.parse("hello world")["ok"])
        self.assertFalse(itemtext.parse("")["ok"])
        self.assertFalse(itemtext.parse(None)["ok"])


DB = [
    {"text": "Apothecary's Gloves", "name": "", "type": "Apothecary's Gloves", "unique": False, "category": "armour", "disc": None},
    {"text": "Kaom's Heart", "name": "Kaom's Heart", "type": "Glorious Plate", "unique": True, "category": "armour", "disc": None},
    {"text": "Glorious Plate", "name": "", "type": "Glorious Plate", "unique": False, "category": "armour", "disc": None},
    {"text": "Divine Orb", "name": "", "type": "Divine Orb", "unique": False, "category": "currency", "disc": None},
    {"text": "Anomalous Cleave", "name": "", "type": "Cleave", "unique": False, "category": "gems", "disc": "alt_x"},
    {"text": "The Doctor", "name": "The Doctor", "type": "Divination Card", "unique": False, "category": "cards", "disc": None},
    {"text": "Rustic Sash", "name": "", "type": "Rustic Sash", "unique": False, "category": "accessories", "disc": None},
    {"text": "Tower Map", "name": "", "type": "Tower Map", "unique": False, "category": "maps", "disc": None},
    {"text": "Calling Wand", "name": "", "type": "Calling Wand", "unique": False, "category": "weapons", "disc": None},
]


class ResolveTests(unittest.TestCase):
    def setUp(self):
        self.ix = items.ItemIndex(DB)

    def r(self, text):
        e, how = self.ix.resolve(itemtext.parse(text))
        return (e or {}).get("text"), how, (e or {}).get("disc")

    def test_every_kind_of_item(self):
        self.assertEqual(self.r(S.RARE_GLOVES)[:2], ("Apothecary's Gloves", "base"))
        self.assertEqual(self.r(S.UNIQUE)[:2], ("Kaom's Heart", "unique"))
        self.assertEqual(self.r(S.CURRENCY)[0], "Divine Orb")
        self.assertEqual(self.r(S.GEM), ("Anomalous Cleave", "exact", "alt_x"))   # alternate-quality gem keeps its discriminator
        self.assertEqual(self.r(S.CARD)[0], "The Doctor")
        self.assertEqual(self.r(S.MAGIC)[:2], ("Rustic Sash", "magic"))
        self.assertEqual(self.r(S.MAP)[0], "Tower Map")
        self.assertEqual(self.r(S.WAND)[0], "Calling Wand")

    def test_unknown_unique_falls_back_to_base_and_unknown_item_is_none(self):
        t = S.UNIQUE.replace("Kaom's Heart", "Brand New Unique")
        self.assertEqual(self.r(t)[:2], ("Glorious Plate", "base"))
        self.assertEqual(self.r(S.GEM.replace("Anomalous Cleave", "Nonexistent Gem"))[0], None)


STATS = [
    {"id": "explicit.life", "text": "+# to maximum Life", "group": "Explicit"},
    {"id": "implicit.life", "text": "+# to maximum Life", "group": "Implicit"},
    {"id": "crafted.life", "text": "+# to maximum Life", "group": "Crafted"},
    {"id": "explicit.fire", "text": "+#% to Fire Resistance", "group": "Explicit"},
    {"id": "crafted.fire", "text": "+#% to Fire Resistance", "group": "Crafted"},
    {"id": "explicit.addf", "text": "Adds # to # Fire Damage", "group": "Explicit"},
    {"id": "explicit.addf_l", "text": "Adds # to # Fire Damage (Local)", "group": "Explicit"},
    {"id": "explicit.ar_l", "text": "+# to Armour (Local)", "group": "Explicit"},
    {"id": "explicit.ar", "text": "+# to Armour", "group": "Explicit"},
]
IX = StatIndex(STATS)


class StatTests(unittest.TestCase):
    def test_exact_value(self):
        m = IX.match("+95 to maximum Life")
        self.assertEqual((m["id"], m["value"], m["approx"]), ("explicit.life", 95, False))

    def test_kind_picks_the_right_group(self):
        self.assertEqual(IX.match("+30 to maximum Life", MatchCtx(block="implicit"))["id"], "implicit.life")
        self.assertEqual(IX.match("+12% to Fire Resistance", MatchCtx(block="crafted"))["id"], "crafted.fire")
        self.assertEqual(IX.match("+12% to Fire Resistance", MatchCtx(block="explicit"))["id"], "explicit.fire")

    def test_local_variants_by_item_type(self):
        self.assertEqual(IX.match("Adds 1 to 5 Fire Damage", MatchCtx(is_weapon=True))["id"], "explicit.addf_l")
        self.assertEqual(IX.match("Adds 1 to 5 Fire Damage")["id"], "explicit.addf")
        self.assertEqual(IX.match("+12 to Armour", MatchCtx(is_armour=True))["id"], "explicit.ar_l")
        self.assertEqual(IX.match("Adds 1 to 5 Fire Damage")["value"], 3)

    def test_no_wrong_element_and_no_nonsense(self):
        self.assertIsNone(IX.match("+30% to Chaos Resistance"))
        self.assertIsNone(IX.match("Flavour text of a unique item"))

    def test_advanced_range_is_stripped_not_averaged(self):
        self.assertEqual(strip_alt_range("+82(70-100) to maximum Life"), ("+82 to maximum Life", (70.0, 100.0)))
        m = IX.match("+82(70-100) to maximum Life")
        self.assertEqual((m["value"], m["range_shown"]), (82, (70.0, 100.0)))

    def test_same_stat_twice_keeps_both_lines(self):
        a = IX.match("+30 to maximum Life"); a["line_index"] = 0
        b = IX.match("+95 to maximum Life"); b["line_index"] = 1
        resolve_duplicates([a, b])
        self.assertEqual((a["group"], b["group"]), ("Implicit", "Explicit"))

    def test_search_and_suggest(self):
        self.assertEqual(IX.search("fire res")[0]["id"], "explicit.fire")
        self.assertEqual(IX.suggest("+10 to maxmum Lfe", 1)[0]["norm"], "# to maximum life")
        self.assertEqual(IX.match("+10 to maximun Lfe")["id"], "explicit.life")     # one typo per word still resolves
        self.assertEqual(norm_stat("+#% to Fire Resistance"), norm_stat("+40% to Fire Resistance"))


class ClipboardTests(unittest.TestCase):
    class Fake:
        def __init__(self, texts, answer_on=1):
            self.seq, self.texts, self.sent, self.answer_on, self.cur = 0, list(texts), 0, answer_on, ""

        def sequence(self):
            return self.seq

        def send_copy(self):
            self.sent += 1
            if self.sent >= self.answer_on and self.texts:
                self.cur = self.texts.pop(0)
                self.seq += 1

        def get_text(self):
            return self.cur

        def sleep(self, s):
            pass

    def _sent_keys(self, held):
        from shrimp import winutil
        sent, orig = [], (winutil.key_down, winutil.send_keys)
        winutil.key_down = lambda vk: vk in held
        winutil.send_keys = lambda *ev: sent.extend(ev) or True
        try:
            clipboard.send_copy()
        finally:
            winutil.key_down, winutil.send_keys = orig
        return sent

    def test_copy_lets_go_of_alt_so_the_game_gets_ctrl_c(self):
        """Ctrl+Alt+D found no item: the game got Ctrl+Alt+C (AltGr+C on many layouts), no copy."""
        from shrimp import winutil
        C, CTRL, ALT = clipboard.VK_C, winutil.VK_CONTROL, winutil.VK_MENU
        self.assertEqual(self._sent_keys({CTRL, ALT}), [("up", ALT), ("down", C), ("up", C)])
        self.assertEqual(self._sent_keys({CTRL}), [("down", C), ("up", C)])
        self.assertEqual(self._sent_keys(set()), [("down", CTRL), ("down", C), ("up", C), ("up", CTRL)])

    def test_a_fired_hotkey_keeps_its_key_until_let_go(self):
        """After Ctrl+Alt+D the copy lets Alt go while D is still held: that is not a fresh Ctrl+D."""
        from shrimp.winutil import HotkeyPoller
        p = HotkeyPoller()
        p.set_bindings({"check": ("ctrl+d", lambda: None), "check_locked": ("ctrl+alt+d", lambda: None)})
        D = parse_hotkey("d")[1]
        names = lambda mods, d: [n for n, _ in p.step(set(mods), lambda vk: d and vk == D)]
        self.assertEqual(names({"ctrl", "alt"}, True), ["check_locked"])
        self.assertEqual(names({"ctrl"}, True), [])                     # Alt let go by the copy, D still down
        self.assertEqual(names({"ctrl"}, False), [])                    # D let go
        self.assertEqual(names({"ctrl"}, True), ["check"])              # a real Ctrl+D afterwards still works

    def test_reads_item_text(self):
        b = self.Fake([S.RARE_GLOVES])
        self.assertEqual(clipboard.grab_item_text(0.05, b), S.RARE_GLOVES)
        self.assertEqual(b.sent, 1)

    def test_one_copy_per_key_press_never_a_retry(self):
        b = self.Fake([S.UNIQUE], answer_on=2)              # the game swallowed the copy
        self.assertIsNone(clipboard.grab_item_text(0.03, b))
        self.assertEqual(b.sent, 1)                          # GGG policy: one action per manual key press

    def test_gives_up_cleanly(self):
        self.assertIsNone(clipboard.grab_item_text(0.03, self.Fake([], answer_on=99)))

    def test_non_item_clipboard_is_returned_for_a_clear_error(self):
        t = clipboard.grab_item_text(0.03, self.Fake(["just some text"]))
        self.assertFalse(itemtext.parse(t)["ok"])


class IconTests(unittest.TestCase):
    def test_url_shapes(self):
        self.assertEqual(icons.normalize("/gen/image/abc.png"), "https://web.poecdn.com/gen/image/abc.png")
        self.assertEqual(icons.normalize("//web.poecdn.com/x.png"), "https://web.poecdn.com/x.png")
        self.assertEqual(icons.normalize("https://a/b.png"), "https://a/b.png")
        self.assertIsNone(icons.normalize(None))

    def test_card_art_url(self):
        self.assertEqual(icons.card_art_url("The Doctor"), "https://web.poecdn.com/image/divination-card/TheDoctor.png")
        self.assertEqual(icons.card_art_url("Brother's Gift"), "https://web.poecdn.com/image/divination-card/BrothersGift.png")
        self.assertEqual(icons.card_art_url("x", "HouseOfMirrors"), "https://web.poecdn.com/image/divination-card/HouseOfMirrors.png")

    def test_ninja_lines_carry_real_icons(self):
        cur = nj.parse_stash_currency({"lines": [{"currencyTypeName": "Chaos Orb", "chaosEquivalent": 1}],
                                       "currencyDetails": [{"name": "Chaos Orb", "icon": "https://web.poecdn.com/c.png"}]})
        self.assertEqual(cur[0]["icon"], "https://web.poecdn.com/c.png")
        ex = nj.parse_exchange({"core": {"primary": "chaos"}, "items": [{"id": "d", "name": "Divine Orb", "image": "/gen/image/d.png"}],
                                "lines": [{"id": "d", "primaryValue": 210}]})
        self.assertEqual(ex[0]["icon"], "https://web.poecdn.com/gen/image/d.png")
        st = nj.parse_stash_items({"lines": [{"name": "Kaom's Heart", "chaosValue": 5, "icon": "https://x/k.png"}]})
        self.assertEqual(st[0]["icon"], "https://x/k.png")

    def test_store_finds_currency_icons_by_trade_id(self):
        s = nj.NinjaStore()
        cur = nj.parse_stash_currency({"lines": [{"currencyTypeName": "Divine Orb", "chaosEquivalent": 210}],
                                       "currencyDetails": [{"name": "Divine Orb", "icon": "https://web.poecdn.com/d.png"}]})
        s.lists["Currency"] = cur
        s._reindex()
        self.assertEqual(s.currency_icon("divine"), "https://web.poecdn.com/d.png")

    def test_icon_store_downloads_once_and_caches(self):
        import io, tempfile
        from PIL import Image
        buf = io.BytesIO(); Image.new("RGBA", (4, 4), (255, 0, 0, 255)).save(buf, "PNG")
        calls = []

        class R:
            status_code = 200
            content = buf.getvalue()

        class H:
            def get(self, url, **k):
                calls.append(url)
                return R

        icons.CACHE_DIR = tempfile.mkdtemp()
        posted = []
        store = icons.IconStore(lambda fn, *a: posted.append((fn, a)))
        store._http = H()
        store._download("https://web.poecdn.com/x.png")
        store._download("https://web.poecdn.com/x.png")
        self.assertTrue(store.has("https://web.poecdn.com/x.png"))
        self.assertEqual(len(calls), 2)                    # direct calls; the pool path dedupes in-flight URLs
        store._inflight.add("u")
        store._fetch("u")                                   # already in flight: no second job
        self.assertEqual(len(store._inflight), 1)


class IconFailureTests(unittest.TestCase):
    def test_waiting_views_hear_about_a_missing_picture_too(self):
        import tempfile
        class R:
            status_code, content = 404, b""

        class H:
            def get(self, url, timeout=None):
                return R
        icons.CACHE_DIR = tempfile.mkdtemp()
        posted = []
        store = icons.IconStore(lambda fn, *a: posted.append(fn))
        store._http = H()
        heard = []
        store._waiting["https://web.poecdn.com/gone.png"] = [lambda: heard.append(1)]
        store._download("https://web.poecdn.com/gone.png")
        self.assertTrue(store.failed("https://web.poecdn.com/gone.png"))
        self.assertEqual(len(posted), 1)                   # the view is told, so it can use its fallback

    def test_cover_crop_fills_the_box(self):
        import tempfile
        from PIL import Image
        icons.CACHE_DIR = tempfile.mkdtemp()
        store = icons.IconStore(lambda fn, *a: None)
        path = os.path.join(icons.CACHE_DIR, "wide.png")
        Image.new("RGBA", (300, 200), (200, 10, 10, 255)).save(path)
        import shrimp.ui.fx as fxm
        orig = fxm.to_photo
        fxm.to_photo = lambda img: img                     # keep the PIL image to inspect it
        try:
            self.assertEqual(store._load(path, ("u", (42, 26), "cover")).size, (42, 26))
            self.assertEqual(store._load(path, ("u", (42, 26))).size, (39, 26))      # fit keeps the aspect
        finally:
            fxm.to_photo = orig


class TradeAndEconomyTests(unittest.TestCase):
    def test_series_and_exchange_units(self):
        s, c = nj.build_series({"data": [0, -3.2, None, 5.1, 12.0, 9.0, 12.4], "totalChange": 12.4}, 200)
        self.assertAlmostEqual(s[-1], 200, places=3)
        r = nj.parse_exchange({"core": {"primary": "chaos"}, "items": [{"id": "divine", "name": "Divine Orb"}],
                               "lines": [{"id": "divine", "primaryValue": 210.0}]})
        self.assertEqual(r[0]["chaos"], 210.0)

    def test_valuation_drops_bait(self):
        L = lambda a: {"amount": a, "currency": "chaos"}
        v = trade.valuation([L(1), L(50), L(55), L(60), L(65), L(900)], {"chaos": 1})
        self.assertEqual((v["floor"], v["dropped"]), (50, 2))

    def test_query_shape_with_links_chip(self):
        rows = [{"kind": "stat", "id": "explicit.life", "enabled": True, "min": 80, "max": None}]
        chest = S.RARE_GLOVES.replace("Item Class: Gloves", "Item Class: Body Armours").replace(
            "Sockets: R-G-B-B", "Sockets: R-G-B-B-G-R")
        ctx = itemtext.to_ctx(itemtext.parse(chest))
        chips = build_chips({"category": "armour", "unique": False}, ctx, {"links", "ilvl", "quality"})
        self.assertIn("6L", [c["label"] for c in chips])
        q = trade.build_query({"type": "Astral Plate", "category": "armour"}, rows, chips, "L", {}, "rare")["query"]
        self.assertEqual(q["filters"]["socket_filters"]["filters"]["links"], {"min": 6})
        self.assertEqual(q["stats"][0]["filters"][0]["value"], {"min": 80})

    def test_no_links_chip_on_items_that_cannot_have_six_sockets(self):
        bad = S.RARE_GLOVES.replace("Sockets: R-G-B-B", "Sockets: R-G-B-B-G-R")     # impossible on gloves
        ctx = itemtext.to_ctx(itemtext.parse(bad))
        self.assertEqual(ctx["links"], 6)
        chips = build_chips({"category": "armour", "unique": False}, ctx, {"links", "ilvl"})
        self.assertNotIn("links", [c["key"] for c in chips])

    def test_quality_chip_from_20_percent_ticked_above_it(self):
        from shrimp.filters import cluster_ilvl
        base = {"flags": [], "item_level": 86, "rarity": "rare", "item_class": "Body Armours"}
        chips = lambda q, cat="armour": {c["key"]: c for c in build_chips({"category": cat, "unique": False},
                                                                          dict(base, quality=q), {"quality", "ilvl"})}
        self.assertNotIn("quality", chips(18))
        self.assertEqual((chips(20)["quality"]["label"], chips(20)["quality"]["enabled"]), ("Quality ≥ 20%", False))
        self.assertEqual((chips(23)["quality"]["value"], chips(23)["quality"]["enabled"]), ({"min": 23}, True))
        self.assertNotIn("quality", chips(23, "accessories"))           # jewellery has no quality to buy
        self.assertEqual([cluster_ilvl(i) for i in (86, 84, 83, 74, 67, 49)], [84, 84, 75, 68, 50, 1])
        cl = build_chips({"category": "jewels", "unique": False, "type": "Large Cluster Jewel"},
                         dict(base, item_level=86, rarity="normal", item_class="Jewels"), {"ilvl"})
        self.assertEqual(cl[0]["value"], {"min": 84})                   # an 86 is the same buy as an 84

    def test_chip_ids_unknown_to_the_trade_site_are_dropped(self):
        ctx = itemtext.to_ctx(itemtext.parse(S.RARE_GLOVES))
        self.assertEqual(build_chips({"category": "armour"}, ctx, set()), [])

    def test_hotkeys(self):
        self.assertEqual(parse_hotkey("ctrl+d")[1], 0x44)
        self.assertEqual(parse_hotkey("ctrl+alt+d")[0], frozenset({"ctrl", "alt"}))

    def test_range_database_tiers(self):
        raw = {"stat_translations": [{"ids": ["life"], "English": [{"string": "{0:+d} to maximum Life"}]}],
               "mods": {"a": {"generation_type": "prefix", "domain": "item", "name": "Hale", "required_level": 30,
                              "stats": [{"id": "life", "min": 70, "max": 79}]}}}
        g = build_compact(raw)
        self.assertEqual(value_range(g, "# to maximum life"), (70, 79))
        self.assertEqual(tier_for(g, "# to maximum life", 75)[0], "Hale")
        self.assertEqual(enrich({"norm": "# to maximum life", "value": 75}, g)["affix"], "prefix")


class GraphTests(unittest.TestCase):
    def test_graph_model(self):
        g = GraphModel([100, 95, 110, 130], 540, 150)
        self.assertTrue(g.up)
        self.assertAlmostEqual(g.pct, 30.0)

    def test_monotone_smoothing(self):
        s = smooth_samples([1, 2, 2, 5], 30)
        self.assertTrue(all(b >= a - 1e-9 for a, b in zip(s, s[1:])))


class EngineFlow(unittest.TestCase):
    """clipboard text -> engine state, the way a Ctrl+D produces it."""

    def setUp(self):
        from shrimp.engine import Engine

        class UI:
            def post(self, fn, *a): fn(*a)
            def __getattr__(self, n): return lambda *a, **k: None
        stats = list(STATS) + [
            {"id": "explicit.dex", "text": "+# to Dexterity", "group": "Explicit"},
            {"id": "explicit.es", "text": "+# to maximum Energy Shield", "group": "Explicit"},
            {"id": "explicit.lit", "text": "+#% to Lightning Resistance", "group": "Explicit"},
            {"id": "explicit.chaos", "text": "+#% to Chaos Resistance", "group": "Explicit"},
            {"id": "explicit.aes", "text": "#% increased Armour and Energy Shield", "group": "Explicit"},
            {"id": "implicit.dotm", "text": "+#% to Chaos Damage over Time Multiplier", "group": "Implicit"},
            {"id": "explicit.dotm", "text": "+#% to Chaos Damage over Time Multiplier", "group": "Explicit"},
            {"id": "implicit.psn", "text": "#% chance to Poison on Hit", "group": "Implicit"},
            {"id": "pseudo.ele", "text": "+#% total Elemental Resistance", "group": "Pseudo"},
            {"id": "pseudo.res", "text": "+#% total Resistance", "group": "Pseudo"},
            {"id": "pseudo.chaos", "text": "+#% total to Chaos Resistance", "group": "Pseudo"},
            {"id": "pseudo.life", "text": "+# total maximum Life", "group": "Pseudo"}]
        self.eng = Engine({"hotkeys": {"check": "ctrl+d"}, "ninja_refresh_minutes": 60, "listings_fetch": 10}, UI())
        self.eng.stat_idx = StatIndex(stats)
        self.eng.pseudo = trade.pseudo_lookup(stats)
        self.eng.item_idx = items.ItemIndex(DB)

    def state(self, text):
        p = itemtext.parse(text)
        item, how = self.eng.item_idx.resolve(p)
        return self.eng.build_state(p, item, how)

    def test_rare_gloves_implicits_are_implicits(self):
        st = self.state(S.RARE_GLOVES)
        self.assertEqual((st["display_name"], st["base_line"], st["rarity"], st["category"]),
                         ("Havoc Nails", "Apothecary's Gloves", "rare", "armour"))
        by = {r["text"]: r for r in st["rows"] if r["kind"] == "stat"}
        self.assertEqual(by["+#% to Chaos Damage over Time Multiplier"]["section"], "Implicit")
        self.assertTrue(by["+# to maximum Life"]["folded"])     # counted in the life total, not searched twice
        self.assertFalse(by["+# to maximum Life"]["enabled"])
        life = next(r for r in st["rows"] if r.get("id") == "pseudo.life")
        self.assertEqual(life["value"], 28)
        self.assertEqual(st["unmatched_info"], [])
        self.assertTrue(st["corrupted"])
        self.assertIn("6L", [c["label"] for c in st["chips"]]) if self.eng.filter_ids else None

    def test_pseudo_totals(self):
        st = self.state(S.RARE_GLOVES)
        pseudo = {r["text"]: r["value"] for r in st["rows"] if r["kind"] == "pseudo"}
        self.assertEqual(pseudo["+#% total Elemental Resistance"], 37)
        self.assertEqual(pseudo["+#% total to Chaos Resistance"], 28)
        self.assertEqual(pseudo["+# total maximum Life"], 28)
        folded = {r["text"] for r in st["rows"] if r["kind"] == "stat" and r.get("folded")}
        # single resistances are folded into the totals; Dexterity alone is not a total worth adding
        self.assertIn("+#% to Lightning Resistance", folded)
        self.assertNotIn("+# to Dexterity", folded)

    def test_gem_currency_card_states(self):
        g = self.state(S.GEM)
        self.assertEqual((g["rarity"], g["category"], g["ctx"]["gem_level"]), ("gem", "gems", 20))
        self.assertEqual(g["item"]["disc"], "alt_x")
        c = self.state(S.CURRENCY)
        self.assertEqual(c["ctx"]["stack"], 12)
        d = self.state(S.CARD)
        self.assertEqual((d["rarity"], d["category"]), ("card", "cards"))

    def test_advanced_text_shows_tier_and_affix(self):
        db = DB + [{"text": "Coral Ring", "name": "", "type": "Coral Ring", "unique": False, "category": "accessories", "disc": None}]
        self.eng.item_idx = items.ItemIndex(db)
        st = self.state(S.ADVANCED)
        life = next(r for r in st["rows"] if r["text"] == "+# to maximum Life" and r["value"] == 77)
        self.assertEqual((life["section"], life["tier_text"]), ("Prefixes", 'T4 "Hale"'))

    def test_unreadable_modifier_gets_suggestions(self):
        st = self.state(S.RARE_GLOVES.replace("+28 to maximum Life", "+28 to maximum Life of the Whale"))
        self.assertEqual(len(st["unmatched_info"]), 1)
        self.assertEqual(st["unmatched_info"][0]["suggestions"][0]["norm"], "# to maximum life")


class Isolation(unittest.TestCase):
    def test_tests_never_touch_the_real_data_folder(self):
        import tempfile
        from shrimp import config
        self.assertTrue(os.path.abspath(config.TMP).startswith(os.path.abspath(tempfile.gettempdir())), config.TMP)


class HideoutCommand(unittest.TestCase):
    def _run(self, front=True, held=()):
        from shrimp import clipboard as C, winutil as W
        clip = {"v": "my clipboard"}
        sent = []
        ok = C.chat_command("/hideout", in_front=lambda: front, get=lambda: clip["v"],
                            put=lambda t: clip.__setitem__("v", t) or True,
                            keys=lambda *e: sent.append((e, clip["v"])) or True,
                            held=lambda vk: vk in held, sleep=lambda s: None)
        return ok, sent, clip["v"], C, W

    def test_types_the_command_and_restores_the_clipboard(self):
        ok, sent, clip, C, W = self._run()
        self.assertTrue(ok)
        events, clip_at_send = sent[0]
        self.assertEqual(clip_at_send, "/hideout")
        self.assertEqual(events[0], ("down", C.VK_RETURN))
        self.assertIn(("down", C.VK_V), events)
        self.assertEqual(events[-1], ("up", C.VK_RETURN))
        self.assertEqual(clip, "my clipboard")

    def test_nothing_happens_outside_the_game(self):
        ok, sent, clip, C, W = self._run(front=False)
        self.assertFalse(ok)
        self.assertEqual((sent, clip), ([], "my clipboard"))

    def test_held_hotkey_modifiers_are_lifted_first(self):
        from shrimp import winutil as W
        ok, sent, clip, C, W = self._run(held=(W.VK_MENU,))
        self.assertEqual(sent[0][0][0], ("up", W.VK_MENU))


if __name__ == "__main__":
    unittest.main()
