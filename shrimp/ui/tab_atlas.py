"""Atlas tab: strategies per league mechanic (how to run it, what it pairs with, the best maps for it, its atlas tree
beside the overlay, your own notes) and the atlas maps sorted by layout / density / boss / card value.
Model: shrimp/atlas_guide.py (strategies, map scoring), shrimp/atlastree.py (the tree), map data from divcards.py."""
from __future__ import annotations

import tkinter as tk
import webbrowser

from .. import atlas_guide as G
from .. import divcards
from .. import gameicons as GI
from ..config import save_config
from ..ninja import key
from . import theme as T
from .fx import Button, Chip
from .widgets import ScrollFrame, card, game_icon, icon_chip, section_label, shown

VIEWS = (("strategies", "Strategies"), ("maps", "Maps"))
NICHE = "niche"                     # the pseudo-mechanic chip that lists every niche strategy
TIER_COLOR = {"start": "EMERALD", "mid": "GOLD", "high": "CORAL"}
SORTS = (("layout", "Layout"), ("density", "Density"), ("boss", "Boss"), ("cards", "Card value"), ("name", "Name"))
LEGEND = "L = Layout   D = Density   B = Boss"
FILTERS = ("boss_rushable", "linear", "outdoors", "league_mechanics", "few_obstacles", "delirium_mirror")


def _lbl(parent, text="", fg=T.TEXT, size=9, bold=False, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=parent.cget("bg"), font=(T.FONT, size, "bold" if bold else "normal"),
                    **kw)


def rating_color(v):
    return T.EMERALD if v >= 8 else T.GOLD if v >= 5 else T.CORAL


def map_rows(maps, sort="layout", filters=(), card_values=None):
    """The Maps view's list: filtered by tags (all must hold), sorted (best first; name A-Z)."""
    cv = card_values or {}
    rows = [m for m in maps if all((m.get("tags") or {}).get(f) for f in filters)]
    if sort == "name":
        return sorted(rows, key=lambda m: m["name"])
    if sort == "cards":
        return sorted(rows, key=lambda m: (-(cv.get(m["name"]) or 0), m["name"]))
    return sorted(rows, key=lambda m: (-(m.get("rating") or {}).get(sort, -1), m["name"]))


