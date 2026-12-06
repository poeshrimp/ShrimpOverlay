"""Developer tool: render every tab with mock data into PNG files (needs a display, e.g. Xvfb or a normal desktop).

    xvfb-run -a python tools/ui_preview.py out_dir

It never touches the network: icons are generated locally and the economy data is made up. Used to eyeball the
look of the overlay without launching the game.
"""
from __future__ import annotations

import hashlib
import os
import tkinter as tk
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
os.environ["LOCALAPPDATA"] = os.path.join(HERE, "_preview_data")    # never the real data folder

from PIL import Image, ImageDraw, ImageGrab  # noqa: E402

from shrimp import icons as icons_mod, itemtext, ninja as nj  # noqa: E402
from shrimp.config import load_config  # noqa: E402
from shrimp.ui import fx, theme as T  # noqa: E402


def fake_icon(url, size):
    """Deterministic little pictures standing in for the game's icons (preview only)."""
    h = int(hashlib.md5((url or "x").encode()).hexdigest(), 16)
    rnd = random.Random(h)
    w, hgt = size if isinstance(size, tuple) else (size, size)
    card = "divination-card" in (url or "") or "InventoryIcon" in (url or "")
    if "divination-card" in (url or ""):
        w, hgt = min(w, int(hgt * 0.72)), hgt
    img = Image.new("RGBA", (max(w, 4), max(hgt, 4)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    base = (rnd.randint(90, 230), rnd.randint(70, 200), rnd.randint(60, 200))
    if card:
        d.rounded_rectangle((1, 1, img.width - 2, img.height - 2), radius=4, fill=(40, 32, 26), outline=(200, 170, 100), width=2)
        d.rectangle((6, 6, img.width - 7, img.height * 0.55), fill=base)
    else:
        r = min(img.width, img.height) / 2 - 2
        cx, cy = img.width / 2, img.height / 2
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=base, outline=(255, 240, 200), width=2)
        d.ellipse((cx - r / 2, cy - r / 2, cx + r / 3, cy + r / 3), fill=tuple(min(255, c + 60) for c in base))
    return img


def fake_art(url, size):
    """A painterly strip standing in for a card-art crop (preview only)."""
    rnd = random.Random(int(hashlib.md5((url or "x").encode()).hexdigest(), 16))
    w, h = size
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    a = (rnd.randint(20, 90), rnd.randint(20, 80), rnd.randint(30, 110))
    b = (rnd.randint(120, 230), rnd.randint(80, 200), rnd.randint(60, 180))
    for y in range(h):
        t = y / max(h - 1, 1)
        d.line([(0, y), (w, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))
    for _ in range(3):
        x, y, r = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(3, 9)
        d.ellipse((x - r, y - r, x + r, y + r), fill=tuple(min(255, c + 50) for c in b))
    return img.convert("RGBA")


def install_fake_icons():
    def photo(self, url, size=28, on_ready=None, cover=False, lazy=False):
        url = icons_mod.normalize(url)
        if not url:
            return None
        if getattr(self, "_fail_urls", None) and url in self._fail_urls:
            return None
        key = (url, size if isinstance(size, tuple) else (size, size), cover)
        ph = self._mem.get(key)
        if ph is None:
            ph = self._mem[key] = fx.to_photo(fake_art(url, size) if cover else fake_icon(url, size))
        return ph
    icons_mod.IconStore.photo = photo


def mock_ninja(eng):
    def spark(seed, up=True):
        rnd = random.Random(seed)
        v, out = 0.0, []
        for _ in range(7):
            v += rnd.uniform(-3, 6 if up else 2)
            out.append(v)
        return {"data": out, "totalChange": out[-1]}

    cur = nj.parse_stash_currency({"lines": [
        {"currencyTypeName": "Chaos Orb", "chaosEquivalent": 1},
        {"currencyTypeName": "Divine Orb", "chaosEquivalent": 122, "receiveSparkLine": {"data": [0, -4, -9, -20, -28, -35, -40.9], "totalChange": -40.9}},
        {"currencyTypeName": "Exalted Orb", "chaosEquivalent": 0.87, "receiveSparkLine": {"data": [0, -1, 0.5, 1, 1.4, 2, 2.3], "totalChange": 2.3}},
        {"currencyTypeName": "Stacked Deck", "chaosEquivalent": 2.73, "receiveSparkLine": spark(5)},
        {"currencyTypeName": "Mirror of Kalandra", "chaosEquivalent": 121633, "receiveSparkLine": spark(9)},
        {"currencyTypeName": "Orb of Annulment", "chaosEquivalent": 41.2, "receiveSparkLine": spark(2)},
        {"currencyTypeName": "Orb of Alchemy", "chaosEquivalent": 0.2, "receiveSparkLine": spark(3, False)},
        {"currencyTypeName": "Vaal Orb", "chaosEquivalent": 1.6, "receiveSparkLine": spark(4)},
        {"currencyTypeName": "Gemcutter's Prism", "chaosEquivalent": 1.1, "receiveSparkLine": spark(6)},
        {"currencyTypeName": "Awakener's Orb", "chaosEquivalent": 63, "receiveSparkLine": spark(7, False)}],
        "currencyDetails": [{"name": "Chaos Orb", "icon": "https://web.poecdn.com/c.png"},
                            {"name": "Divine Orb", "icon": "https://web.poecdn.com/d.png"}]})
    names = [("The Doctor", 162000), ("House of Mirrors", 40000), ("The Apothecary", 1900), ("Humility", 12),
             ("The Nurse", 640), ("Rain of Chaos", 1.5), ("The Hoarder", 310), ("Unrequited Love", 92), ("The Fiend", 8800)]
    items = [{"id": n.lower().replace(" ", "-"), "name": n, "image": ""} for n, _ in names]
    lines = [{"id": n.lower().replace(" ", "-"), "primaryValue": float(v), "sparkline": spark(i, i % 3 != 0)}
             for i, (n, v) in enumerate(names)]
    cards = nj.parse_exchange({"core": {"primary": "chaos"}, "items": items, "lines": lines})
    for c in cards:
        c["icon"] = ""                                    # the real feed often has none -> exercise the fallback
        c["stack"] = 8
    n = eng.ninja
    n.league = "Covens of Umbra"
    n.lists["Currency"], n.lists["DivinationCard"] = cur, cards
    n.updated_at = time.time()
    n._update_rates(cur)
    n._reindex()
    from shrimp import divcards                       # a small explorer model (real map / card names)
    mk = lambda name, ids, lv, r, tags=(), boss="": {"name": name + " Map", "type": "map", "ids": [ids], "levels": lv,
                                                    "rating": r, "atlas": True, "tags": {t: True for t in tags},
                                                    "info": {"boss": boss} if boss else {}, "connected": []}
    maps = [mk("Burial Chambers", "BC", [75, 83], {"layout": 7, "density": 6, "boss": 5}, ("linear", "outdoors")),
            mk("Crimson Temple", "CT", [76, 83], {"layout": 4, "density": 8, "boss": 3}, ("boss_rushable",)),
            mk("Cemetery", "CE", [73, 83], {"layout": 8, "density": 5, "boss": 6}, ("boss_rushable", "league_mechanics")),
            mk("Dunes", "DU", [70, 83], {"layout": 9, "density": 7, "boss": 8},
               ("boss_rushable", "linear", "few_obstacles", "league_mechanics", "outdoors", "delirium_mirror")),
            mk("Academy", "AC", [72, 83], {"layout": 4, "density": 7, "boss": 6}),
            mk("City Square", "CS", [74, 83], {"layout": 10, "density": 4, "boss": 6},
               ("boss_rushable", "few_obstacles", "league_mechanics", "outdoors"),
               "The two Matriarchs throw Magma Orbs; kill Carius first."),
            mk("Strand", "ST", [70, 83], {"layout": 10, "density": 0, "boss": 10},
               ("linear", "few_obstacles", "league_mechanics", "outdoors", "delirium_mirror")),
            mk("Waste Pool", "WP", [71, 83], {"layout": 10, "density": 3, "boss": 4}, ("linear", "few_obstacles"))]
    cd = lambda name, w, areas: {"name": name, "weight": w, "stack": 8, "drop": {"areas": areas}}
    dcards = [cd("The Doctor", 12, ["BC"]), cd("The Apothecary", 3, ["CT"]), cd("The Nurse", 60, ["BC", "CE"]),
              cd("House of Mirrors", 1, ["DU"]), cd("Humility", 2500, ["DU", "AC", "CE"]),
              cd("The Hoarder", 250, ["AC"]), cd("Unrequited Love", 30, ["CT", "AC"]), cd("The Fiend", 8, ["CE"]),
              cd("Rain of Chaos", 120000, ["DU", "BC"])]
    eng.divcards = divcards.build(dcards, maps, {"droppool_weight": 8_000_000},
                                  [{"name": "Humility", "community_estimated_weight": 2400}], {"name": "Covens"})
    eng.load_divcards_async = lambda force=False: None
    from shrimp import lootfilter                    # NeverSink's card tiers for the mock cards
    tiers = (("Show", "t1", '"The Doctor" "House of Mirrors" "The Apothecary" "The Fiend"', "0 0 255", "255 255 255"),
             ("Show", "t2", '"The Nurse" "Unrequited Love"', "255 255 255", "0 20 180"),
             ("Show", "t3", '"The Hoarder"', "0 0 0", "0 220 240"),
             ("Show", "t4", '"Humility"', "0 0 0", "39 141 192"),
             ("Hide", "t5", '"Rain of Chaos"', "39 141 192", "20 20 0"))
    nl = chr(10)
    text = "".join(f"{sh} # $type->divination $tier->{t}{nl} Class == \"Divination Cards\"{nl} BaseType == {names}{nl}"
                   f" SetTextColor {fg}{nl} SetBorderColor {fg}{nl} SetBackgroundColor {bg}{nl}"
                   for sh, t, names, fg, bg in tiers)
    eng.lootfilter = (lootfilter.parse(text), "NeverSink filter (FilterBlade's default tiers)")
    eng.load_lootfilter_async = lambda force=False: None


PANELS = None          # the App, once made: its side panels are captured with the window


def grab(path, root):
    root.update_idletasks()
    root.update()
    time.sleep(0.15)
    root.update()
    x, y, w, h = root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height()
    x1, y1 = x + w, y + h
    for panel in (getattr(PANELS, "market", None), getattr(PANELS, "flyout", None)):   # side panels that are out
        if panel is not None and panel.progress > 0:
            pw = panel.win
            x, x1 = min(x, pw.winfo_rootx()), max(x1, pw.winfo_rootx() + pw.winfo_width())
    im = ImageGrab.grab(bbox=(x, y, x1, y1), xdisplay=os.environ.get("DISPLAY"))
    im.save(path)
    return im


def quick_bubble(app, out):
    """The quick-price bubble: poe.ninja's figure while searching, then the trade price (fixed sample numbers)."""
    b = app.quick
    st = {"display_name": "Kaom's Heart", "rarity": "Unique", "item": {"category": "armour.chest"}, "quick": True,
          "ninja": {"chaos": 412.0}}
    b._poll = lambda: None                              # no cursor under Xvfb: keep it up for the capture
    b.start((60, 60))
    b.update(st)
    shots = [("quick_searching.png", None),
             ("quick_price.png", {"total": 37, "confidence": "medium",
                                  "valuation": {"floor": 330.0, "realistic": 385.0, "high": 520.0}})]
    for name, res in shots:
        if res is not None:
            b.update(st, res)
        b.win.update_idletasks()
        b.win.update()
        time.sleep(0.15)
        x, y = b.win.winfo_rootx(), b.win.winfo_rooty()
        ImageGrab.grab(bbox=(x, y, x + b.win.winfo_width(), y + b.win.winfo_height()),
                       xdisplay=os.environ.get("DISPLAY")).save(os.path.join(out, name))
    b.hide()


def scroll_to(tab, frac):
    """Scroll a tab's ScrollFrame (a fraction of its height) so the lower part of a long tab can be captured."""
    sf = getattr(tab, "scroll", None)
    if sf is not None:
        tab.update_idletasks()
        sf.cv.yview_moveto(frac)


def main(out):
    os.makedirs(out, exist_ok=True)
    install_fake_icons()
    from shrimp.engine import Engine
    from shrimp.ui.app import App
    from shrimp.ui.tab_market import MarketTab
    from shrimp.ui.tab_misc import HistoryTab, SettingsTab
    from shrimp.ui.tab_price import PriceTab
    from shrimp.ui.tab_cards import DivCardTab
    from shrimp.ui.tab_regex import RegexTab
    from shrimp.ui.tab_atlas import AtlasTab
    from shrimp import atlas_guide as G
    from shrimp.ui.tab_live import LiveTab
    from shrimp import livesearch as LS
    from shrimp.ui.tab_trends import TrendsTab
    cfg = load_config()
    cfg["animations"] = False
    cfg["window_alpha"] = 1.0                      # no compositor under Xvfb: alpha would render black
    app = App(cfg)
    eng = Engine(cfg, app)
    app.engine = eng
    mock_ninja(eng)
    from shrimp import gameicons as GI                 # the trade site's static items the icon rows look up
    eng.static = {nm: {"id": nm, "image": f"/gen/image/preview/{nm.replace(' ', '_')}.png"}
                  for nm in list(GI.MECHANIC_ITEMS.values()) + [f"map (tier {t})" for t in range(1, 17)]
                  + [n for _k, _l, n in GI.SPECIAL_MAPS]}
    eng.drops = {"The Doctor": {"areas": ["Strand", "Tower"], "stack": 8, "monsters": ["Atziri"], "text": "Drops from bosses", "min_level": 68, "max_level": None},
                 "Humility": {"areas": ["Jungle Valley"], "stack": 9, "monsters": [], "text": "", "min_level": 1, "max_level": None}}
    host = app.content
    for key, cls in (("price", lambda: PriceTab(app, host)), ("economy", lambda: MarketTab(app, host, "economy")),
                     ("trends", lambda: TrendsTab(app, host)), ("items", lambda: __import__("shrimp.ui.tab_items", fromlist=["ItemsTab"]).ItemsTab(app, host)), ("cards", lambda: DivCardTab(app, host)), ("atlas", lambda: AtlasTab(app, host)), ("regex", lambda: RegexTab(app, host)),
                     ("live", lambda: LiveTab(app, host, LS.Store(os.path.join(out, "live.json")))), ("history", lambda: HistoryTab(app, host)), ("settings", lambda: SettingsTab(app, host))):
        app.add_tab(key, cls())
    app.start()
    app.wake_manual()                                  # locked: the leave-poll must not hide it
    app.root.geometry(f"{T.px(620)}x{T.px(860)}+{20 + T.px(400)}+20")              # room on the left for the listings panel
    global PANELS
    PANELS = app
    app.root.update()
    try:
        from preview_data import populate, price_rare       # richer fixtures kept next to this script
        populate(app, eng)
        app.show_tab("price")
        price_rare(app, eng)
        grab(os.path.join(out, "price_item.png"), app.root)
        scroll_to(app.tabs["price"], 0.55)
        grab(os.path.join(out, "price_filters.png"), app.root)
        scroll_to(app.tabs["price"], 1.0)
        grab(os.path.join(out, "price_listings.png"), app.root)
        scroll_to(app.tabs["price"], 0.0)
        app.tabs["price"].show_error("The game did not copy anything.\nHover an item in the game window and press the hotkey again.")
        grab(os.path.join(out, "price_error.png"), app.root)
        from preview_data import price_unique
        price_unique(app, eng)
        grab(os.path.join(out, "price_unique.png"), app.root)
        pt = app.tabs["price"]
        for f in pt.vaal_box.winfo_children():                   # open the Corruptions table
            for w in f.winfo_children():
                if isinstance(w, tk.Label) and str(w.cget("text")).startswith("Corruptions"):
                    w.event_generate("<Button-1>")
        app.root.update()
        pt.update_idletasks()
        y = pt.vaal_box.winfo_rooty() - pt.winfo_rooty()
        sf = getattr(pt, "scroll", None)
        if sf is not None and y > 0:
            sf.cv.yview_moveto(max(0.0, (y - 120) / max(1, pt.vaal_box.master.winfo_height())))
        app.root.update()
        grab(os.path.join(out, "price_corruptions.png"), app.root)
        from preview_data import price_currency
        price_currency(app, eng)
        grab(os.path.join(out, "price_currency.png"), app.root)
        from preview_data import price_unid
        price_unid(app, eng)
        grab(os.path.join(out, "price_unid.png"), app.root)
        app.tabs["price"]._show_idle()
        quick_bubble(app, out)
    except ImportError:
        pass
    for key in ("price", "economy", "trends", "items", "cards", "atlas", "regex", "live", "history", "settings"):
        app.show_tab(key)
        if key == "regex":
            rt = app.tabs["regex"]
            for fid, row in rt.rows.items():
                if any(w in fid for w in ("reflect", "cannot_regenerate", "maximum_resistances")):
                    rt._clicked(row, None)
                elif "pack_size" in fid or "hexproof" in fid:
                    rt._clicked(row, None)
                    rt._clicked(row, None)
            rt.min_vars["quantity"].set("80")
            for t in (14, 15, 16):
                rt._tier_clicked(rt.tier_btns[t])
            rt.special_chips["blighted"].on = True
            rt._special("blighted", True)
            app.root.update()
        if key == "cards":
            app.tabs["cards"].set_view("map")
            app.root.update()
            for w in app.tabs["cards"].rows.winfo_children():       # open the best map
                if hasattr(w, "toggle_detail"):
                    w.toggle_detail()
                    break
        grab(os.path.join(out, f"{key}.png"), app.root)
        if key == "items":
            try:
                from preview_data import items_doubles
                items_doubles(app, app.engine)
                grab(os.path.join(out, "items_doubles.png"), app.root)
            except Exception as exc:
                import traceback; traceback.print_exc()
        if key == "history":
            from shrimp import historydb
            db = app.engine._search_db = historydb.HistoryDB(os.path.join(out, "trades.sqlite"))
            lg, now = app.engine.ninja.league, time.time()
            for i, (way, item, count, amount, cur, unsure) in enumerate((
                    ("sold", "Headhunter Leather Belt", None, 42, "divine", False),
                    ("sold", "Clear Oil", 40, 20, "Chaos Orb", False),
                    ("bought", "Mageblood Heavy Belt", None, 180, "divine", False),
                    ("sold", "Doom Weaver Sorcerer Boots", None, 25, "chaos", True),
                    ("bought", "Divine Orb", 10, 2100, "Chaos Orb", False))):
                db.add_trade({"t": now - 600 * (i + 1) * 7, "way": way, "item": item, "count": count, "amount": amount,
                              "currency": cur, "league": lg, "unsure": unsure})
            app.tabs["history"].set_view("trades")
            app.root.update()
            grab(os.path.join(out, "history_trades.png"), app.root)
            app.tabs["history"].set_view("checks")
            db.close()
        if key == "atlas":
            at = app.tabs["atlas"]
            at.set_mech("essence")
            app.root.update()
            grab(os.path.join(out, "atlas.png"), app.root)
            at.open_tree(G.BY_ID["essence"], G.STRATEGIES["essence_calcified"])
            p = app.atlas_panel
            p.progress = p.target = 1.0
            p._place(1.0)
            p.win.deiconify()
            app.root.update()
            p.fit()
            app.root.update()
            grab(os.path.join(out, "atlas_tree.png"), p.win)
            p.hide_now()
            at.show_map("City Square")
            app.root.update()
            grab(os.path.join(out, "atlas_maps.png"), app.root)
            at.set_mech("niche")
            app.root.update()
            grab(os.path.join(out, "atlas_niche.png"), app.root)
            at.set_view("strategies")
            continue
        if key == "live":
            lt = app.tabs["live"]
            ent = {"text": "Mercenary Warrant (Kineticist)", "type": "KB", "disc": "mercenary_warrant"}
            lt._warrant_entries = lambda: [ent]
            M = lambda i, t, k: (f"mercenary.{k}_{i}", t, k)
            core, kb, ret = M(1, "Flame Wall", "skill"), M(2, "Kinetic Blast of Clustering", "skill"), M(3, "Return (Tier 3)", "support")
            fa, mp, haste = M(4, "Faster Attacks (Tier 2)", "support"), M(5, "Greater Multiple Projectiles (Tier 3)", "support"), M(6, "Haste", "skill")
            W = lambda *m: {"merc": list(m)}
            dear = [W(core, kb, ret, fa)] * 9 + [W(core, haste, mp)] * 11
            cheap = [W(core, haste, mp)] * 14 + [W(core, kb, fa)] * 6
            lt._scan_cache = LS.ScanCache(os.path.join(out, "scans.json"))
            lt._scan_cache.put(lt._league(), "KB", {"mods": LS.mod_stars(dear, cheap), "n_dear": 20, "n_cheap": 20,
                                                    "dear_range": [], "cheap_range": [], "total": 900})
            lt.set_view("warrants")
            lt._toggle_mod(ret[0], ret[1])
            app.root.update()
            grab(os.path.join(out, "live_warrants.png"), app.root)
            lt.set_view("jewels")
            lt._vars["jkind"].set("Abyss jewel")
            life = next(m for m in LS.jewel_mods("jewel.abyss") if m["text"] == "+# to maximum Life")
            import tkinter as _tk
            lt._jmods.append((life, _tk.StringVar(value="40")))
            lt.set_view("jewels")
            app.root.update()
            grab(os.path.join(out, "live_jewels.png"), app.root)
            lt.set_view("maps")
        if key == "trends":
            uniq = [("Kaom's Heart", [70, 70, 71, 70, 72, 71, 73], 120), ("Headhunter", [9000, 9100, 9050, 9200, 9300, 9200, 12100], 260),
                    ("Mageblood", [33000, 33000, 32800, 33100, 33000, 33200, 25400], 410), ("Ashes of the Stars", [180, 190, 205, 220, 236, 250, 262], 330),
                    ("Aegis Aurora", [44, 45, 44, 45, 44, 45, 44], 520), ("Shavronne's Wrappings", [61, 60, 62, 61, 63, 62, 64], 48)]
            eng.ninja.lists["UniqueArmour"] = [{"name": n, "chaos": float(s[-1]), "series": [float(v) for v in s], "listings": l,
                                                "change": (s[-1] / s[0] - 1) * 100, "icon": ""} for n, s, l in uniq]
            eng.market_then = lambda hours=24.0: ({("UniqueArmour", "Kaom's Heart"): (70.0, 230.0),
                                                   ("UniqueArmour", "Aegis Aurora"): (44.0, 300.0)}, time.time() - 86400)
            app.cfg["radar_watch"] = [{"type": "Currency", "label": "Orb of Annulment", "chaos": 36.0, "ts": time.time() - 3 * 86400}]
            app.tabs["trends"]._set_view("radar")
            app.root.update()
            grab(os.path.join(out, "trends_radar.png"), app.root)
            app.tabs["trends"]._set_view("movers")
        if key == "cards":
            app.tabs["cards"].set_view("card")
            grab(os.path.join(out, "cards_by_card.png"), app.root)
            app.tabs["cards"].set_view("map")
    scroll_to(app.tabs["settings"], 0.55)
    grab(os.path.join(out, "settings_lower.png"), app.root)
    app.root.destroy()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "_out"))
