"""Live searches: query building (maps, warrants, jewels, price check), regex picks -> trade stats, the saved list,
opening in the browser (faked), and the Live tab's controls (no display, no network)."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import stub_tk
stub_tk.install()

from shrimp import livesearch as LS, mapregex
from shrimp.statmatch import StatIndex

STATS = [{"id": "explicit.stat_rare", "text": "#% increased number of Rare Monsters", "group": "Explicit"},
         {"id": "explicit.stat_reflect", "text": "Monsters reflect #% of Physical Damage", "group": "Explicit"},
         {"id": "implicit.stat_deli", "text": "Players in Area are #% Delirious", "group": "Implicit"},
         {"id": "explicit.stat_1715784068", "text": "Players in Area are #% Delirious", "group": "Explicit"},
         {"id": "pseudo.pseudo_map_more_map_drops", "text": "More Maps: #%", "group": "Pseudo"},
         {"id": "explicit.delirium_reward_currency", "text": "Delirium Reward Type: Currency", "group": "Explicit"},
         {"id": "explicit.delirium_reward_maps", "text": "Delirium Reward Type: Map Items", "group": "Explicit"},
         {"id": "explicit.life", "text": "+# to maximum Life", "group": "Explicit"}]


def filt(body, group):
    return body["query"]["filters"][group]["filters"]


class Builders(unittest.TestCase):
    def test_atlas_drops_is_the_map_bonus_filter(self):
        """3.30 maps read "Atlas Drops: +58%"; the site calls that filter map_bonus. A map_iiq minimum found no maps."""
        self.assertEqual(LS.REGEX_MINS["quantity"], "map_bonus")
        self.assertEqual(LS.MAP_PROPS[0], ("map_bonus", "Atlas Drops"))
        old = filt(LS.map_query(props={"map_iiq": 70}), "map_filters")          # a search saved before the fix
        self.assertEqual(old, {"map_bonus": {"min": 70}})

    def test_map_query(self):
        b = LS.map_query(("16", "17"), {"map_bonus": "80", "map_iir": ""}, {"pseudo.pseudo_map_more_map_drops": 50},
                         want=["explicit.stat_rare"], avoid=["explicit.stat_reflect"], blighted="no", corrupted=True)
        self.assertEqual(filt(b, "type_filters")["category"], {"option": "map"})
        mf = filt(b, "map_filters")
        self.assertEqual(mf["map_tier"], {"min": 16, "max": 17})
        self.assertEqual(mf["map_bonus"], {"min": 80})
        self.assertNotIn("map_iiq", mf)         # maps have no Item Quantity in 3.30: it found nothing
        self.assertNotIn("map_iir", mf)                                     # empty field = no filter
        self.assertEqual(mf["map_blighted"], {"option": "false"})
        self.assertEqual(filt(b, "misc_filters")["corrupted"], {"option": "true"})
        groups = {g["type"]: g for g in b["query"]["stats"]}
        ids = [f["id"] for f in groups["and"]["filters"]]
        self.assertEqual(ids, ["pseudo.pseudo_map_more_map_drops", "explicit.stat_rare"])
        self.assertEqual(groups["and"]["filters"][0]["value"], {"min": 50})
        self.assertEqual([f["id"] for f in groups["not"]["filters"]], ["explicit.stat_reflect"])
        self.assertEqual(b["sort"], {"price": "asc"})
        self.assertEqual(b["query"]["status"], {"option": "online"})

    def test_any_of_the_wanted_is_a_count_group(self):
        b = LS.map_query(want=["a", "b"], want_all=False)
        g = b["query"]["stats"][0]
        self.assertEqual((g["type"], g["value"]), ("count", {"min": 1}))

    def test_price(self):
        b = LS.with_price(LS.map_query(), "2.5", "divine")
        self.assertEqual(filt(b, "trade_filters")["price"], {"max": 2.5, "option": "divine"})
        b = LS.with_price(b, "40", "equiv")
        self.assertEqual(filt(b, "trade_filters")["price"], {"max": 40})       # chaos equivalent: no option
        b = LS.with_price(b, "", "chaos")
        self.assertNotIn("price", filt(b, "trade_filters"))

    def test_warrant_and_jewel(self):
        e = {"text": "Mercenary Warrant (Cardinal)", "type": "Cardinal", "disc": "mercenary_warrant"}
        self.assertEqual(LS.warrant_query(e)["query"]["type"], {"option": "Cardinal", "discriminator": "mercenary_warrant"})
        j = LS.jewel_query("jewel.cluster", {"explicit.life": "7"}, "rare")
        self.assertEqual(filt(j, "type_filters"), {"category": {"option": "jewel.cluster"}, "rarity": {"option": "rare"}})
        self.assertEqual(j["query"]["stats"][0]["filters"][0]["value"], {"min": 7})

    def test_from_price_check_drops_what_means_nothing_live(self):
        body = {"query": {"status": {"option": "available"}, "stats": [],
                          "filters": {"trade_filters": {"filters": {"collapse": {"option": "true"},
                                                                    "indexed": {"option": "1week"},
                                                                    "price": {"max": 5}}}}},
                "sort": {"price": "asc"}}
        b = LS.from_price_check(body)
        self.assertEqual(b["query"]["status"], {"option": "online"})
        self.assertEqual(b["query"]["filters"]["trade_filters"]["filters"], {})
        self.assertEqual(body["query"]["filters"]["trade_filters"]["filters"]["price"], {"max": 5})   # a copy

    def test_delirious_range_reward_and_originator(self):
        b = LS.map_query(delirious=("20", "40"), reward="explicit.delirium_reward_currency", special="originator")
        f = {x["id"]: x["value"] for x in b["query"]["stats"][0]["filters"]}
        self.assertEqual(f[LS.DELIRIOUS], {"min": 20, "max": 40})
        self.assertEqual(f["explicit.delirium_reward_currency"], {})
        self.assertEqual(f[LS.ORIGINATOR], {})
        only_max = LS.map_query(delirious=("", "25"))
        self.assertEqual(only_max["query"]["stats"][0]["filters"][0]["value"], {"max": 25})
        self.assertEqual(LS.map_query(delirious=("", ""))["query"]["stats"], [])

    def test_nightmare_and_not_originator(self):
        self.assertEqual(LS.map_query(special="nightmare")["query"]["type"], "Nightmare Map")
        g = LS.map_query(special="no_originator")["query"]["stats"][0]
        self.assertEqual((g["type"], g["filters"][0]["id"]), ("not", LS.ORIGINATOR))

    def test_reward_types_from_the_catalogue(self):
        self.assertEqual(LS.reward_types(StatIndex(STATS).entries),
                         [("explicit.delirium_reward_currency", "Currency"), ("explicit.delirium_reward_maps", "Map Items")])

    def test_suggest_max(self):
        self.assertEqual(LS.suggest_max(100, 0.8), 80.0)
        self.assertEqual(LS.suggest_max(4, 0.8), 3.2)
        self.assertIsNone(LS.suggest_max(None))


class FromRegex(unittest.TestCase):
    def test_regex_picks_become_trade_stats(self):
        idx = StatIndex(STATS)
        fams = {"rare": {"id": "rare", "text": "#% increased number of Rare Monsters", "token": "num"},
                "refl": {"id": "refl", "text": "Monsters reflect #% of Physical Damage", "token": "f p"},
                "deli": {"id": "deli", "text": "Players in Area are #% Delirious", "token": "rio"},
                "odd": {"id": "odd", "text": "Area has patches of something new", "token": "new"}}
        sel = mapregex.Selection(fams)
        sel.marks = {"rare": "want", "deli": "want", "refl": "avoid", "odd": "want"}
        sel.set_min("quantity", 80)
        want, avoid, want_all, props, missing = LS.from_regex(sel, idx.entries)
        self.assertEqual(sorted(want), ["explicit.stat_1715784068", "explicit.stat_rare"])   # explicit before implicit
        self.assertEqual(avoid, ["explicit.stat_reflect"])
        self.assertEqual(props, {"map_bonus": 80})
        self.assertEqual(missing, ["Area has patches of something new"])     # reported, never guessed

    def test_regex_delirious_range_reaches_the_search(self):
        sel = mapregex.Selection({})
        sel.set_min("deli_min", 10)
        sel.set_min("deli_max", 30)
        want, avoid, want_all, props, _ = LS.from_regex(sel, StatIndex(STATS).entries)
        self.assertEqual(props, {"delirious": (10, 30)})
        b = LS.map_query(props=props)
        self.assertNotIn("map_filters", b["query"]["filters"])
        self.assertEqual(b["query"]["stats"][0]["filters"][0], {"id": LS.DELIRIOUS, "value": {"min": 10, "max": 30},
                                                                 "disabled": False})


class MapsFromRegex(unittest.TestCase):
    def sel(self, tiers=(), specials=()):
        s = mapregex.Selection({})
        s.tiers, s.specials = set(tiers), set(specials)
        return s

    def test_tiers_and_specials(self):
        self.assertEqual(LS.maps_from_regex(self.sel()), {"tier": None, "blighted": "", "special": "", "notes": []})
        m = LS.maps_from_regex(self.sel([14, 15, 16], ["blighted"]))
        self.assertEqual((m["tier"], m["blighted"], m["notes"]), ((14, 16), "blighted", []))
        self.assertEqual(LS.maps_from_regex(self.sel(specials=["ravaged"]))["blighted"], "uber")
        self.assertEqual(LS.maps_from_regex(self.sel(specials=["nightmare"]))["special"], "nightmare")

    def test_what_the_trade_site_cannot_take_is_said(self):
        m = LS.maps_from_regex(self.sel([6, 8], ["blighted", "ravaged", "guardian"]))
        self.assertEqual((m["tier"], m["blighted"]), ((6, 8), ""))
        self.assertEqual(len(m["notes"]), 3)                  # gap, both blight kinds, guardian


class Store(unittest.TestCase):
    def test_add_open_remove_persist(self):
        path = os.path.join(tempfile.mkdtemp(), "live.json")
        st = LS.Store(path, now=lambda: 100.0)
        e = st.add("maps", "T17 juicy", LS.with_price(LS.map_query(), 40), "T17")
        self.assertEqual(LS.summary(e), "T17  ·  up to 40c")
        st.touch(e["id"])
        again = LS.Store(path)
        self.assertEqual(again.items[0]["name"], "T17 juicy")
        self.assertEqual(again.items[0]["opened"], 100.0)
        again.remove(e["id"])
        self.assertEqual(LS.Store(path).items, [])

    def test_open_live_posts_once_and_opens_the_live_page(self):
        calls, opened = [], []

        class R:
            status_code = 200
            headers = {}
            text = '{"id": "AbC123", "result": [], "total": 0}'

            def json(self):
                return json.loads(self.text)

        def request(method, url, **kw):
            calls.append((method, url, json.loads(kw["data"])))
            return R()
        url = LS.open_live("Covens of Umbra", LS.map_query(), request=request, open_url=opened.append)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "POST")
        self.assertIn("/search/Covens%20of%20Umbra", calls[0][1])
        self.assertEqual(url, "https://www.pathofexile.com/trade/search/Covens%20of%20Umbra/AbC123/live")
        self.assertEqual(opened, [url])


def W(*mods, amount=1.0):
    """A warrant listing with skills / supports [(id, text, kind)]."""
    return {"amount": amount, "currency": "chaos", "merc": list(mods), "account": "a"}


SK = ("mercenary.skill_1", "Kinetic Blast of Clustering", "skill")
CORE = ("mercenary.skill_2", "Flame Wall", "skill")
RET = ("mercenary.support_3", "Return (Tier 3)", "support")
MPR = ("mercenary.support_4", "Multiple Projectiles (Tier 1)", "support")


class Warrants(unittest.TestCase):
    def test_parse_warrant_listing(self):
        from shrimp import trade
        ent = {"id": "x", "listing": {"price": {"amount": 1, "currency": "chaos"}, "fee": 901, "account": {"name": "s"}},
               "item": {"properties": [{"name": "Build", "values": [["Kineticist", 0]]}],
                        "mercenarySkills": [{"hash": 7, "name": "Holy Sweep",
                                             "supports": [{"hash": 987, "name": "Faster Attacks", "tier": 2}]}]}}
        l = trade.parse_listing(ent)
        self.assertTrue(l["instant"])                        # fee, no whisper: instant buyout
        self.assertEqual(l["build"], "Kineticist")
        self.assertEqual(l["merc"], [("mercenary.skill_7", "Holy Sweep", "skill"),
                                     ("mercenary.support_987", "Faster Attacks (Tier 2)", "support")])
        ent["listing"].pop("fee")
        ent["listing"]["whisper"] = "@s hi"
        self.assertFalse(trade.parse_listing(ent)["instant"])

    def test_stars_go_to_what_the_dear_ones_have_more_often(self):
        dear = [W(CORE, SK, RET) for _ in range(8)] + [W(CORE, MPR) for _ in range(2)]
        cheap = [W(CORE, MPR) for _ in range(8)] + [W(CORE, SK) for _ in range(2)]
        rows = {r["id"]: r for r in LS.mod_stars(dear, cheap)}
        self.assertEqual(rows[RET[0]]["stars"], 3)           # 8/10 dear, 0/10 cheap
        self.assertGreaterEqual(rows[SK[0]]["stars"], 2)     # 8/10 against 2/10
        self.assertEqual(rows[CORE[0]]["stars"], 0)          # on every warrant: part of the build
        self.assertEqual(rows[MPR[0]]["stars"], 0)           # commoner on the cheap ones
        self.assertEqual(LS.mod_stars(dear, cheap)[0]["id"], RET[0])

    def test_scan_makes_two_capped_instant_searches(self):
        calls = []

        def sf(league, body, n):
            calls.append(body)
            dear = body["sort"] == {"price": "desc"}
            return {"total": 50, "listings": [W(CORE, RET, amount=150 if dear else 1)] * 3}
        e = {"type": "KB", "disc": "mercenary_warrant"}
        scan = LS.scan_warrant("Covens", e, search_fetch=sf)
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(c["query"]["status"] == {"option": "securable"} for c in calls))
        self.assertEqual(calls[1]["query"]["filters"]["trade_filters"]["filters"]["price"],
                         {"max": LS.SCAN_CAP_DIV, "option": "divine"})
        self.assertEqual((scan["n_dear"], scan["n_cheap"]), (3, 3))
        self.assertEqual(scan["dear_range"][0], (150, "chaos"))

    def test_warrant_query_requires_the_picked_mods(self):
        b = LS.warrant_query({"type": "KB", "disc": "mercenary_warrant"}, mods=[RET[0], SK[0]])
        self.assertEqual([f["id"] for f in b["query"]["stats"][0]["filters"]], [RET[0], SK[0]])

    def test_scan_cache_keeps_a_day(self):
        t = [1000.0]
        c = LS.ScanCache(os.path.join(tempfile.mkdtemp(), "s.json"), now=lambda: t[0])
        c.put("Covens", "KB", {"mods": []})
        self.assertEqual(LS.ScanCache(c.path, now=lambda: t[0]).get("Covens", "KB"), {"mods": []})
        t[0] += LS.SCAN_TTL + 1
        self.assertIsNone(c.get("Covens", "KB"))


class Jewels(unittest.TestCase):
    def test_bundled_jewel_mods_by_kind(self):
        allm, base, abyss, cluster = (LS.jewel_mods(k) for k in ("jewel", "jewel.base", "jewel.abyss", "jewel.cluster"))
        self.assertGreater(len(base), 40)
        self.assertGreater(len(abyss), 40)
        self.assertGreater(len(cluster), 40)
        self.assertEqual(len(allm), len({m["id"] for m in allm}))
        self.assertTrue(all(m["id"].startswith("explicit.") for m in allm))
        self.assertTrue(any("maximum Life" in m["text"] for m in abyss))
        self.assertTrue(any(m["text"].startswith("1 Added Passive Skill is") for m in cluster))


class SellerSearch(unittest.TestCase):
    def test_seller_query_narrows_to_one_account(self):
        body = {"query": {"status": {"option": "online"}, "filters": {"trade_filters": {"filters": {
            "collapse": {"option": "true"}}}}}, "sort": {"price": "asc"}}
        b = LS.seller_query(body, "seller#1234")
        tf = b["query"]["filters"]["trade_filters"]["filters"]
        self.assertEqual(tf, {"account": {"input": "seller#1234"}})
        self.assertEqual(b["query"]["status"], {"option": "securable"})
        self.assertIn("collapse", body["query"]["filters"]["trade_filters"]["filters"])      # a copy

    def test_plain_search_opens_without_live(self):
        class R:
            status_code = 200
            headers = {}
            text = '{"id": "Q1", "result": []}'

            def json(self):
                return json.loads(self.text)
        opened = []
        url = LS.open_live("Covens", LS.map_query(), request=lambda *a, **k: R(), open_url=opened.append, live=False)
        self.assertEqual(url, "https://www.pathofexile.com/trade/search/Covens/Q1")


class BuyButton(unittest.TestCase):
    def test_instant_listing_opens_that_sellers_listing(self):
        from shrimp.ui.tab_price import PriceTab

        class Btn:
            text = ""

            def configure(self, **kw):
                self.text = kw.get("text", self.text)

            def winfo_exists(self):
                return True

        class Fake:
            state = {"league": "Covens", "result": {"body": {"query": {"status": {"option": "online"}, "filters": {}},
                                                             "sort": {"price": "asc"}}}}

            class app:
                post = staticmethod(lambda fn, *a: fn(*a))
                status = staticmethod(lambda *a: None)

            def _engine(self):
                return None
        got = []
        orig = LS.open_live
        LS.open_live = lambda league, body, **kw: got.append((league, body, kw)) or "u"
        try:
            b = Btn()
            PriceTab._buy(Fake(), {"account": "seller#1", "instant": True}, b, run=lambda f: f())
        finally:
            LS.open_live = orig
        league, body, kw = got[0]
        self.assertEqual((league, kw), ("Covens", {"live": False}))
        self.assertEqual(body["query"]["filters"]["trade_filters"]["filters"]["account"], {"input": "seller#1"})
        self.assertEqual(b.text, "✓ opened")


class Tab(unittest.TestCase):
    def setUp(self):
        from shrimp.config import load_config
        from shrimp.ui.app import App
        from shrimp.ui.tab_live import LiveTab
        self.app = App(dict(load_config()))
        self.app.post = lambda fn, *a: fn(*a)

        class Eng:
            league = "Covens of Umbra"
            stat_idx = StatIndex(STATS)

            class item_idx:
                db = [{"text": "Mercenary Warrant (Cardinal)", "type": "Cardinal", "disc": "mercenary_warrant"},
                      {"text": "Mercenary Warrant", "type": "Mercenary Warrant", "disc": None}]
        self.app.engine = Eng()
        self.store = LS.Store(os.path.join(tempfile.mkdtemp(), "live.json"))
        self.tab = LiveTab(self.app, self.app.content, self.store)
        self.opened = []
        self.tab.open_saved = lambda eid, run=None: self.opened.append(eid)

    def test_plain_search_button(self):
        got = []
        orig = LS.open_live
        LS.open_live = lambda league, body, **kw: got.append(kw) or "u"
        try:
            self.tab.open_once(self.tab._map_body, run=lambda f: f())
        finally:
            LS.open_live = orig
        self.assertEqual(got, [{"live": False}])
        self.assertEqual(self.store.items, [])               # a plain search is not kept

    def test_regex_tab_tiers_reach_the_map_search(self):
        class RT:
            sel = mapregex.Selection({})
        RT.sel.tiers, RT.sel.specials = {6, 7}, {"blighted"}
        self.app.tabs["regex"] = RT()
        self.tab._vars["use_regex"] = __import__("tkinter").BooleanVar(value=True)
        self.tab._vars["use_regex"].get = lambda: True
        b = self.tab._map_body()
        mf = b["query"]["filters"]["map_filters"]["filters"]
        self.assertEqual(mf["map_tier"], {"min": 6, "max": 7})
        self.assertIn("map_blighted", mf)
        self.assertTrue(self.tab._map_what().startswith("T6-7"))
        self.tab._vars["use_regex"].get = lambda: False         # off: the tier boxes again
        mf = self.tab._map_body()["query"]["filters"]["map_filters"]["filters"]
        self.assertEqual(mf["map_tier"], {"min": 16, "max": 17})

    def test_warrant_mod_picking_and_scan(self):
        self.tab._scan_cache = LS.ScanCache(os.path.join(tempfile.mkdtemp(), "s.json"))
        self.tab.set_view("warrants")
        scan = {"mods": LS.mod_stars([W(CORE, RET)] * 5, [W(CORE)] * 5), "n_dear": 5, "n_cheap": 5,
                "dear_range": [], "cheap_range": [], "total": 10}
        orig = LS.scan_warrant
        LS.scan_warrant = lambda league, e: scan
        try:
            self.tab.scan_warrant(run=lambda f: f())
        finally:
            LS.scan_warrant = orig
        self.assertEqual(self.tab._scan_cache.get("Covens of Umbra", "Cardinal"), scan)
        self.tab._toggle_mod(RET[0], RET[1])
        body = self.tab._warrant_body()
        self.assertEqual([f["id"] for f in body["query"]["stats"][0]["filters"]], [RET[0]])
        self.assertIn("Return (Tier 3)", self.tab._warrant_what())
        self.tab._toggle_mod(RET[0], RET[1])
        self.assertEqual(self.tab._warrant_body()["query"]["stats"], [])

    def test_jewel_picker_adds_mods(self):
        self.tab.set_view("jewels")
        self.tab._vars["jkind"].set("Abyss jewel")
        life = next(m for m in LS.jewel_mods("jewel.abyss") if m["text"] == "+# to maximum Life")
        self.tab._jmods.append((life, __import__("tkinter").StringVar(value="40")))
        body = self.tab._jewel_body()
        self.assertEqual(body["query"]["filters"]["type_filters"]["filters"]["category"], {"option": "jewel.abyss"})
        self.assertEqual(body["query"]["stats"][0]["filters"][0], {"id": life["id"], "value": {"min": 40},
                                                                   "disabled": False})

    def test_map_view_builds_and_saves(self):
        self.tab._vars["tier_min"].set("17")
        self.tab._vars["tier_max"].set("17")
        self.tab._vars["map_bonus"].set("100")
        self.tab._vars["pseudo.pseudo_map_more_map_drops"].set("60")
        self.tab._vars["price"].set("5")
        body = self.tab._map_body()
        self.assertEqual(filt(body, "map_filters")["map_tier"], {"min": 17, "max": 17})
        self.assertEqual(filt(body, "trade_filters")["price"], {"max": 5})
        self.assertIn("more maps 60%+", self.tab._map_what())
        self.tab.open_new(self.tab._map_body, "maps", self.tab._map_what(), "")
        self.assertEqual(len(self.store.items), 1)
        self.assertEqual(self.opened, [self.store.items[0]["id"]])

    def test_delirium_row_and_map_kind(self):
        self.tab._vars["deli_min"].set("15")
        self.tab._vars["deli_max"].set("30")
        self.tab._vars["reward"].set("Currency")
        self.tab._vars["special"].set("Originator (T16.5)")
        body = self.tab._map_body()
        ids = {f["id"]: f["value"] for g in body["query"]["stats"] for f in g["filters"]}
        self.assertEqual(ids[LS.DELIRIOUS], {"min": 15, "max": 30})
        self.assertIn("explicit.delirium_reward_currency", ids)
        self.assertIn(LS.ORIGINATOR, ids)
        self.assertIn("delirious 15-30%", self.tab._map_what())

    def test_unknown_drop_stats_are_not_offered(self):
        self.assertIn("pseudo.pseudo_map_more_map_drops", self.tab._vars)
        self.assertNotIn("pseudo.pseudo_map_more_scarab_drops", self.tab._vars)   # not in this catalogue

    def test_warrants_view_lists_each_mercenary(self):
        self.tab.set_view("warrants")
        self.assertEqual(list(self.tab._warrant_map), ["Cardinal"])
        body = self.tab._warrant_body()
        self.assertEqual(body["query"]["type"]["option"], "Cardinal")

    def test_price_check_button_path(self):
        body = {"query": {"status": {"option": "available"}, "stats": [], "filters": {}}, "sort": {"price": "asc"}}
        e = self.tab.add_from_price_check("Havoc Nails", body, "category gloves", 6.8)
        self.assertEqual(e["kind"], "item")
        self.assertEqual(filt(e["body"], "trade_filters")["price"], {"max": 6.8})
        self.assertEqual(self.opened, [e["id"]])

    def test_saved_view_and_open_reports_errors(self):
        from shrimp.ui.tab_live import LiveTab
        e = self.store.add("maps", "x", LS.map_query())
        tab = LiveTab(self.app, self.app.content, self.store)
        tab.set_view("saved")
        said = []
        tab.say = lambda text, color=None: said.append(text)
        orig = LS.open_live
        LS.open_live = lambda league, body, **kw: (_ for _ in ()).throw(RuntimeError("rate limited"))
        try:
            tab.open_saved(e["id"], run=lambda f: f())
        finally:
            LS.open_live = orig
        self.assertTrue(any("rate limited" in s for s in said))


if __name__ == "__main__":
    unittest.main()