class AtlasTab(tk.Frame):
    def __init__(self, app, parent):
        super().__init__(parent, bg=T.GLASS)
        self.app = app
        cfg = app.cfg
        self.view = cfg.get("atlas_view") if cfg.get("atlas_view") in dict(VIEWS) else "strategies"
        self.mech = cfg.get("atlas_mech") if cfg.get("atlas_mech") in G.BY_ID or cfg.get("atlas_mech") == NICHE             else G.MECHANICS[0]["id"]
        self.sort = cfg.get("atlas_sort", "layout")
        self.filters = set()
        self.open_map = None
        self._drawn = None
        bar = tk.Frame(self, bg=T.GLASS)
        bar.pack(fill="x", padx=12, pady=(10, 4))
        self.view_chips = {}
        for k, label in VIEWS:
            c = Chip(bar, label, k == self.view, lambda on, k=k: self.set_view(k), T.GOLD)
            c.pack(side="left", padx=(0, 4))
            self.view_chips[k] = c
        self.scroll = ScrollFrame(self)
        self.scroll.pack(fill="both", expand=True)
        self.on_wheel = self.scroll.on_wheel
        self.body = self.scroll.body
        _lbl(self, G.GENERAL, T.DIM, 7, anchor="w", justify="left", wraplength=580).pack(fill="x", padx=12, pady=(2, 6))
        self.rebuild()

    # -- data ------------------------------------------------------------------------------------------------------
    @property
    def eng(self):
        return self.app.engine

    @property
    def ninja(self):
        return getattr(self.eng, "ninja", None) if self.eng else None

    @property
    def static(self):
        return getattr(self.eng, "static", None) if self.eng else None

    def maps(self):
        return G.atlas_maps(getattr(self.eng, "divcards", None) if self.eng else None)

    def card_values(self):
        """{map name: card value per 1,000 cards} from the Cards tab's numbers (None until card prices are in)."""
        ct = self.app.tabs.get("cards") if hasattr(self.app, "tabs") else None
        res = ct.__dict__.get("result") if ct is not None else None
        if res and res.get("maps"):
            return {m["name"]: m["ev"] for m in res["maps"]}
        model = getattr(self.eng, "divcards", None) if self.eng else None
        st = getattr(self.eng, "ninja", None) if self.eng else None
        lists = getattr(st, "lists", None) if st is not None else None
        if not model or not isinstance(lists, dict) or not lists.get("DivinationCard"):
            return None
        prices = {key(i["name"]): i["chaos"] for i in lists["DivinationCard"]}
        return {m["name"]: m["ev"] for m in divcards.explore(model, prices, self.app.cfg.get("card_flags"))["maps"]}

    def on_show(self):
        if self.eng and hasattr(self.eng, "load_divcards_async"):
            self.eng.load_divcards_async()
        self.rebuild()

    def data_updated(self):
        if shown(self):
            self.rebuild()

    # -- views -----------------------------------------------------------------------------------------------------
    def set_view(self, v):
        self.view = self.app.cfg["atlas_view"] = v
        for k, c in self.view_chips.items():
            if c.on != (k == v):
                c.on = k == v
                c._style()
        self.rebuild(force=True)

    PAGES = 6                                             # built pages kept for going back (switching is instant)

    def rebuild(self, force=False):
        """Show the page for the current view / mechanic / sort: a kept one if it was built before, else build it.
        Pages are kept (up to PAGES) instead of destroyed: tearing down ~1,000 widgets cost half a second a switch."""
        maps = self.maps()
        strat = self.view != "maps"
        sig = (self.view, self.mech if strat else None, None if strat else self.sort,
               () if strat else tuple(sorted(self.filters)), len(maps), bool(self.static),
               bool(getattr(self.ninja, "lists", None)))
        pages = self.__dict__.setdefault("_pages", {})
        if sig != self._drawn or sig not in pages:
            cur = pages.get(self._drawn)
            if cur is not None:
                cur.pack_forget()
            page = pages.pop(sig, None)
            if page is None or not page.winfo_exists():
                page = self.page = tk.Frame(self.body, bg=T.GLASS)
                page._rows, page._open, page._detail, page._cv = {}, None, None, None
                (self._maps_view if not strat else self._strategies)(maps)
            pages[sig] = page                              # newest last
            page.pack(fill="x")
            self.page = page
            while len(pages) > self.PAGES:
                old = pages.pop(next(iter(pages)))
                self.after(1200, lambda w=old: w.winfo_exists() and w.destroy())   # later, off the click
            self._drawn = sig
            force = True
        if not strat:
            self._sync_open_map()
        if force:
            self.scroll.to_top()

    def invalidate(self):
        """Throw the kept pages away (their contents changed); the current one is rebuilt now."""
        pages = self.__dict__.get("_pages", {})
        for sig, page in list(pages.items()):
            if sig != self._drawn:
                pages.pop(sig)
                self.after(1200, lambda w=page: w.winfo_exists() and w.destroy())
        cur = pages.pop(self._drawn, None)
        self._drawn = None
        if cur is not None:
            cur.destroy()
        self.rebuild()

    def _card(self, title):
        section_label(self.page, title).pack(fill="x", padx=12, pady=(10, 4))
        f = card(self.page)
        f.pack(fill="x", padx=10)
        inner = tk.Frame(f, bg=T.GLASS2)
        inner.pack(fill="x", padx=12, pady=8)
        return inner

    # strategies -------------------------------------------------------------------------------------------------
    def set_mech(self, mid):
        self.mech = self.app.cfg["atlas_mech"] = mid
        if self.view != "strategies":
            self.set_view("strategies")
        else:
            self.rebuild(force=True)

    def _strategies(self, maps):
        chips = tk.Frame(self.page, bg=T.GLASS)
        chips.pack(fill="x", padx=12, pady=(4, 0))
        line, used = None, 99
        st = self.static
        for m in G.MECHANICS:
            url = GI.mechanic(st, m["id"])
            if used + len(m["name"]) + (3 if url else 0) > 62:
                line, used = tk.Frame(chips, bg=T.GLASS), 0
                line.pack(fill="x", anchor="w", pady=1)
            used += len(m["name"]) + 5 + (3 if url else 0)
            icon_chip(line, self.app, m["name"], url, m["id"] == self.mech, lambda on, k=m["id"]: self.set_mech(k),
                      T.GOLD).pack(side="left", padx=(0, 4))
        icon_chip(line, self.app, "Niche", GI.mechanic(st, NICHE), self.mech == NICHE, lambda on: self.set_mech(NICHE),
                  T.CYAN).pack(side="left", padx=(0, 4))
        cv = self.card_values()
        if self.mech == NICHE:
            _lbl(self.page, "Lesser-known strategies from community trees and guides - fewer people run them, so their "
                            "markets are often less crowded.", T.DIM, 8, anchor="w", justify="left",
                 wraplength=560).pack(fill="x", padx=12, pady=(8, 0))
            self._cards_later([(G.BY_ID[st["mechanic"]], st, f"{G.BY_ID[st['mechanic']]['name']} - {st['name']}")
                               for st in G.niche()], maps, cv)
            return
        mech = G.BY_ID[self.mech]
        syn = self._card(f"{mech['name']} pairs with")
        for s in mech["synergies"]:
            r = tk.Frame(syn, bg=T.GLASS2)
            r.pack(fill="x", pady=1)
            other = G.BY_ID.get(s["with"])
            ic = game_icon(r, self.app, GI.mechanic(self.static, s["with"]), 18)
            if ic is not None:
                ic.pack(side="left", anchor="n", padx=(0, 4))
            nm = _lbl(r, other["name"] if other else s["with"], T.GOLD, 9, True, cursor="hand2")
            nm.pack(side="left", anchor="n")
            nm.bind("<Button-1>", lambda e, k=s["with"]: self.set_mech(k) if k in G.BY_ID else None)
            _lbl(r, s["why"], T.TEXT, 8, anchor="w", justify="left", wraplength=440).pack(side="left", padx=8,
                                                                                          fill="x")
        self._cards_later([(mech, st, None) for st in mech["strategies"]], maps, cv, then=lambda: self._related(mech))

    def _cards_later(self, cards, maps, cv, then=None, first=2):
        """The first cards now, the rest a few at a time after the page is on screen (a niche page has 15+)."""
        page = self.page
        for mech, st, title in cards[:first]:
            self._strategy_card(mech, st, maps, cv, title)
        rest = list(cards[first:])

        def step():
            if not page.winfo_exists():
                return
            keep, self.page = self.page, page
            try:
                for mech, st, title in rest[:2]:
                    self._strategy_card(mech, st, maps, cv, title)
                del rest[:2]
                if not rest and then:
                    then()
            finally:
                self.page = keep
            if rest:
                self.after(15, step)
        if rest:
            self.after(15, step)
        elif then:
            then()

    def _related(self, mech):
        rel = G.related(mech["id"])
        if rel:
            box = self._card(f"Other strategies with {mech['name']}")
            for other in rel:
                r = tk.Frame(box, bg=T.GLASS2, cursor="hand2")
                r.pack(fill="x", pady=1)
                ic = game_icon(r, self.app, GI.mechanic(self.static, other["mechanic"]), 16)
                if ic is not None:
                    ic.pack(side="left", padx=(0, 6))
                a = _lbl(r, f"{G.BY_ID[other['mechanic']]['name']} - {other['name']}", T.CYAN, 8, cursor="hand2")
                a.pack(side="left")
                for w in (r, a):
                    w.bind("<Button-1>", lambda e, k=other["mechanic"]: self.set_mech(k))

    def _map_icons(self, plan):
        """Icon urls for a strategy's maps: the special map, else its lowest and (other colour) highest tier."""
        st = self.static
        if plan["special"] and plan["special"] != "guardian":
            return [GI.special(st, plan["special"], self.ninja)]
        tiers = [plan["lo"]] + ([plan["hi"]] if GI.tier_band(plan["hi"]) != GI.tier_band(plan["lo"]) else [])
        out = [GI.map_tier(st, t) for t in tiers]
        if plan["special"] == "guardian":
            out.append(GI.special(st, "guardian", self.ninja))
        return out

    def _strategy_card(self, mech, st, maps, cv, title=None):
        c = self._card(title or st["name"])
        badges = tk.Frame(c, bg=T.GLASS2)
        badges.pack(fill="x", pady=(0, 4))
        if title:                                          # the niche list: say which mechanic it is
            ic = game_icon(badges, self.app, GI.mechanic(self.static, mech["id"]), 18)
            if ic is not None:
                ic.pack(side="left", padx=(0, 6))
        _lbl(badges, G.TIERS.get(st.get("tier"), ""), getattr(T, TIER_COLOR.get(st.get("tier"), "GOLD")), 8,
             True).pack(side="left")
        if st.get("niche"):
            _lbl(badges, "★ niche", T.CYAN, 8, True).pack(side="left", padx=(8, 0))
        if st.get("threads"):
            _lbl(badges, "Threads: " + st["threads"], T.MUTED, 8).pack(side="left", padx=(10, 0))
        plan = G.map_tiers(st)
        _lbl(badges, plan["label"], T.TEXT, 8, True).pack(side="right")
        icons = [u for u in self._map_icons(plan) if u]
        for u in reversed(icons):
            ic = game_icon(badges, self.app, u, 20)
            if ic is not None:
                ic.pack(side="right", padx=(0, 3))
        row_icon = icons[-1] if icons else None
        _lbl(c, st["summary"], T.TEXT, 9, anchor="w", justify="left", wraplength=540).pack(fill="x")
        for step in st["how"]:
            _lbl(c, "•  " + step, T.MUTED, 8, anchor="w", justify="left", wraplength=530).pack(fill="x", padx=(6, 0))
        if maps:
            hd = tk.Frame(c, bg=T.GLASS2)
            hd.pack(fill="x", pady=(6, 1))
            _lbl(hd, "Best maps for it", T.GOLD, 8, True).pack(side="left")
            _lbl(hd, LEGEND, T.DIM, 7).pack(side="left", padx=8)
            for m, score, why in G.best_maps(maps, st, cv, n=5):
                r = tk.Frame(c, bg=T.GLASS2, cursor="hand2")
                r.pack(fill="x")
                ic = game_icon(r, self.app, row_icon, 16)
                if ic is not None:
                    ic.pack(side="left", padx=(0, 4))
                nm = _lbl(r, m["name"], T.TEXT, 9, True)
                nm.pack(side="left")
                rt = m.get("rating") or {}
                _lbl(r, "  ".join(f"{k[0].upper()}{rt[k]}" for k in ("layout", "density", "boss") if k in rt),
                     T.DIM, 8).pack(side="left", padx=8)
                _lbl(r, ", ".join(why[:3]), T.MUTED, 8).pack(side="left")
                for w in (r, nm):
                    w.bind("<Button-1>", lambda e, n=m["name"]: self.show_map(n))
        else:
            _lbl(c, "Map data is loading (Maps of Exile) ...", T.DIM, 8, anchor="w").pack(fill="x", pady=(6, 0))
        row = tk.Frame(c, bg=T.GLASS2)
        row.pack(fill="x", pady=(8, 0))
        Button(row, "Atlas tree ↗", lambda: self.open_tree(mech, st), kind="glass", height=26, size=8,
               color=T.GOLD).pack(side="left")
        n_alloc = len(self.app.cfg.get("atlas_alloc", {}).get(st["id"]) or ())
        lb = _lbl(row, "your picks saved" if n_alloc else "full 150-point tree", T.DIM, 8)
        lb.pack(side="left", padx=8)
        self.__dict__.setdefault("_pick_labels", {}).setdefault(st["id"], []).append(lb)
        _lbl(c, "Key nodes: " + ", ".join(st["nodes"]), T.DIM, 8, anchor="w", justify="left",
             wraplength=540).pack(fill="x", pady=(6, 0))
        src, used = None, 999
        for i, sid in enumerate(st.get("sources") or ()):
            name, url = G.SOURCES[sid]
            if used + len(name) > 100:                     # wrap the links onto new lines
                src, used = tk.Frame(c, bg=T.GLASS2), 0
                src.pack(fill="x", pady=(2, 0))
                _lbl(src, "From:" if i == 0 else "", T.DIM, 7, width=5, anchor="w").pack(side="left")
            used += len(name) + 4
            a = _lbl(src, name, T.CYAN, 7, cursor="hand2")
            a.pack(side="left", padx=4)
            a.bind("<Button-1>", lambda e, u=url: webbrowser.open(u))
        _lbl(c, "Notes", T.MUTED, 8, anchor="w").pack(fill="x", pady=(8, 1))
        notes = self.app.cfg.setdefault("atlas_notes", {})
        txt = tk.Text(c, height=3, bg=T.GLASS3, fg=T.TEXT, insertbackground=T.GOLD, relief="flat", wrap="word",
                      font=(T.FONT, 9), highlightthickness=1, highlightbackground=T.EDGE, highlightcolor=T.GOLD)
        txt.insert("1.0", notes.get(st["id"], ""))
        txt.pack(fill="x")
        if hasattr(self.app, "bind_entry"):
            self.app.bind_entry(txt)
        txt.bind("<KeyRelease>", lambda e, t=txt, sid=st["id"]: self.save_note(sid, t.get("1.0", "end-1c")))

    def save_note(self, sid, text):
        notes = self.app.cfg.setdefault("atlas_notes", {})
        if text.strip():
            notes[sid] = text
        else:
            notes.pop(sid, None)
        save_config(self.app.cfg)

    # tree ------------------------------------------------------------------------------------------------------
    def panel(self):
        p = self.app.__dict__.get("atlas_panel")
        if p is None:
            from .atlas_panel import AtlasPanel
            p = self.app.atlas_panel = AtlasPanel(self.app)
            p.on_change = self.save_alloc
        return p

    def open_tree(self, mech, st):
        p = self.panel()
        p.show_strategy(st, mech, self.app.cfg.get("atlas_alloc", {}).get(st["id"]))
        p.open()

    def save_alloc(self, sid, alloc):
        self.app.cfg.setdefault("atlas_alloc", {})[sid] = alloc
        save_config(self.app.cfg)
        for lb in self.__dict__.get("_pick_labels", {}).get(sid, ()):   # kept pages show it too
            try:
                lb.configure(text="your picks saved")
            except tk.TclError:
                pass

    # maps --------------------------------------------------------------------------------------------------------
    def show_map(self, name):
        self.open_map = name
        self.filters = set()
        if self.view != "maps":
            self.set_view("maps")
        else:
            self.rebuild()
        self._scroll_to_open()

    def _scroll_to_open(self):
        page = self.__dict__.get("page")
        row = page._rows.get(self.open_map) if page is not None and self.open_map else None
        if row is None:
            return
        try:
            self.update_idletasks()
            y = row[0].winfo_rooty() - self.body.winfo_rooty()
            h = max(1, self.body.winfo_height())
            self.scroll.cv.yview_moveto(max(0.0, (y - 40) / h))
        except tk.TclError:
            pass

    def set_sort(self, k):
        self.sort = self.app.cfg["atlas_sort"] = k
        self.rebuild()

    def toggle_filter(self, f, on):
        (self.filters.add if on else self.filters.discard)(f)
        self.rebuild()

    def _maps_view(self, maps):
        _lbl(self.page, LEGEND, T.MUTED, 8, anchor="w").pack(fill="x", padx=12, pady=(4, 0))
        top = tk.Frame(self.page, bg=T.GLASS)
        top.pack(fill="x", padx=12, pady=(4, 0))
        _lbl(top, "Sort", T.MUTED, 8).pack(side="left", padx=(0, 4))
        for k, label in SORTS:
            Chip(top, label, k == self.sort, lambda on, k=k: self.set_sort(k), T.GOLD).pack(side="left", padx=(0, 4))
        flt, used = None, 999
        for i, f in enumerate(FILTERS):
            if used + len(G.TAGS[f]) > 66:                 # wrap the chips onto a second line
                flt, used = tk.Frame(self.page, bg=T.GLASS), 0
                flt.pack(fill="x", padx=12, pady=(4, 0))
                _lbl(flt, "Only" if i == 0 else "", T.MUTED, 8, width=4, anchor="w").pack(side="left", padx=(0, 4))
            used += len(G.TAGS[f]) + 6
            Chip(flt, G.TAGS[f], f in self.filters, lambda on, f=f: self.toggle_filter(f, on), T.CYAN).pack(
                side="left", padx=(0, 3))
        if not maps:
            _lbl(self.page, "Map data is loading (Maps of Exile) ...", T.DIM, 9).pack(pady=20)
            return
        cv = self.page._cv = self.card_values()
        rows = map_rows(maps, self.sort, self.filters, cv)
        _lbl(self.page, f"{len(rows)} atlas maps  ·  ratings 0-10 from Maps of Exile (the map itself, before map mods "
                        "and mechanics)", T.DIM, 7, anchor="w").pack(fill="x", padx=12, pady=(2, 2))
        lst = card(self.page)
        lst.pack(fill="x", padx=10)
        inner = tk.Frame(lst, bg=T.GLASS2)
        inner.pack(fill="x", padx=8, pady=6)
        for m in rows:
            self._map_row(inner, m, cv)

    def _map_row(self, parent, m, cv):
        r = tk.Frame(parent, bg=T.GLASS2, cursor="hand2")
        r.pack(fill="x", pady=1)
        parts = []
        lv = [x for x in (m.get("levels") or ()) if x]
        # the lowest tier the map comes in (nearly all reach T16): white / yellow / red art
        ic = game_icon(r, self.app, GI.map_tier(self.static, GI.tier_from_level(min(lv))) if lv else None, 16)
        if ic is not None:
            ic.pack(side="left", padx=(0, 4))
            parts.append(ic)
        nm = _lbl(r, m["name"], T.TEXT, 9, True, width=18, anchor="w")
        nm.pack(side="left")
        rt = m.get("rating") or {}
        parts.append(nm)
        for k in ("layout", "density", "boss"):
            v = rt.get(k)
            w = _lbl(r, f"{k[0].upper()} {v if v is not None else '-'}", rating_color(v) if v is not None else T.DIM, 8,
                     width=5)
            w.pack(side="left")
            parts.append(w)
        if cv and cv.get(m["name"]):
            w = _lbl(r, f"cards {cv[m['name']]:.0f}c", T.MUTED, 8, width=11)
            w.pack(side="left")
            parts.append(w)
        tags = [G.TAGS[t] for t in FILTERS if (m.get("tags") or {}).get(t)]
        w = _lbl(r, ", ".join(tags[:3]), T.DIM, 7, anchor="w")
        w.pack(side="left", fill="x")
        parts.append(w)
        for w in [r] + parts:
            w.bind("<Button-1>", lambda e, n=m["name"]: self._toggle_map(n))
        self.page._rows[m["name"]] = (r, nm, m, parent)

    def _toggle_map(self, name):
        self.open_map = None if self.open_map == name else name
        self._sync_open_map()

    def _sync_open_map(self):
        """Open the clicked map's details under its row (only that part changes, not the list)."""
        page = self.__dict__.get("page")
        if page is None or not hasattr(page, "_rows") or page._open == self.open_map:
            return
        if page._detail is not None:
            page._detail.destroy()
            page._detail = None
        old = page._rows.get(page._open)
        if old:
            old[1].configure(fg=T.TEXT)
        page._open = self.open_map
        row = page._rows.get(self.open_map)
        if row:
            r, nm, m, parent = row
            nm.configure(fg=T.GOLD)
            page._detail = self._map_detail(parent, m, page._cv, after=r)

    def _map_detail(self, parent, m, cv, after=None):
        d = tk.Frame(parent, bg=T.GLASS3)
        d.pack(fill="x", padx=(12, 2), pady=(0, 4), **({"after": after} if after is not None else {}))
        lv = [x for x in (m.get("levels") or ()) if x]
        if lv:
            lo, hi = min(lv), max(lv)
            t1, t2 = GI.tier_from_level(lo), GI.tier_from_level(hi)
            _lbl(d, (f"Area level {lo}-{hi}" if hi != lo else f"Area level {lo}")
                 + (f"  (T{t1}-{t2})" if t2 != t1 else f"  (T{t1})"), T.DIM, 8, anchor="w").pack(fill="x", padx=8,
                                                                                               pady=(4, 0))
        if m.get("boss_note"):
            _lbl(d, "Boss: " + m["boss_note"], T.TEXT, 8, anchor="w", justify="left", wraplength=500).pack(
                fill="x", padx=8, pady=(4, 0))
        tags = [G.TAGS.get(t, t.replace("_", " ")) for t, v in (m.get("tags") or {}).items()
                if v and t != "nightmare_boss_map"]
        if tags:
            _lbl(d, ", ".join(tags), T.MUTED, 8, anchor="w", justify="left", wraplength=500).pack(fill="x", padx=8)
        if m.get("connected"):
            _lbl(d, "Next to: " + ", ".join(m["connected"]), T.MUTED, 8, anchor="w", justify="left",
                 wraplength=500).pack(fill="x", padx=8)
        good = G.strategies_for_map(m, cv, top=5)
        if good:
            r, used = None, 999
            for i, st in enumerate(good):
                text = f"{G.BY_ID[st['mechanic']]['name']} - {st['name']}"
                if used + len(text) > 70:                  # one line per ~70 characters
                    r, used = tk.Frame(d, bg=T.GLASS3), 0
                    r.pack(fill="x", padx=8, pady=(4 if i == 0 else 0, 0))
                    _lbl(r, "Suits:" if i == 0 else "", T.GOLD, 8, True, width=5, anchor="w").pack(side="left")
                used += len(text) + 3
                a = _lbl(r, text, T.CYAN, 8, cursor="hand2")
                a.pack(side="left", padx=4)
                a.bind("<Button-1>", lambda e, k=st["mechanic"]: self.set_mech(k))
        return d
