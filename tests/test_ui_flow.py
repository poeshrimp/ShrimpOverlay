"""Whole-UI smoke test with a fake engine: tabs, icons, money columns, card fly-out, price card."""
import os, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import stub_tk
stub_tk.install()
import samples as S
from shrimp import itemtext, items, ninja as nj, trade
from shrimp.config import load_config
from shrimp.statmatch import StatIndex


class FakeIcons:
    """Pretends nothing is downloaded yet (None) and records what the UI asked for."""
    def __init__(self):
        self.asked = []

    def photo(self, url, size=28, on_ready=None, cover=False, lazy=False):
        self.asked.append((url, size))
        return None

    def failed(self, url):
        return False


class UIFlow(unittest.TestCase):
    def setUp(self):
        from shrimp.engine import Engine
        from shrimp.ui.app import App
        from shrimp.ui.tab_market import MarketTab
        from shrimp.ui.tab_misc import HistoryTab, SettingsTab
        from shrimp.ui.tab_price import PriceTab
        from shrimp.ui.tab_cards import DivCardTab
        from shrimp.ui.tab_trends import TrendsTab
        self.app = App(dict(load_config()))
        self.app.icons = FakeIcons()
        self.app.post = lambda fn, *a: fn(*a)
        from shrimp.ui.flyout import Flyout
        self.app.flyout = Flyout(self.app)
        self.eng = Engine({"hotkeys": {"check": "ctrl+d"}, "ninja_refresh_minutes": 60, "listings_fetch": 10}, self.app)
        self.app.engine = self.eng
        cur = nj.parse_stash_currency({"lines": [
            {"currencyTypeName": "Chaos Orb", "chaosEquivalent": 1},
            {"currencyTypeName": "Divine Orb", "chaosEquivalent": 210, "receiveSparkLine": {"data": [0, 1, 2, 3, 4, 5, 6], "totalChange": 6}},
            {"currencyTypeName": "Exalted Orb", "chaosEquivalent": 14}, {"currencyTypeName": "Stacked Deck", "chaosEquivalent": 3}],
            "currencyDetails": [{"name": "Chaos Orb", "icon": "https://web.poecdn.com/chaos.png"},
                                {"name": "Divine Orb", "icon": "https://web.poecdn.com/divine.png"}]})
        cards = nj.parse_exchange({"core": {"primary": "chaos"}, "items": [
            {"id": "doc", "name": "The Doctor", "image": "/gen/image/doc.png"}, {"id": "hum", "name": "Humility"}],
            "lines": [{"id": "doc", "primaryValue": 162000.0, "sparkline": {"data": [0, 3, 1, 4, 6, 8, 9], "totalChange": 9}},
                      {"id": "hum", "primaryValue": 12.0}]})
        n = self.eng.ninja
        n.league = "Covens"
        n.lists["Currency"], n.lists["DivinationCard"] = cur, cards
        n.updated_at = time.time()
        n._update_rates(cur)
        n._reindex()
        self.eng.drops = {"The Doctor": {"areas": ["Strand"], "stack": 8, "monsters": ["Atziri"], "text": "Drops from bosses", "min_level": 68, "max_level": None}}
        host = self.app.content
        self.tabs = {"price": PriceTab(self.app, host), "economy": MarketTab(self.app, host, "economy"),
                     "cards": DivCardTab(self.app, host), "trends": TrendsTab(self.app, host),
                     "history": HistoryTab(self.app, host), "settings": SettingsTab(self.app, host)}
        for k, t in self.tabs.items():
            self.app.add_tab(k, t)
        self.app.start()

    def test_listing_details_open_and_close_once_per_click(self):
        pt = self.tabs["price"]
        made, killed = [], []

        class Panel:
            def winfo_exists(self):
                return True

            def destroy(self):
                killed.append(self)

        def detail(parent, info, wanted):
            made.append(info)
            return Panel()
        pt._listing_detail = detail
        outer = pt._listing_row({"amount": 5, "currency": "chaos", "account": "A#1", "item": {"mods": []}})
        for _ in range(3):
            outer.toggle_detail()
        self.assertEqual((len(made), len(killed)), (2, 1))      # open, close, open: never two panels

    def test_a_failing_details_panel_stays_closed(self):
        pt = self.tabs["price"]
        calls = []

        def broken(*a):
            calls.append(1)
            raise ValueError("bad item")
        pt._listing_detail = broken
        outer = pt._listing_row({"amount": 5, "currency": "chaos", "account": "A#1", "item": {"mods": []}})
        outer.toggle_detail()
        outer.toggle_detail()
        self.assertEqual(len(calls), 2)                        # each click retries, nothing half-built is kept

    def test_listing_details_render_current_trade_format(self):
        from shrimp import trade
        import test_overlay_behaviour as B
        info = trade.item_details(B.FETCHED_NEW["item"])
        self.tabs["price"]._listing_detail(self.tabs["price"].results, info, frozenset())

    def test_economy_rows_have_icons_and_both_prices(self):
        t = self.tabs["economy"]
        t.rebuild()
        rows = {r["name"]: r for r in t.table.rows}
        d = rows["Divine Orb"]
        self.assertEqual(d["chaos_m"], ("210", "https://web.poecdn.com/chaos.png"))
        self.assertEqual(d["div_m"][0], "1.00")
        self.assertEqual(d["div_m"][1], "https://web.poecdn.com/divine.png")
        self.assertEqual(d["icon"], "https://web.poecdn.com/divine.png")
        t.table.redraw()                                           # draws icon + money cells without error
        self.assertIn(("https://web.poecdn.com/divine.png", 16), self.app.icons.asked)

    def test_card_prices_in_chaos_and_divine_with_comma_formatting(self):
        self.tabs["cards"].set_view("card")
        self.tabs["cards"].on_show()
        t = self.tabs["cards"].card_view
        doc = next(r for r in t.table.rows if r["name"] == "The Doctor")
        self.assertEqual(doc["chaos_m"][0], "162,000")
        self.assertEqual(doc["div_m"][0], "771")                    # 162000 / 210
        self.assertEqual(doc["icon"], "https://web.poecdn.com/gen/image/doc.png")

    def test_selecting_a_card_slides_the_panel_out_and_arrow_collapses_it(self):
        self.tabs["cards"].set_view("card")
        self.tabs["cards"].on_show()
        t = self.tabs["cards"].card_view
        t._selected(0, t.table.rows[0])
        fl = self.app.flyout
        self.assertEqual(fl.card["name"], "The Doctor")
        self.assertEqual(fl.target, 1.0)
        self.assertEqual(fl.card["art_url"], "https://web.poecdn.com/image/divination-card/TheDoctor.png")
        self.assertEqual(fl.card["areas"], ["Strand"])
        for _ in range(40):
            fl._step()
        self.assertEqual(fl.progress, 1.0)
        fl.collapse()                                               # the arrow
        for _ in range(60):
            fl._step()
        self.assertEqual((fl.progress, fl.collapsed), (0.0, True))
        fl.show_card("Humility")                                    # hover while collapsed: stays closed
        self.assertEqual(fl.target, 0.0)
        fl.show_card("Humility", pin=True)                          # selecting re-opens it
        self.assertEqual(fl.target, 1.0)

    def test_price_tab_shows_preview_and_currency_icons(self):
        eng = self.eng
        eng.stat_idx = StatIndex([{"id": "explicit.life", "text": "+# to maximum Life", "group": "Explicit"}])
        eng.item_idx = items.ItemIndex([{"text": "The Doctor", "name": "The Doctor", "type": "Divination Card", "unique": False, "category": "cards", "disc": None}])
        p = itemtext.parse(S.CARD)
        item, how = eng.item_idx.resolve(p)
        st = eng.build_state(p, item, how)
        eng.state = st
        pt = self.tabs["price"]
        pt.show_item(st)
        hit = eng.ninja.lookup_item({**item, "category": "cards"}, st["ctx"])
        st["ninja"], st["icon_url"] = hit, hit["icon"]
        st["art_url"] = "https://web.poecdn.com/image/divination-card/TheDoctor.png"
        pt.show_ninja(st)
        res = {"listings": [{"amount": a, "currency": "chaos", "account": "x", "whisper": "@x hi", "status": "online",
                             "indexed": "2026-11-17T10:00:00Z", "stock": 5, "icon": None} for a in (160000, 162000, 165000)],
               "total": 9, "url": "http://x", "stage": "bulk exchange", "div_rate": 210.0, "icon": None}
        res["valuation"] = trade.valuation(res["listings"], {"chaos": 1, "divine": 210.0})
        pt.show_results(st, res)
        asked = {u for u, _ in self.app.icons.asked}
        self.assertIn("https://web.poecdn.com/image/divination-card/TheDoctor.png", asked)   # card art preview
        self.assertIn("https://web.poecdn.com/chaos.png", asked)
        self.assertIn("https://web.poecdn.com/divine.png", asked)

    def _currency_state(self, stack):
        eng = self.eng
        eng.item_idx = items.ItemIndex([{"text": "Divine Orb", "name": "", "type": "Divine Orb", "unique": False,
                                         "category": "currency", "disc": None}])
        text = f"Item Class: Stackable Currency\nRarity: Currency\nDivine Orb\n--------\nStack Size: {stack}/10\n"
        p = itemtext.parse(text)
        item, how = eng.item_idx.resolve(p)
        st = eng.build_state(p, item, how)
        eng.state = st
        return st

    def test_stack_of_divines_is_priced_in_divines_and_chaos(self):
        st = self._currency_state(10)
        pt = self.tabs["price"]
        pt.show_item(st)
        listings = [{"amount": 210, "currency": "chaos", "account": "x", "whisper": "", "status": "online",
                     "indexed": "", "stock": 5, "icon": None}] * 3
        res = {"listings": listings, "total": 3, "url": "u", "stage": "bulk exchange", "div_rate": 210.0, "icon": None,
               "confidence": "low"}
        res["valuation"] = trade.valuation(listings, {"chaos": 1, "divine": 210.0})
        pt.show_results(st, res)
        big = [p[0] for p in pt.price_big._parts]
        alt = [p[0] for p in pt.price_alt._parts]
        self.assertIn("10.0", big)                                    # 10 divines ...
        self.assertTrue(any("2,100" in a for a in alt))               # ... and what that is in chaos (10 x 210)
        self.assertIn("\u00d710 at 1.00 div each", pt.price_sub.cget("text"))
        st1 = self._currency_state(1)                                 # a single orb is not multiplied
        pt.show_item(st1)
        pt.show_results(st1, res)
        self.assertIn("1.00", [p[0] for p in pt.price_big._parts])

    def test_why_line_and_price_tags_copy_the_stash_note(self):
        import tkinter as tk
        st = self._currency_state(10)
        pt = self.tabs["price"]
        pt.show_item(st)
        self.assertEqual(pt.why_line.cget("text"), "")                       # nothing while it searches
        listings = [{"amount": a, "currency": "chaos", "account": str(i), "whisper": "", "status": "online",
                     "indexed": "", "stock": None, "icon": None} for i, a in enumerate([1, 10, 11, 12, 12, 13, 14, 15])]
        res = {"listings": listings, "total": 40, "url": "u", "stage": "exact", "div_rate": 210.0, "icon": None,
               "confidence": "high"}
        res["valuation"] = trade.valuation(listings, {"chaos": 1, "divine": 210.0})
        binds, clip, said = {}, [], []
        tk.Label.bind = lambda w, ev, fn, *a: binds.setdefault((w.opts.get("text"), ev), fn)
        pt.app.root.clipboard_append = clip.append
        real_status = pt.app.status
        pt.app.status = lambda text, level="": said.append(text)
        try:
            pt.show_results(st, res)
            why = pt.why_line.cget("text")
            self.assertIn("middle of the 5 cheapest listings that look real (8 of 40 listed read)", why)
            self.assertIn("1 listing far under the rest", why)
            fair = [k for k in binds if k[0] and k[0].startswith("⧉ Fair")]
            self.assertEqual(fair[0][0], "⧉ Fair  ~price 120 chaos")          # the stack of 10 priced whole
            binds[fair[0]](None)
            self.assertEqual(clip, ["~price 120 chaos"])
            self.assertIn("premium stash tab", said[-1])
            pt.show_item(st)                                                  # the next item starts empty again
            self.assertEqual(pt.why_line.cget("text"), "")
        finally:
            del tk.Label.bind
            pt.app.status = real_status

    def test_instant_buyout_option_is_kept_for_the_next_checks(self):
        st = self._currency_state(1)
        st["instant"] = True
        pt = self.tabs["price"]
        pt.show_item(st)
        searched = []
        pt._changed = lambda: searched.append(st["instant"])
        pt._set_instant(st, False)
        self.assertEqual((st["instant"], self.app.cfg["instant_only"], searched), (False, False, [False]))
        res = {"listings": [], "total": 0, "url": "u", "stage": "exact", "valuation": None, "div_rate": 210.0,
               "icon": None, "confidence": "none", "scope": "base", "n_filters": 0, "instant": True}
        pt._set_instant(st, True)
        pt.show_results(st, res)
        self.assertIn("turn off 'Instant buyout'", pt.price_sub.cget("text"))
        self.assertIn("instant buyouts only", pt._scope_text(st, res))

    def test_a_replaced_check_never_overwrites_the_newer_item(self):
        old, new = self._currency_state(1), self._currency_state(2)
        pt = self.tabs["price"]
        self.eng.state = new
        self.app.price_show_item(new)
        shown = []
        real = pt.show_results
        pt.show_results = lambda st, res: shown.append(st)
        try:
            res = {"listings": [], "total": 0, "url": "u", "stage": "exact", "valuation": None, "div_rate": 1.0,
                   "icon": None, "confidence": "none"}
            self.app.price_show_results(old, res)          # the slow first check finishes late
            self.app.price_search_error(old, "rate limited")
            self.assertEqual(shown, [])
            self.app.price_show_results(new, res)
            self.assertEqual(shown, [new])
        finally:
            pt.show_results = real

    def test_an_emptied_box_gives_its_height_back(self):
        """Tk keeps a frame at its old size when its last child goes: the last unique's Vaal box left a gap."""
        import tkinter as tk
        from shrimp.ui import tab_price
        gone = []

        class Box(tk.Frame):
            def winfo_children(self):
                return [type("Kid", (), {"destroy": lambda s: gone.append(1)})()]
        box = Box()
        tab_price.PriceTab._clear(box)
        self.assertEqual((gone, box.opts.get("height")), ([1], 1))

    def test_no_listings_says_so_and_offers_explicit_choices(self):
        st = self._currency_state(1)
        pt = self.tabs["price"]
        pt.show_item(st)
        res = {"listings": [], "total": 0, "url": "u", "stage": "exact", "valuation": None, "div_rate": 210.0,
               "icon": None, "confidence": "none", "scope": "base", "n_filters": 0}
        pt.show_results(st, res)
        self.assertEqual([p[0] for p in pt.price_big._parts], ["no matches"])
        self.assertIn("Searched: base type", pt.note.cget("text"))
        calls = []
        pt.search = lambda: calls.append(1)
        for r in st["rows"]:
            r["enabled"] = True
        pt._base_only()
        self.assertEqual(calls, [1])
        self.assertTrue(all(not r["enabled"] for r in st["rows"]))          # only when the user asks for it

    def test_update_notice_and_settings_panel_follow_the_updater(self):
        from shrimp import updater as U
        up = U.Updater(self.app.cfg, version="2.3.0")
        self.app.updater = up
        self.app.update_changed()
        self.assertFalse(self.app._update_shown)                                  # nothing to show yet
        up.info = U.UpdateInfo("2.4.0", "v2.4.0", "https://github.com/x/y/releases/download/v2.4.0/ShrimpOverlay-Setup-2.4.0.exe",
                               "0" * 64, 1, "What is new", "page")
        up.status, up.message = "available", "Version 2.4.0 is available"
        self.app.update_changed()
        self.assertTrue(self.app._update_shown)
        self.assertIn("2.4.0", self.app.update_label.cget("text"))
        st = self.tabs["settings"]
        self.assertEqual(st.upd_btn.cget("text"), "Install 2.4.0")
        up.status = "uptodate"
        self.app.update_changed()
        self.assertFalse(self.app._update_shown)
        self.assertEqual(st.upd_btn.cget("text"), "Check now")
        asked = []
        up.check_async = lambda manual=False: asked.append(manual)
        st._upd_button()
        self.assertEqual(asked, [True])

    def test_card_rows_fall_back_to_the_card_inventory_icon(self):
        from shrimp import icons
        self.tabs["cards"].set_view("card")
        self.tabs["cards"].on_show()
        cards = self.tabs["cards"].card_view
        humility = next(r for r in cards.table.rows if r["name"] == "Humility")
        self.assertFalse(humility["icon"])                                        # the feed had none ...
        self.assertEqual(humility["icon_fallback"], icons.card_icon())            # ... so the card icon is used
        cards.table.redraw()
        self.assertIn((icons.card_icon(), cards.table.row_h - 8), self.app.icons.asked)

    def test_empty_threads_category_is_hidden_from_the_economy_list(self):
        eco = self.tabs["economy"]
        self.assertIn("Thread", eco._types())                                     # not known to be empty yet
        self.eng.ninja.empty["Thread"] = time.time()
        self.assertNotIn("Thread", eco._types())
        self.assertNotIn("Scarabs", eco._type_labels())
        eco.type = "Thread"                                                       # selected while empty: kept, with a message
        eco.rebuild()
        self.assertIn("no Threads prices", eco.updated.cget("text"))

    def test_history_rows_use_rarity_colours_and_detail_panel_opens(self):
        eng = self.eng
        now = time.time()
        eng.history[:] = [
            {"ts": now, "name": "Headhunter", "rarity": "unique", "chaos": 9000.0, "series": None, "icon": None, "kind": "trend",
             "url": "http://x", "detail": {"name": "Headhunter", "base_line": "Leather Belt", "rarity": "unique", "raw": "Rarity: Unique",
                                           "mods": [{"text": "+55 to maximum Life", "kind": "explicit", "tier": None},
                                                    {"text": "Fractured thing", "kind": "fractured"}],
                                           "listings": [{"amount": 9000, "currency": "chaos", "account": "a"}], "props": [["Item Level", "80"]],
                                           "flags": ["corrupted"], "floor": 8800, "total": 5}},
            {"ts": now - 50, "name": "The Doctor", "rarity": "card", "chaos": 162000.0, "series": [1, 2, 3], "icon": None, "kind": "trend"},
            {"ts": now - 90, "name": "Old Entry", "rarity": "rare", "chaos": None, "series": None, "icon": None, "kind": "spread"}]
        h = self.tabs["history"]
        h.data_updated()
        rows = h.table.rows
        from shrimp.ui import theme as T
        self.assertEqual(rows[0]["rcol"], T.RARITY["unique"])
        self.assertEqual(rows[2]["rcol"], T.RARITY["rare"])
        self.assertTrue(rows[1]["icon_fallback"])                                 # cards get the card icon
        self.assertIsNone(rows[0]["icon_fallback"])
        for i in range(3):                                                        # new-style, card and old entries all open
            h._pick(i, rows[i])
            h.table.redraw()

    def test_your_trades_view_lists_the_chat_log_trades_with_totals(self):
        import tempfile
        from shrimp import historydb
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            db = historydb.HistoryDB(os.path.join(d, "h.sqlite"))
            self.eng._search_db = db
            self.addCleanup(db.close)
            now = time.time()
            db.add_trade({"t": now - 60, "way": "sold", "item": "Headhunter Leather Belt", "count": None, "amount": 2,
                          "currency": "divine", "league": "Covens", "unsure": False})
            db.add_trade({"t": now - 30, "way": "bought", "item": "Clear Oil", "count": 10, "amount": 3,
                          "currency": "Chaos Orb", "league": "Covens", "unsure": True})
            db.add_trade({"t": now - 20, "way": "sold", "item": "Elsewhere", "count": None, "amount": 1,
                          "currency": "chaos", "league": "Standard", "unsure": False})
            h = self.tabs["history"]
            h.set_view("trades")
            rows = h.trades_view.table.rows
            self.assertEqual([r["name"] for r in rows], ["10 × Clear Oil", "Headhunter Leather Belt"])   # this league
            self.assertEqual([r["way"] for r in rows], ["bought ?", "sold"])
            self.assertEqual(rows[1]["price"], ("2", "https://web.poecdn.com/divine.png"))
            self.assertIn("Sold 1 for 2.00 div", h.trades_view.summary.cget("text"))
            self.assertIn("bought 1 for 3.00c", h.trades_view.summary.cget("text"))
            self.assertIn("Only whisper trades are here", h.trades_view.note.cget("text"))   # merchant-tab sales are not
            h.set_view("checks")
            self.assertEqual(h.view, "checks")

    def test_last_items_rows_go_off_screen_now_and_are_destroyed_later(self):
        log = []

        class Kid:
            def __init__(self, n, mgr):
                self.n, self.mgr = n, mgr

            def winfo_manager(self):
                return self.mgr

            def pack_forget(self):
                log.append(("forget", self.n))
            grid_forget = place_forget = pack_forget

            def destroy(self):
                log.append(("destroy", self.n))

        class Box:
            kids = [Kid(1, "pack"), Kid(2, "grid"), Kid(3, "")]

            def winfo_children(self):
                return self.kids
        pt = self.tabs["price"]
        pt.__dict__.pop("_trash_job", None)
        pt._discard(Box())
        self.assertEqual(log, [("forget", 1), ("forget", 2)])         # off screen at once, nothing destroyed yet
        self.assertTrue(all(k._discarded for k in Box.kids))
        pt._empty_trash()
        self.assertEqual([x for x in log if x[0] == "destroy"], [("destroy", 1), ("destroy", 2), ("destroy", 3)])
        self.assertEqual(pt._trash, [])

    def test_recheck_button_hands_the_text_to_the_engine(self):
        sent = []
        self.eng.recheck = sent.append
        self.tabs["history"]._recheck("Rarity: Rare\nX\n")
        self.assertEqual(sent, ["Rarity: Rare\nX\n"])

    def test_price_tab_idle_hint_follows_the_hotkey(self):
        pt = self.tabs["price"]
        self.assertEqual(pt._hotkey(), "ctrl+d")
        self.app.cfg["hotkeys"]["check"] = "ctrl+q"
        pt.refresh_hint()
        self.assertEqual(pt._hotkey(), "ctrl+q")

    def test_every_tab_renders_and_settings_has_no_ocr(self):
        for k in ("price", "economy", "cards", "history", "settings"):
            self.app.show_tab(k)
        s = self.tabs["settings"]
        self.assertIn("check_locked", s.hk)
        report = s.report()
        self.assertNotIn("OCR", report)
        self.app.engine.last_text = S.UNIQUE
        s.show_clipboard()

    def _explorer_model(self):
        from shrimp import divcards
        maps = [{"name": "Burial Chambers Map", "type": "map", "ids": ["MapWorldsBurialChambers"], "levels": [75, 83],
                 "rating": {"layout": 7, "density": 6, "boss": 5}}]
        cards = [{"name": "The Doctor", "weight": 12, "stack": 8, "reward": "Headhunter",
                  "drop": {"areas": ["MapWorldsBurialChambers"]}},
                 {"name": "Humility", "weight": 2500, "stack": 9, "drop": {"areas": ["MapWorldsBurialChambers"]}}]
        return divcards.build(cards, maps, {"droppool_weight": 8_000_000})

    def test_div_card_explorer_ranks_maps_and_opens_cards(self):
        t = self.tabs["cards"]
        self.eng.divcards = self._explorer_model()
        self.eng.load_divcards_async = lambda force=False: None
        self.eng.load_drops_async = lambda force=False: None
        t.set_view("map")
        t.on_show()
        m = t.result["maps"][0]
        self.assertEqual((m["name"], [c["name"] for c in m["card_rows"]]), ("Burial Chambers", ["The Doctor", "Humility"]))
        self.assertAlmostEqual(m["ev"], 162000 * 12 / 8e6 * 1000 + 12 * 2500 / 8e6 * 1000)
        t._open_card("The Doctor")
        self.assertEqual(self.app.flyout.card["name"], "The Doctor")
        doctor = m["card_rows"][0]
        t._toggle_flag(doctor)                                   # take the chase card out by hand
        self.assertEqual(self.app.cfg["card_flags"], {doctor["key"]: "out"})
        self.assertAlmostEqual(t.result["maps"][0]["ev"], 12 * 2500 / 8e6 * 1000)
        t._toggle_flag(t.result["maps"][0]["card_rows"][0])      # and back in
        self.assertEqual(self.app.cfg["card_flags"], {})

    def test_explorer_search_matches_maps_and_cards(self):
        t = self.tabs["cards"]
        self.eng.divcards = self._explorer_model()
        t.set_view("map")
        t.result = __import__("shrimp.divcards", fromlist=["x"]).explore(self.eng.divcards, t._prices())
        t.query = "doctor"
        self.assertEqual([m["name"] for m in t._visible_maps()], ["Burial Chambers"])
        t.query = "strand"
        self.assertEqual(t._visible_maps(), [])

    def test_by_card_view_says_where_a_card_drops(self):
        t = self.tabs["cards"]
        self.eng.divcards = self._explorer_model()
        self.assertEqual(t._card_drop_info("The Doctor"), ["drops in Burial Chambers", "weight 12 (reference)"])
        self.assertEqual(t._card_drop_info("Unknown Card"), [])

    def test_card_chips_look_like_the_loot_filter_or_tier_by_price(self):
        from shrimp import lootfilter
        t = self.tabs["cards"]
        self.eng.divcards = self._explorer_model()
        self.eng.lootfilter = (lootfilter.parse(
            'Show # $tier->t1' + chr(10) + ' Class == "Divination Cards"' + chr(10) + ' BaseType == "The Doctor"'
            + chr(10) + ' SetTextColor 0 0 255' + chr(10) + ' SetBackgroundColor 255 255 255' + chr(10)), "test filter")
        t.set_view("map")
        t.rebuild()
        doc = t.card_style("The Doctor", 162000)
        self.assertEqual((doc["tier"], doc["bg"], doc["text"]), ("t1", (255, 255, 255), (0, 0, 255)))
        hum = t.card_style("Humility", 12)                     # not in the filter: tier by price
        self.assertTrue(hum["by_price"])
        self.assertEqual(hum["tier"], "t3")
        self.assertIn("test filter", t.look_note.cget("text"))
        self.eng.lootfilter = None                             # filter gone: styles rebuilt by price
        t.rebuild()
        self.assertTrue(t.card_style("The Doctor", 162000)["by_price"])

    def test_card_art_falls_back_to_the_wiki_copy_when_the_cdn_has_none(self):
        from shrimp import divcards
        t = self.tabs["cards"]
        self.eng.divcards = divcards.build(
            [{"name": "Brother's Gift", "weight": 1, "art": "https://www.poewiki.net/images/4/4e/Brothers_Gift_card_art.png",
              "drop": {"areas": []}}], [], {"droppool_weight": 1})
        cdn = t.art_url("Brother's Gift")
        self.assertIn("web.poecdn.com/image/divination-card/BrothersGift.png", cdn)
        self.app.icons.failed = lambda url: url == cdn
        self.assertEqual(t.art_url("Brother's Gift"), "https://www.poewiki.net/images/4/4e/Brothers_Gift_card_art.png")

    def test_card_panel_never_covers_the_main_window_while_sliding(self):
        fl = self.app.flyout
        mx, mw = 500, 600
        for side in ("left", "right"):
            for i in range(11):
                x, vis, off = fl.frame_for(i / 10, mx, mw, side)
                if side == "left":
                    self.assertLessEqual(x + vis, mx)                        # ends at the overlay's left edge
                    self.assertEqual(off + fl.W, vis)                        # the panel's inner edge stays visible
                else:
                    self.assertGreaterEqual(x, mx + mw)
            self.assertEqual(fl.frame_for(1.0, mx, mw, side)[1], fl.W)       # fully open = full width

    def test_reopening_the_explorer_does_not_redraw_an_unchanged_list(self):
        t = self.tabs["cards"]
        self.eng.divcards = self._explorer_model()
        self.eng.load_divcards_async = self.eng.load_drops_async = lambda force=False: None
        t.set_view("map")
        draws = []
        orig = t._draw_maps
        t._draw_maps = lambda: draws.append(1) or orig()
        t.on_show()
        t.on_show()
        t.data_updated()
        self.assertEqual(len(draws), 1)
        t.query = "doctor"                                       # a real change draws again
        t.rebuild()
        self.assertEqual(len(draws), 2)

    def _rare_state(self):
        eng = self.eng
        eng.stat_idx = StatIndex([{"id": "explicit.life", "text": "+# to maximum Life", "group": "Explicit"},
                                  {"id": "explicit.dex", "text": "+# to Dexterity", "group": "Explicit"}])
        eng.item_idx = items.ItemIndex([{"text": "Apothecary's Gloves", "type": "Apothecary's Gloves", "unique": False,
                                         "category": "armour", "disc": None}])
        p = itemtext.parse(S.RARE_GLOVES_ADV)
        st = eng.build_state(p, *eng.item_idx.resolve(p))
        eng.state = st
        return st

    def test_clicking_the_name_switches_exact_base(self):
        pt = self.tabs["price"]
        st = self._rare_state()
        st["trade_category"] = "armour.gloves"
        pt.show_item(st)
        self.assertIn("click the name to search this base only", pt.base_tip.cget("text"))
        searched = []
        pt._changed = lambda: searched.append(1)
        pt._toggle_base()
        self.assertTrue(st["exact_base"])
        self.assertIn("this base only", pt.base_tip.cget("text"))
        pt._toggle_base()
        self.assertFalse(st["exact_base"])
        self.assertEqual(len(searched), 2)
        pt._show_idle() if hasattr(pt, "_show_idle") else None
        pt._toggle_base()                                       # the idle card's title is not an item
        self.assertEqual(len(searched), 2)

    def test_listings_slide_out_beside_the_window(self):
        app, pt = self.app, self.tabs["price"]
        self.assertIs(pt.side, app.market)
        w = pt.results
        while w is not None and w is not app.market.inner:
            w = w.master
        self.assertIs(w, app.market.inner)                   # the listings are built in the panel
        app.show_tab("price")
        pt.show_item(self._rare_state())
        self.assertEqual(app.market.target, 1.0)
        app.show_tab("economy")                              # other tabs: the panel goes away
        self.assertEqual(app.market.target, 0.0)
        app.show_tab("price")                                # and comes back with the price check
        self.assertEqual(app.market.target, 1.0)
        app.hide()                                           # hidden with the window, out again when it opens
        self.assertEqual((app.market.progress, app.market.target), (0.0, 1.0))
        app.wake_manual()
        for _ in range(60):
            app.market._step()
        self.assertEqual(app.market.progress, 1.0)
        self.assertEqual(len(app.market.rect()), 4)          # counts as part of the window for the close rule

    def test_only_one_slider_open_at_a_time(self):
        pt = self.tabs["price"]

        class Row:
            def __init__(self):
                self.packed = False

            def pack(self, **kw):
                self.packed = True

            def pack_forget(self):
                self.packed = False

            def winfo_ismapped(self):
                return self.packed
        a, b = Row(), Row()
        pt._open_slider = None
        pt._reveal_slider(a)
        pt._reveal_slider(b)
        self.assertEqual((a.packed, b.packed), (False, True))
        pt._toggle_slider(b)                                 # click the open one again: closed
        self.assertFalse(b.packed)
        self.app.cfg["compact_filters"] = False              # Settings: every ticked row keeps its slider
        try:
            pt._reveal_slider(a)
            pt._reveal_slider(b)
            self.assertEqual((a.packed, b.packed), (True, True))
        finally:
            self.app.cfg["compact_filters"] = True

    def test_preset_buttons_set_every_minimum_and_search(self):
        pt = self.tabs["price"]
        st = self._rare_state()
        pt.show_item(st)
        searched = []
        pt.search = lambda: searched.append(1)
        pt.apply_preset("exact", 0.0)
        valued = [r for r in st["rows"] if r.get("value") is not None and r["kind"] in ("stat", "pseudo", "equip")]
        self.assertTrue(valued)
        self.assertTrue(all(r["min"] == r["value"] for r in valued if r["value"] >= 0))
        self.assertEqual((pt.preset, pt.preset_chips["exact"].on, pt.preset_chips["30"].on), ("exact", True, False))
        pt.apply_preset("30", 0.30)
        self.assertTrue(all(r["min"] <= r["value"] * 0.7 + 1 for r in valued if r["value"] > 0))
        self.assertEqual(searched, [1, 1])
        pt.show_item(st)                                     # a new check starts from the smart defaults again
        self.assertIsNone(pt.preset)

    def test_div_card_chips_wrap_to_the_list_width(self):
        t = self.tabs["cards"]
        t.list.cv.winfo_width = lambda: 300
        parent = __import__("tkinter").Frame(None)
        lines = []
        orig = t._card_chip
        t._card_chip = lambda line, r, div: (lines.append(line), orig(line, r, div))[1]
        try:
            t._flow(parent, [{"name": "The Doctor", "chaos": 1}, {"name": "Rain of Chaos", "chaos": 1},
                             {"name": "The Nurse", "chaos": 1}], 200)
        finally:
            t._card_chip = orig
        self.assertEqual(t._laid_width, 300)
        self.assertGreaterEqual(len(set(map(id, lines))), 2)     # no longer laid out for 560 px

    def test_tabs_stay_laid_out_and_a_hidden_one_does_not_refresh(self):
        app = self.app
        app.show_tab("economy")
        app.show_tab("trends")
        eco, trends = self.tabs["economy"], self.tabs["trends"]
        self.assertTrue(eco.__dict__.get("_hidden_tab"))
        self.assertFalse(trends.__dict__.get("_hidden_tab"))
        self.assertTrue(eco.__dict__.get("_stacked"))
        calls = []
        eco.rebuild = lambda: calls.append("eco")
        trends.rebuild = lambda: calls.append("trends")
        eco.data_updated()                                   # poe.ninja refreshed while Economy is underneath
        trends.data_updated()
        self.assertEqual(calls, ["trends"])
        app.show_tab("economy")                              # shown again: rebuilt then, with the new data
        self.assertEqual(calls, ["trends", "eco"])

    def test_other_tabs_are_laid_out_after_start(self):
        app = self.app
        for _ in range(len(app.tabs)):
            app._prewarm([k for k in app.tabs if k != app.current_tab])
        for k, t in app.tabs.items():
            self.assertTrue(t.__dict__.get("_stacked"), k)
            if k != app.current_tab:
                self.assertTrue(t.__dict__.get("_hidden_tab"), k)

    def test_card_art_arrives_in_its_slot_without_redrawing_the_list(self):
        import tkinter as tk
        t = self.tabs["cards"]
        self.eng.divcards = self._explorer_model()
        waiting, ph = [], object()
        icons = self.app.icons
        orig_photo = icons.photo
        icons.photo = lambda url, size=28, on_ready=None, cover=False, lazy=False: waiting.append(on_ready)
        try:
            slot = tk.Frame(None)
            draws = []
            t._draw_maps = lambda: draws.append(1)
            t._art = []
            t._fill_art(slot, "The Doctor")
            self.assertEqual((len(waiting), t._art), (1, []))
            icons.photo = lambda url, size=28, on_ready=None, cover=False, lazy=False: ph
            waiting[0]()                                         # the picture downloaded
            self.assertEqual((t._art, draws), ([ph], []))
        finally:
            icons.photo = orig_photo

    def test_trends_tab_lists_movers_and_mechanics(self):
        t = self.tabs["trends"]
        t._load_missing = lambda force=False: None
        n = self.eng.ninja
        n.lists["Currency"] = n.lists["Currency"] + [
            {**n.lists["Currency"][1], "name": "Vivid Crystallised Lifeforce", "chaos": 8.0, "listings": 500,
             "series": [4, 4, 5, 5, 6, 6, 8]}]
        t._set_view("movers")
        t._set_period("24h")
        names = [r["name"] for r in t.table.rows]
        self.assertIn("Vivid Crystallised Lifeforce", names)
        t._selected(0, t.table.rows[0])
        self.assertIn("24h", t.info.cget("text"))
        t._set_view("mechanics")
        mech = {r["name"]: r for r in t.table.rows}
        self.assertIn("Harvest", mech)
        t._selected(0, mech["Harvest"])
        self.assertIn("priced drop", t.info.cget("text"))
        self.assertIn("not how many you get per hour", t.note.cget("text"))

    def test_card_list_uses_the_inventory_icon_and_the_drop_datas_stack_size(self):
        from shrimp import icons
        self.eng.divcards = self._explorer_model()
        t = self.tabs["cards"]
        t.set_view("card")
        t.card_view.rebuild()
        doc = next(r for r in t.card_view.table.rows if r["name"] == "The Doctor")
        self.assertEqual(doc["stack"], "8")
        self.assertEqual(doc["icon_fallback"], icons.card_icon())
        self.assertTrue(icons.card_icon().endswith("/Divination/InventoryIcon.png"))

    def test_filter_chip_and_tier_menu(self):
        import tkinter as tk
        from shrimp import lootfilter
        from shrimp.ui.filtermenu import FilterChip, card_ctx, ctx_from_state, open_menu
        nl = chr(10)
        text = nl.join(['Show # $type->divination $tier->t1', ' Class == "Divination Cards"', ' BaseType == "The Doctor"',
                        ' SetTextColor 0 0 255', ' SetBackgroundColor 255 255 255', '',
                        'Hide # $type->divination $tier->t5', ' Class == "Divination Cards"', ' BaseType == "Humility"',
                        ' SetTextColor 39 141 192', ' SetBackgroundColor 20 20 0', ''])
        self.eng.lootfilter = (lootfilter.parse(text), "NeverSink filter (FilterBlade's default tiers)")
        self.assertIsNone(self.eng.filter_options(card_ctx("The Doctor")))          # NeverSink's copy: read only
        open_menu(self.app, tk.Label(None), card_ctx("The Doctor"))                 # explains instead of failing
        self.eng.lootfilter = (lootfilter.parse(text), "your filter: Test")
        info = self.eng.filter_options(card_ctx("Humility"))
        self.assertEqual((info["tier"], info["hidden"]), ("t5", True))
        self.assertEqual([o["tier"] for o in info["options"]], ["t1", "t5"])
        open_menu(self.app, tk.Label(None), card_ctx("Humility"))
        chip = FilterChip(tk.Frame(None), self.app)
        self.assertTrue(chip.show_for(card_ctx("The Doctor")))
        self.assertEqual((chip.cget("text"), chip.cget("bg"), chip.cget("fg")), ("FILTER T1 ▾", "#ffffff", "#0000ff"))
        chip.show_for(card_ctx("Humility"))
        self.assertTrue(chip.cget("text").startswith("HIDDEN T5"))
        state = {"parsed": {"item_class": "Belts", "rarity": "Unique", "base": "Studded Belt", "item_level": 84,
                            "stack": None, "links": 0}, "item": {"type": "Studded Belt"}, "corrupted": True}
        ctx = ctx_from_state(state)
        self.assertEqual((ctx["class"], ctx["base"], ctx["rarity"], ctx["ilvl"], ctx["corrupted"]),
                         ("Belts", "Studded Belt", "Unique", 84, True))

    def test_items_tab_views_and_corruption_scan(self):
        from shrimp import watch as W
        from shrimp.ui.tab_items import ItemsTab

        def rec(name, mean, group="belts", **kw):
            return W.norm({"id": abs(hash(name)) % 99999, "name": name, "group": group, "mean": mean,
                           "history": [mean] * 7, "implicits": kw.get("implicits"), "influences": kw.get("infl", ""),
                           "itemLevel": kw.get("ilvl", 0), "activeListingCount": 20}, kw.get("cat", "accessory"))
        def no_net(url):
            raise AssertionError("tests must not touch the network")
        self.eng.watch = W.WatchStore(fetch=no_net)
        self.eng.watch.data = {"accessory": [rec("Headhunter", 60000, implicits=["+(25-40) to maximum Life"]),
                                             rec("Foulborn Headhunter (Minimap Icons)", 150000)],
                               "weapon": [], "armour": [], "jewel": [], "flask": [],
                               "bases": [rec("Stygian Vise", 900, infl="elder,shaper", ilvl=86, cat="bases")],
                               "vestigial": [{"template": "# to Level of Socketed Gems",
                                              "items": [{"name": "Dear", "mean": 900}]}]}
        t = ItemsTab(self.app, self.app.content)
        scans = []
        self.eng.scan_corruptions = lambda name, imps, done, force=False, **k: scans.append((name, imps, done, k))
        t._set_view("corrupted")
        self.assertEqual([r["name"] for r in t.table.rows], ["Headhunter"])        # plain uniques only
        t._selected(0, t.table.rows[0])
        t._scan(t.table.rows[0]["_rec"])
        self.assertEqual(scans[0][:2], ("Headhunter", ["+(25-40) to maximum Life"]))
        self.assertEqual(scans[0][3]["mode"], "cheap")
        res = {"total": 12, "listings": [{}] * 3, "url": "https://example.invalid/trade"}
        scans[0][2](res, [{"implicit": "+1 to Level of Socketed Gems", "n": 2, "floor": 150000.0}])
        t._set_view("foulborn")
        row = t.table.rows[0]
        self.assertEqual(row["ratio"], "×2.5")                               # 150k vs the normal 60k
        t._set_view("vestigial")
        self.assertEqual(t.table.rows[0]["best"], "Dear")
        t._selected(0, t.table.rows[0])
        t._set_view("bases")
        self.assertEqual(t.table.rows[0]["infl"], "Elder + Shaper")
        t.infl_combo.get = lambda: "No influence"
        t._infl_changed()
        self.assertEqual(t.table.rows, [])
        self.assertIn("poe.watch", t.note.cget("text"))
        from shrimp import lootfilter
        self.eng.lootfilter = (lootfilter.parse('Hide\n  Rarity Unique\n  Class == "Belts"\n'
                                                '  BaseType == "Leather Belt"\n'), "your filter: Test")
        self.eng.item_idx = type("Idx", (), {"by_name": {"headhunter": [{"type": "Leather Belt"}]}})()
        t._set_view("dust")
        row = t.table.rows[0]
        self.assertEqual((row["name"], row["dust"]), ("Headhunter", "2,227,900"))       # 891.16 x 125 x 20
        self.assertEqual(row["filt"], "hidden")
        t._set_dust_sort("dust")
        self.assertEqual(self.app.cfg["dust_sort"], "dust")
        t.dmax_combo.get = lambda: "Up to 5c"
        t._dmax_changed()
        self.assertEqual(t.table.rows, [])                                 # Headhunter costs 60k

    def test_corruptions_view_shows_odds_before_any_scan(self):
        from shrimp import watch as W
        from shrimp.ui import tab_items
        self.eng.watch = W.WatchStore(fetch=lambda url: (_ for _ in ()).throw(AssertionError("network")))
        self.eng.watch.data = {"accessory": [W.norm({"id": 1, "name": "Headhunter", "group": "belts", "mean": 60000,
                                                     "history": [60000] * 7, "activeListingCount": 20}, "accessory")],
                               "weapon": [], "armour": [], "jewel": [], "flask": [], "bases": [], "vestigial": []}
        self.eng.unique_base = lambda name: "Leather Belt"
        self.eng.cached_corruptions = lambda name, mode="cheap": None
        texts, orig = [], tab_items._lbl
        tab_items._lbl = lambda parent, text, *a, **k: (texts.append(text), orig(parent, text, *a, **k))[1]
        try:
            t = tab_items.ItemsTab(self.app, self.app.content)
            t._set_view("corrupted")
            t._selected(0, t.table.rows[0])
        finally:
            tab_items._lbl = orig
        self.assertIn("Corrupting Headhunter", texts)
        self.assertIn("ODDS", texts)
        self.assertTrue(any(x.endswith("%") for x in texts))                   # the game's odds, no scan needed
        self.assertTrue(any("spawn weights for Leather Belt" in x for x in texts))

    def test_corruptions_dearest_and_double_scans(self):
        from shrimp import watch as W
        from shrimp.ui import tab_items
        self.eng.watch = W.WatchStore(fetch=lambda url: (_ for _ in ()).throw(AssertionError("network")))
        self.eng.watch.data = {"accessory": [W.norm({"id": 1, "name": "Headhunter", "group": "belts", "mean": 1000,
                                                     "history": [1000] * 7, "activeListingCount": 20}, "accessory")],
                               "weapon": [], "armour": [], "jewel": [], "flask": [], "bases": [], "vestigial": []}
        self.eng.unique_base = lambda name: "Leather Belt"
        self.eng.cached_corruptions = lambda name, mode="cheap": None
        scans = []
        self.eng.scan_corruptions = lambda name, imps, done, force=False, **k: scans.append((k, done))
        texts, orig = [], tab_items._lbl
        tab_items._lbl = lambda parent, text, *a, **k: (texts.append(text), orig(parent, text, *a, **k))[1]
        try:
            t = tab_items.ItemsTab(self.app, self.app.content)
            t._set_view("corrupted")
            t._selected(0, t.table.rows[0])
            r = t.table.rows[0]["_rec"]
            t._scan(r, mode="double")
            self.assertEqual((scans[-1][0]["mode"], scans[-1][0]["ref_chaos"]), ("double", 1000))
            ls = [{"id": "a", "chaos": 4000, "item": {"mods": [{"kind": "implicit", "text": "+26% to Item Rarity"},
                                                              {"kind": "implicit", "text": "Pride has 20% increased Aura Effect"}]}}]
            texts.clear()
            scans[-1][1]({"total": 1, "listings": ls}, W.double_summary(ls, [], lambda l: l["chaos"]))
            self.assertIn("IMPLICITS", texts)
            self.assertTrue(any("Pride has 20% increased Aura Effect" in x for x in texts))
            self.assertIn("×4.0", texts)
            t._scan(r, mode="dear")
            texts.clear()
            rows = [{"implicit": "+1 to Level of Socketed Gems", "key": "# to level of socketed gems", "n": 2,
                     "floor": 2000, "top": 9000, "median": 2000, "listings": []}]
            scans[-1][1]({"total": 9, "listings": [{}, {}]}, rows)
            self.assertIn("UP TO", texts)
            t._scan(r, mode="cheap")
            stale = scans[-2][1]                                               # the dearest scan answers late
            texts.clear()
            stale({"total": 9, "listings": []}, rows)
            self.assertNotIn("UP TO", texts)                                   # ignored: cheapest was asked for since
        finally:
            tab_items._lbl = orig

    def test_window_drag_plain_blur_and_one_move_per_turn(self):
        from types import SimpleNamespace as NS
        from shrimp import winutil
        from shrimp.ui import theme as T
        calls, glass, idle = [], [], []
        app = self.app
        app.root.geometry = lambda g=None: calls.append(g)
        app.root.after_idle = lambda fn: (idle.append(fn), "job")[1]
        app.root.winfo_x = app.root.winfo_y = lambda: 100
        app.header._zone = lambda x, y: None
        orig, on = winutil.drag_glass, T.GLASS_ON
        winutil.drag_glass = lambda w, tint, moving: glass.append((w, moving))
        T.GLASS_ON = True
        try:
            app._drag_start(NS(x=5, y=5, x_root=110, y_root=110))
            self.assertEqual(glass[0], (app.root, True))                   # plain blur while it moves
            for i in range(20):                                            # a burst of mouse moves
                app._drag_move(NS(x_root=120 + i, y_root=130))
            self.assertEqual((len(idle), calls), (1, []))                  # one move queued, none applied yet
            idle[0]()
            self.assertEqual(calls, ["+129+120"])                          # only the latest position
            app._drag_move(NS(x_root=200, y_root=200))
            app._drag_end()
            self.assertEqual(calls[-1], "+190+190")
            self.assertIn((app.root, False), glass)                        # acrylic back (side panels too)
            self.assertEqual(sum(1 for g in glass if g[1]), sum(1 for g in glass if not g[1]))
            n = len(glass)
            app._drag_end()                                                # a click without a drag: nothing
            self.assertEqual(len(glass), n)
        finally:
            winutil.drag_glass, T.GLASS_ON = orig, on

    def test_money_shows_divines_from_a_divine_with_icons(self):
        from shrimp.ui import widgets
        eng = NS_eng = self.app.engine
        eng.ninja.chaos_per_div = lambda: 200.0
        eng.currency_icon = lambda cid: f"https://web.poecdn.com/{cid}.png"
        self.assertEqual(widgets.money(self.app, 50), ("50.0", "https://web.poecdn.com/chaos.png"))   # fmt_amount, as the economy tab
        self.assertEqual(widgets.money(self.app, 400), ("2.00", "https://web.poecdn.com/divine.png"))
        self.assertEqual(widgets.money_text(self.app, 400), "2.00 div")
        self.assertEqual(widgets.money_text(self.app, 50), "50.0c")
        self.assertIsNone(widgets.money(self.app, None))
        eng.currency_icon = lambda cid: None
        self.assertEqual(widgets.money(self.app, 400), ("2.00 div", None))     # no icon: the unit as text

    def test_trade_companion_popup_buttons_and_macros(self):
        from shrimp import whispers as W
        from shrimp.ui.trade_popup import TradeCompanion, actions_for
        self.app.cfg["trade_companion"], self.app.cfg["client_log"] = True, ""
        started = []

        class FakeTail:
            def __init__(self, path, on_line):
                self.path, self.on_line = path, on_line

            def start(self):
                started.append(self.path)
                return self

            def stop(self):
                pass
        tc = TradeCompanion(self.app, find_exe=lambda: None, tail_cls=FakeTail)
        W_find = W.find_log
        W.find_log = lambda override, exe: None
        try:
            self.assertIn("not found", tc.start())
            W.find_log = lambda override, exe: "C:/PoE/logs/Client.txt"
            self.assertIn("Client.txt", tc.start())
        finally:
            W.find_log = W_find
        self.assertEqual(started, ["C:/PoE/logs/Client.txt"])
        P = "2026/12/05 13:22:11 1 ab [INFO Client 1] "
        tc.tail.on_line(P + '@From Buyer: Hi, I would like to buy your Headhunter Leather Belt listed for 20 divine in '
                            'Covens (stash tab "Sale"; position: left 5, top 3)')
        pop = tc.popup
        self.assertIsNotNone(pop.win)
        self.assertIn("1 buying", pop.title.cget("text"))
        sent = []
        pop.send = sent.append
        trade = tc.companion.snapshot()[0]
        labels = [a[0] for a in actions_for(trade, self.app.cfg["trade_replies"])]
        self.assertEqual(labels, ["Invite", "Trade", "Thanks", "Kick", "Busy", "Sold"])
        import threading
        real = threading.Thread

        class Now:                                         # run the sender inline
            def __init__(self, target, args, **kw):
                self.t, self.a = target, args

            def start(self):
                self.t(*self.a)
        threading.Thread = Now
        try:
            pop.act(trade, "/invite {name}")
            pop.act(trade, self.app.cfg["trade_replies"]["thanks"])
            self.assertTrue(tc.run_macro("/invite {last}", send=sent.append))      # a trade whisper counts too
        finally:
            threading.Thread = real
        self.assertEqual(sent[0], ["/invite Buyer"])
        self.assertEqual(sent[1], ["@Buyer thanks, good luck!"])          # one action per click: no chained kick
        self.assertEqual(sent[2], ["/invite Buyer"])
        tc.companion.dismiss(trade["id"])
        self.assertEqual(tc.companion.snapshot(), [])
        self.app.cfg["trade_companion"] = False
        self.assertIn("off", tc.start())

    def test_macros_last_whisperer_and_settings(self):
        from shrimp.ui.trade_popup import TradeCompanion
        tc = TradeCompanion(self.app, find_exe=lambda: None)
        tc.companion.feed("2026/12/05 13:22:11 1 ab [INFO Client 1] @From Friend: hi")
        sent = []
        import threading
        real = threading.Thread

        class Now:
            def __init__(self, target, args, **kw):
                self.t, self.a = target, args

            def start(self):
                self.t(*self.a)
        threading.Thread = Now
        try:
            self.assertTrue(tc.run_macro("/invite {last}", send=sent.append))
        finally:
            threading.Thread = real
        self.assertEqual(sent, [["/invite Friend"]])
        st = self.tabs["settings"]
        st.macro_vars[0][0].set("F9")
        st.macro_vars[0][1].set("/dnd")
        st._apply_hotkeys()
        self.assertEqual(self.app.cfg["macros"][0], {"key": "f9", "command": "/dnd"})
        st.log_var.set('"D:/Games/PoE/logs/Client.txt"')
        st._restart_trade()
        self.assertEqual(self.app.cfg["client_log"], "D:/Games/PoE/logs/Client.txt")

    def test_dust_tag_on_unique_price_check(self):
        eng = self.eng
        eng.stat_idx = StatIndex([])
        eng.item_idx = items.ItemIndex([{"text": "Kaom's Heart Glorious Plate", "name": "Kaom's Heart",
                                         "type": "Glorious Plate", "unique": True, "category": "armour", "disc": None}])
        p = itemtext.parse(S.UNIQUE)
        item, how = eng.item_idx.resolve(p)
        st = eng.build_state(p, item, how)
        from shrimp.ui import tab_price
        texts, real = [], tab_price._lbl
        tab_price._lbl = lambda parent, text="", *a, **k: (texts.append(text), real(parent, text, *a, **k))[1]
        try:
            self.tabs["price"].show_item(st)
        finally:
            tab_price._lbl = real
        from shrimp import dust
        self.assertIn(f"◆ {dust.for_item(p):,} DUST", texts)
        self.assertTrue(dust.for_item(p))

    def test_unidentified_unique_picker(self):
        """Several uniques share the base: tiles with name + poe.ninja value; a click prices that unique."""
        import tkinter as tk
        from shrimp.ui import tab_price
        tab = self.tabs["price"]
        cands = [{"name": "Headhunter", "chaos": 9000.0, "icon": "https://web.poecdn.com/hh.png", "item": {}},
                 {"name": "Wurm's Molt", "chaos": 1.0, "icon": None, "item": {}},
                 {"name": "Replica Headhunter", "chaos": None, "icon": None, "item": {}}]
        from test_unid import BELT
        self.eng.stat_idx = StatIndex([])
        self.eng.item_idx = items.ItemIndex([{"text": "Leather Belt", "name": "", "type": "Leather Belt",
                                              "unique": False, "category": "accessories", "disc": None}])
        p = itemtext.parse(BELT)
        st = self.eng.build_state(p, *self.eng.item_idx.resolve(p))
        st["unid"] = {"candidates": cands, "pick": None}
        texts, real = [], tab_price._lbl
        tab_price._lbl = lambda parent, text="", *a, **k: (texts.append(text), real(parent, text, *a, **k))[1]
        binds, picked = {}, []
        tk.Label.bind = lambda w, ev, fn, *a: binds.setdefault((w.opts.get("text"), ev), fn)
        real_thread = tab_price.threading.Thread

        class Now:
            def __init__(self, target, args=(), **k):
                self.go = lambda: target(*args)

            def start(self):
                self.go()
        tab_price.threading.Thread = Now
        self.eng.pick_unid = lambda state, name: picked.append(name)
        try:
            tab.show_item(st)
            tab.show_unid(st)
            binds[("Wurm's Molt", "<Button-1>")]()
        finally:
            tab_price._lbl = real
            tab_price.threading.Thread = real_thread
            del tk.Label.bind
        self.assertTrue(any("which unique is it" in t for t in texts))
        for n in ("Headhunter", "Wurm's Molt", "Replica Headhunter", "not on poe.ninja", "≈ 42.9 div"):
            self.assertIn(n, texts)
        self.assertIn(("https://web.poecdn.com/hh.png", 40), self.app.icons.asked)
        self.assertEqual(picked, ["Wurm's Molt"])
        self.assertIn("pick which unique it is", tab.price_sub.cget("text"))
        self.assertEqual(tab.search_btn.cget("state"), "disabled")
        st["unid"]["pick"] = "Wurm's Molt"
        texts.clear()
        tab_price._lbl = lambda parent, text="", *a, **k: (texts.append(text), real(parent, text, *a, **k))[1]
        try:
            tab.show_item(st)
        finally:
            tab_price._lbl = real
        self.assertTrue(any("priced as Wurm's Molt" in t for t in texts))
        res = {"stage": "exact", "n_filters": 0, "scope": "base"}
        st["chips"] = [{"key": "unidentified", "enabled": True}]
        self.assertTrue(tab._scope_text(st, res).startswith("Searched: unidentified Wurm's Molt"))

    def test_vaal_it_button_on_unique_price_check(self):
        eng = self.eng
        eng.stat_idx = StatIndex([])
        eng.item_idx = items.ItemIndex([{"text": "Kaom's Heart Glorious Plate", "name": "Kaom's Heart",
                                         "type": "Glorious Plate", "unique": True, "category": "armour", "disc": None}])
        p = itemtext.parse(S.UNIQUE)
        st = eng.build_state(p, *eng.item_idx.resolve(p))
        from shrimp.ui import tab_price
        from shrimp import watch
        texts, real = [], tab_price._lbl
        tab_price._lbl = lambda parent, text="", *a, **k: (texts.append(text), real(parent, text, *a, **k))[1]
        scans = []

        def scan(name, imps, done, force=False):
            scans.append(name)
            ls = [{"id": str(i), "c": c, "item": {"mods": [{"kind": "implicit", "text": t}]}}
                  for i, (c, t) in enumerate([(80, "x"), (90, "x"), (300, "+1 to Level of Socketed Gems"),
                                              (400, "+1 to Level of Socketed Gems")])]
            done({"total": 4, "listings": ls}, watch.corruption_summary(ls, ["x"], lambda l: l["c"]))
        eng.scan_corruptions = scan
        tab = self.tabs["price"]
        try:
            tab.show_item(st)
            self.assertTrue(any("expected value of a Vaal Orb" in t for t in texts))
            tab._vaal_scan(st)                                   # no price yet: nothing is searched
            self.assertEqual(scans, [])
            tab._vaal_price = 100
            tab._vaal_scan(st)
        finally:
            tab_price._lbl = real
        self.assertEqual(scans, ["Kaom's Heart"])
        self.assertTrue(any(t.startswith("Vaal EV") and "worth less" in t for t in texts))
        self.assertTrue(any("even-split odds" in t for t in texts))

    def test_market_radar_view_signals_and_monitor(self):
        t = self.tabs["trends"]
        self.app.cfg["radar_watch"] = []
        t._set_view("radar")
        t._set_min("≥ 5c")
        self.eng.ninja.lists["UniqueArmour"] = [{"name": "Kaom's Heart", "chaos": 130.0, "listings": 400, "change": 30,
                                                 "series": [100, 100, 100, 100, 100, 100, 130], "icon": ""}]
        rows = t.radar_rows(dict(self.eng.ninja.lists))[0]
        div = next(r for r in rows if r["name"] == "Kaom's Heart")
        self.assertTrue(div["sig"].startswith("Spike"))
        self.assertIn("price +30% in 24 h", div["_reason"])
        self.assertIn("high confidence", div["_reason"])
        t._selected(0, div)
        self.assertEqual(t.watch_btn.cget("text"), "Monitor")
        t._toggle_watch()
        self.assertEqual(self.app.cfg["radar_watch"][0]["label"], "Kaom's Heart")
        rows = t.radar_rows(dict(self.eng.ninja.lists))[0]
        self.assertTrue(rows[0]["sig"].startswith("◉"))                # monitored items sit on top
        t._toggle_watch()
        self.assertEqual(self.app.cfg["radar_watch"], [])
        t._set_view("movers")

    def test_explorer_waits_politely_without_data(self):
        t = self.tabs["cards"]
        self.eng.divcards, self.eng.divcards_error = None, "no network"
        t.set_view("map")
        t.rebuild()
        self.assertIn("unavailable", t.map_note.cget("text"))

    def test_map_regex_tab_click_cycle_minimums_presets_and_filters(self):
        from shrimp.ui.tab_regex import RegexTab
        fams = {"hex": {"id": "hex", "text": "Monsters are Hexproof", "token": "e h", "kind": "suffix", "t17": False},
                "res": {"id": "res", "text": "Players have #% to all maximum Resistances", "token": "o al",
                        "kind": "suffix", "t17": False},
                "orb": {"id": "orb", "text": "Area contains Drowning Orbs", "token": "wni", "kind": "prefix", "t17": True}}
        self.app.cfg["regex_current"] = None
        self.app.cfg["regex_presets"] = {}
        t = RegexTab(self.app, self.app.content, fams)
        t._clicked(t.rows["res"], None)                          # red: never run it
        t._clicked(t.rows["hex"], None)
        t._clicked(t.rows["hex"], None)                          # green: want it
        t.min_vars["quantity"].set("80")
        t._min_changed("quantity", t.min_vars["quantity"])
        self.assertEqual(t.out_var.get(), r'"!o al" "e h" "ps:.*(8\d|9\d|\d{3})%"')
        self.assertEqual(self.app.cfg["regex_current"]["avoid"], ["res"])
        t.save_preset("t16 juice")
        t.clear()
        self.assertEqual(t.out_var.get(), "")
        t.load_preset("t16 juice")
        self.assertEqual((t.rows["res"].state, t.rows["hex"].state, t.min_vars["quantity"].get()), ("avoid", "want", "80"))
        t._clicked(t.rows["res"], "")                            # right-click clears
        self.assertEqual(t.rows["res"].state, "")
        t._toggle_t17(True)
        self.assertNotIn("orb", t.visible_ids())
        t._toggle_marked(True)
        self.assertEqual(t.visible_ids(), ["hex"])
        t.delete_preset("t16 juice")
        self.assertEqual(t.presets(), {})


if __name__ == "__main__":
    unittest.main()
