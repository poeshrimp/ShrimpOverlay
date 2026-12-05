"""Atlas tab: strategies per league mechanic (how to run it, what it pairs with, the best maps for it, its atlas tree
beside the overlay, your own notes) and the atlas maps sorted by layout / density / boss / card value.
Model: shrimp/atlas_guide.py (strategies, map scoring), shrimp/atlastree.py (the tree), map data from divcards.py."""
from __future__ import annotations

import tkinter as tk
import webbrowser

from .. import atlas_guide as G
from .. import divcards
from ..maptracker import fmt_secs
from ..config import save_config
from ..ninja import key
from . import theme as T
from .fx import Button, Chip
from .widgets import ScrollFrame, card, make_entry, section_label, shown

VIEWS = (("strategies", "Strategies"), ("maps", "Maps"), ("tracker", "Tracker"))
NICHE = "niche"                     # the pseudo-mechanic chip that lists every niche strategy
TIER_COLOR = {"start": "EMERALD", "mid": "GOLD", "high": "CORAL"}
SORTS = (("layout", "Layout"), ("density", "Density"), ("boss", "Boss"), ("cards", "Card value"), ("name", "Name"))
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
        self.view = cfg.get("atlas_view", "strategies")
        self.mech = cfg.get("atlas_mech") if cfg.get("atlas_mech") in G.BY_ID or cfg.get("atlas_mech") == NICHE             else G.MECHANICS[0]["id"]
        self.open_run = None
        self._tick = None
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

    def rebuild(self, force=False):
        maps = self.maps()
        sig = (self.view, self.mech, self.sort, tuple(sorted(self.filters)), self.open_map, len(maps), self.open_run)
        if sig == self._drawn and not force:
            return
        self._drawn = sig
        for w in self.body.winfo_children():
            w.destroy()
        {"strategies": self._strategies, "maps": self._maps_view, "tracker": self._tracker_view}.get(
            self.view, self._strategies)(maps)
        self.scroll.to_top() if force else None

    def _card(self, title):
        section_label(self.body, title).pack(fill="x", padx=12, pady=(10, 4))
        f = card(self.body)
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
        chips = tk.Frame(self.body, bg=T.GLASS)
        chips.pack(fill="x", padx=12, pady=(4, 0))
        line, used = None, 99
        for m in G.MECHANICS:
            if used + len(m["name"]) > 62:
                line, used = tk.Frame(chips, bg=T.GLASS), 0
                line.pack(fill="x", anchor="w", pady=1)
            used += len(m["name"]) + 5
            Chip(line, m["name"], m["id"] == self.mech, lambda on, k=m["id"]: self.set_mech(k), T.GOLD).pack(
                side="left", padx=(0, 4))
        Chip(line, "★ Niche", self.mech == NICHE, lambda on: self.set_mech(NICHE), T.CYAN).pack(side="left", padx=(0, 4))
        cv = self.card_values()
        if self.mech == NICHE:
            _lbl(self.body, "Lesser-known strategies from community trees and guides - fewer people run them, so their "
                            "markets are often less crowded.", T.DIM, 8, anchor="w", justify="left",
                 wraplength=560).pack(fill="x", padx=12, pady=(8, 0))
            for st in G.niche():
                self._strategy_card(G.BY_ID[st["mechanic"]], st, maps, cv, title=f"{G.BY_ID[st['mechanic']]['name']}"
                                                                                   f" - {st['name']}")
            return
        mech = G.BY_ID[self.mech]
        syn = self._card(f"{mech['name']} pairs with")
        for s in mech["synergies"]:
            r = tk.Frame(syn, bg=T.GLASS2)
            r.pack(fill="x", pady=1)
            other = G.BY_ID.get(s["with"])
            nm = _lbl(r, other["name"] if other else s["with"], T.GOLD, 9, True, cursor="hand2")
            nm.pack(side="left", anchor="n")
            nm.bind("<Button-1>", lambda e, k=s["with"]: self.set_mech(k) if k in G.BY_ID else None)
            _lbl(r, s["why"], T.TEXT, 8, anchor="w", justify="left", wraplength=440).pack(side="left", padx=8,
                                                                                          fill="x")
        for st in mech["strategies"]:
            self._strategy_card(mech, st, maps, cv)

    def _strategy_card(self, mech, st, maps, cv, title=None):
        c = self._card(title or st["name"])
        badges = tk.Frame(c, bg=T.GLASS2)
        badges.pack(fill="x", pady=(0, 4))
        _lbl(badges, G.TIERS.get(st.get("tier"), ""), getattr(T, TIER_COLOR.get(st.get("tier"), "GOLD")), 8,
             True).pack(side="left")
        if st.get("niche"):
            _lbl(badges, "★ niche", T.CYAN, 8, True).pack(side="left", padx=(8, 0))
        if st.get("threads"):
            _lbl(badges, "Threads: " + st["threads"], T.MUTED, 8).pack(side="left", padx=(10, 0))
        _lbl(c, st["summary"], T.TEXT, 9, anchor="w", justify="left", wraplength=540).pack(fill="x")
        for step in st["how"]:
            _lbl(c, "•  " + step, T.MUTED, 8, anchor="w", justify="left", wraplength=530).pack(fill="x", padx=(6, 0))
        if maps:
            _lbl(c, "Best maps for it", T.GOLD, 8, True, anchor="w").pack(fill="x", pady=(6, 1))
            for m, score, why in G.best_maps(maps, st, cv, n=5):
                r = tk.Frame(c, bg=T.GLASS2, cursor="hand2")
                r.pack(fill="x")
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
        _lbl(row, "your picks saved" if n_alloc else "full 150-point tree", T.DIM, 8).pack(side="left", padx=8)
        tr = self.tracker()
        if tr is not None:
            on = tr.strategy == st["id"]
            Button(row, "● Tracking" if on else "Track this", lambda: self.track(st["id"]), kind="glass", height=26,
                   size=8, color=T.EMERALD if on else None).pack(side="right")
            line = self.stats_line(tr.stats(st["id"], self.cost(st["id"])))
            if line:
                _lbl(row, line, T.TEXT, 8).pack(side="right", padx=8)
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

    # maps --------------------------------------------------------------------------------------------------------
    def show_map(self, name):
        self.open_map = name
        self.filters = set()
        if self.view != "maps":
            self.set_view("maps")
        else:
            self.rebuild(force=True)

    def set_sort(self, k):
        self.sort = self.app.cfg["atlas_sort"] = k
        self.rebuild()

    def toggle_filter(self, f, on):
        (self.filters.add if on else self.filters.discard)(f)
        self.rebuild()

    def _maps_view(self, maps):
        top = tk.Frame(self.body, bg=T.GLASS)
        top.pack(fill="x", padx=12, pady=(4, 0))
        _lbl(top, "Sort", T.MUTED, 8).pack(side="left", padx=(0, 4))
        for k, label in SORTS:
            Chip(top, label, k == self.sort, lambda on, k=k: self.set_sort(k), T.GOLD).pack(side="left", padx=(0, 4))
        flt = tk.Frame(self.body, bg=T.GLASS)
        flt.pack(fill="x", padx=12, pady=(4, 2))
        _lbl(flt, "Only", T.MUTED, 8).pack(side="left", padx=(0, 4))
        for f in FILTERS:
            Chip(flt, G.TAGS[f], f in self.filters, lambda on, f=f: self.toggle_filter(f, on), T.CYAN).pack(
                side="left", padx=(0, 3))
        if not maps:
            _lbl(self.body, "Map data is loading (Maps of Exile) ...", T.DIM, 9).pack(pady=20)
            return
        cv = self.card_values()
        rows = map_rows(maps, self.sort, self.filters, cv)
        _lbl(self.body, f"{len(rows)} atlas maps  ·  ratings 0-10 from Maps of Exile (the map itself, before map mods "
                        "and mechanics)", T.DIM, 7, anchor="w").pack(fill="x", padx=12, pady=(2, 2))
        lst = card(self.body)
        lst.pack(fill="x", padx=10)
        inner = tk.Frame(lst, bg=T.GLASS2)
        inner.pack(fill="x", padx=8, pady=6)
        for m in rows:
            self._map_row(inner, m, cv)

    def _map_row(self, parent, m, cv):
        r = tk.Frame(parent, bg=T.GLASS2, cursor="hand2")
        r.pack(fill="x", pady=1)
        nm = _lbl(r, m["name"], T.GOLD if m["name"] == self.open_map else T.TEXT, 9, True, width=18, anchor="w")
        nm.pack(side="left")
        rt = m.get("rating") or {}
        parts = [nm]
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
        if m["name"] == self.open_map:
            self._map_detail(parent, m, cv)

    def _toggle_map(self, name):
        self.open_map = None if self.open_map == name else name
        self.rebuild()

    def _map_detail(self, parent, m, cv):
        d = tk.Frame(parent, bg=T.GLASS3)
        d.pack(fill="x", padx=(12, 2), pady=(0, 4))
        lv = m.get("levels") or []
        if lv:
            _lbl(d, "Area level " + "-".join(str(x) for x in (lv[0], lv[-1]) if x) if len(lv) > 1 else f"Area level {lv[0]}",
                 T.DIM, 8, anchor="w").pack(fill="x", padx=8, pady=(4, 0))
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
            r = tk.Frame(d, bg=T.GLASS3)
            r.pack(fill="x", padx=8, pady=(4, 6))
            _lbl(r, "Suits:", T.GOLD, 8, True).pack(side="left")
            for st in good:
                a = _lbl(r, f"{G.BY_ID[st['mechanic']]['name']} - {st['name']}", T.CYAN, 8, cursor="hand2")
                a.pack(side="left", padx=4)
                a.bind("<Button-1>", lambda e, k=st["mechanic"]: self.set_mech(k))

    # tracker -----------------------------------------------------------------------------------------------------
    def tracker(self):
        return self.app.__dict__.get("tracker")

    def cost(self, sid):
        try:
            return float((self.app.cfg.get("tracker_cost") or {}).get(sid) or 0)
        except (TypeError, ValueError):
            return 0.0

    def div_rate(self):
        st = getattr(self.eng, "ninja", None) if self.eng else None
        rates = getattr(st, "rates", None) if st is not None else None
        return (rates or {}).get("divine") if isinstance(rates, dict) else None

    def money(self, chaos):
        d = self.div_rate()
        return f"{chaos / d:.2f} div" if d else f"{chaos:.0f}c"

    def stats_line(self, s):
        if not s["maps"]:
            return ""
        return (f"{s['maps']} maps  ·  {self.money(s['per_map'])}/map  ·  "
                + (f"{self.money(s['per_hour_session'])}/h" if s["per_hour_session"] else "-/h"))

    def track(self, sid):
        tr = self.tracker()
        if tr is None:
            return
        tr.set_strategy(None if tr.strategy == sid else sid)
        trade = self.app.__dict__.get("trade")
        if trade is not None and tr.strategy and not trade.__dict__.get("tail"):
            self.app.status(trade.start(), "info")
        self._redraw_keep()

    def _redraw_keep(self):
        y = self.scroll.__dict__.get("cv")
        pos = y.yview()[0] if y is not None and hasattr(y, "yview") else None
        self._drawn = None
        self.rebuild()
        if pos is not None:
            def back():
                try:
                    y.yview_moveto(pos)
                except Exception:
                    pass
            self.after_idle(back)

    def tracker_updated(self):
        if shown(self) and (self.view == "tracker" or self.view == "strategies"):
            self._redraw_keep()

    def _live(self):
        """Once a second while the Tracker view shows a map in progress (nothing runs otherwise)."""
        self._tick = None
        tr = self.tracker()
        lbl = self.__dict__.get("_live_lbl")
        if tr is None or lbl is None or not shown(self) or self.view != "tracker" or tr.since is None:
            return
        try:
            lbl.configure(text=fmt_secs(tr.live_secs()))
        except tk.TclError:
            return
        self._tick = self.after(1000, self._live)

    def _add_manual(self, var):
        tr = self.tracker()
        txt = var.get().strip().lower().replace(",", ".")
        mult = 1.0
        if txt.endswith("div") or txt.endswith("d"):
            mult = self.div_rate() or 0.0
            txt = txt.rstrip("div").strip()
        txt = txt.rstrip("c").strip()
        try:
            chaos = float(txt) * mult
        except ValueError:
            self.app.status("Type a value like 50, 50c or 1.5div", "info")
            return
        if tr is not None and tr.loot("added by hand", chaos, manual=True):
            var.set("")
        else:
            self.app.status("No map run to add it to - enter a map first", "info")

    def _set_cost(self, sid, var):
        try:
            v = float(var.get().strip().rstrip("c") or 0)
        except ValueError:
            return
        self.app.cfg.setdefault("tracker_cost", {})[sid] = v
        save_config(self.app.cfg)

    def _tracker_view(self, maps):
        tr = self.tracker()
        if tr is None:
            _lbl(self.body, "The map tracker starts with the app.", T.DIM, 9).pack(pady=20)
            return
        trade = self.app.__dict__.get("trade")
        reading = trade is not None and trade.__dict__.get("tail") is not None
        c = self._card("Now")
        top = tk.Frame(c, bg=T.GLASS2)
        top.pack(fill="x")
        st = G.STRATEGIES.get(tr.strategy)
        _lbl(top, "Counting for:", T.MUTED, 8).pack(side="left")
        _lbl(top, f"{G.BY_ID[st['mechanic']]['name']} - {st['name']}" if st else "no strategy - press Track this on one",
             T.GOLD if st else T.DIM, 9, True).pack(side="left", padx=6)
        r = tr.cur
        row = tk.Frame(c, bg=T.GLASS2)
        row.pack(fill="x", pady=(6, 0))
        if r is not None:
            _lbl(row, r.get("name") or "map", T.TEXT, 10, True).pack(side="left")
            _lbl(row, f"T{max(1, r['level'] - 67)}" if r.get("level") else "", T.DIM, 8).pack(side="left", padx=4)
            self._live_lbl = _lbl(row, fmt_secs(tr.live_secs()), T.EMERALD if tr.since is not None else T.MUTED, 9)
            self._live_lbl.pack(side="left", padx=8)
            _lbl(row, f"loot {self.money(sum(x['chaos'] for x in r['loot']))}", T.TEXT, 9).pack(side="left", padx=4)
            Button(row, "Done with map", tr.finish, kind="glass", height=24, size=8).pack(side="right")
        else:
            self._live_lbl = None
            _lbl(row, "Enter a map - the tracker starts by itself." if reading else
                 "Client.txt is not being read yet: start the game (or set its path in Settings).", T.DIM, 8).pack(
                side="left")
        opts = tk.Frame(c, bg=T.GLASS2)
        opts.pack(fill="x", pady=(8, 0))
        Chip(opts, "Count price checks as loot", tr.log_checks, lambda on: tr.set_log_checks(on), T.GOLD).pack(
            side="left")
        var = tk.StringVar()
        e = make_entry(opts, var, width=9)
        e.pack(side="right")
        e.bind("<Return>", lambda ev: self._add_manual(var))
        if hasattr(self.app, "bind_entry"):
            self.app.bind_entry(e)
        Button(opts, "+ add", lambda: self._add_manual(var), kind="glass", height=22, size=8).pack(side="right",
                                                                                                padx=4)
        _lbl(c, "Price-check what you pick up during the map or in the hideout after it (15 minutes) and it counts "
                "for that map: price x stack. Currency you did not check can be added by hand (50, 50c, 1.5div). "
                "Time comes from the game's log; the stash is never read.", T.DIM, 7, anchor="w", justify="left",
             wraplength=540).pack(fill="x", pady=(6, 0))
        if tr.since is not None and self._tick is None:
            self._tick = self.after(1000, self._live)

        per = tr.by_strategy({sid: self.cost(sid) for sid in G.STRATEGIES})
        t = self._card("Per strategy")
        if not per:
            _lbl(t, "No maps tracked yet.", T.DIM, 8, anchor="w").pack(fill="x")
        hdr = tk.Frame(t, bg=T.GLASS2)
        hdr.pack(fill="x") if per else None
        for txt, w in (("Strategy", 26), ("Maps", 5), ("Avg time", 8), ("/map", 9), ("/h maps", 9), ("/h session", 9),
                       ("cost c", 6)):
            _lbl(hdr, txt, T.MUTED, 8, width=w, anchor="w").pack(side="left")
        for sid, s in sorted(per.items(), key=lambda kv: -kv[1]["per_hour_session"]):
            st = G.STRATEGIES.get(sid)
            rw = tk.Frame(t, bg=T.GLASS2)
            rw.pack(fill="x", pady=1)
            _lbl(rw, (st["name"] if st else "no strategy")[:30], T.GOLD if sid == tr.strategy else T.TEXT, 8,
                 width=26, anchor="w").pack(side="left")
            for txt, w in ((str(s["maps"]), 5), (fmt_secs(s["secs"] / max(1, s["maps"])), 8),
                           (self.money(s["per_map"]), 9), (self.money(s["per_hour"]), 9),
                           (self.money(s["per_hour_session"]), 9)):
                _lbl(rw, txt, T.TEXT, 8, width=w, anchor="w").pack(side="left")
            if st:
                cv = tk.StringVar(value=f"{self.cost(sid):g}" if self.cost(sid) else "")
                ce = make_entry(rw, cv, width=5, size=8)
                ce.pack(side="left")
                ce.bind("<FocusOut>", lambda ev, k=sid, v=cv: self._set_cost(k, v))
                ce.bind("<Return>", lambda ev, k=sid, v=cv: (self._set_cost(k, v), self._redraw_keep()))
                if hasattr(self.app, "bind_entry"):
                    self.app.bind_entry(ce)
        if per:
            _lbl(t, "/h maps = loot over time inside maps; /h session also counts the hideout time between maps "
                    "(breaks over 10 minutes are left out). Cost per map (maps, threads) is taken off.", T.DIM, 7,
                 anchor="w", justify="left", wraplength=540).pack(fill="x", pady=(4, 0))

        runs = list(reversed(tr.runs[-15:]))
        if runs:
            rc = self._card("Recent maps")
            for r in runs:
                rw = tk.Frame(rc, bg=T.GLASS2, cursor="hand2")
                rw.pack(fill="x", pady=1)
                st = G.STRATEGIES.get(r.get("strategy"))
                parts = [_lbl(rw, r.get("name") or "map", T.TEXT, 8, True, width=18, anchor="w"),
                         _lbl(rw, fmt_secs(tr.live_secs(r)), T.MUTED, 8, width=8, anchor="w"),
                         _lbl(rw, self.money(sum(x["chaos"] for x in r["loot"])), T.TEXT, 8, width=10, anchor="w"),
                         _lbl(rw, f"{len(r['loot'])} item" + ("" if len(r["loot"]) == 1 else "s"), T.DIM, 8, width=8,
                              anchor="w"),
                         _lbl(rw, st["name"] if st else "", T.DIM, 7, anchor="w")]
                for w in parts:
                    w.pack(side="left")
                x = _lbl(rw, "✕", T.DIM, 8, cursor="hand2")
                x.pack(side="right")
                x.bind("<Button-1>", lambda ev, k=r["id"]: tr.remove_run(k))
                for w in [rw] + parts:
                    w.bind("<Button-1>", lambda ev, k=r["id"]: self._toggle_run(k))
                if self.open_run == r["id"]:
                    d = tk.Frame(rc, bg=T.GLASS3)
                    d.pack(fill="x", padx=(12, 2), pady=(0, 4))
                    if not r["loot"]:
                        _lbl(d, "Nothing counted for this map.", T.DIM, 8, anchor="w").pack(fill="x", padx=6)
                    for i, it in enumerate(r["loot"]):
                        li = tk.Frame(d, bg=T.GLASS3)
                        li.pack(fill="x", padx=6)
                        _lbl(li, it["name"], T.TEXT, 8, anchor="w").pack(side="left")
                        _lbl(li, self.money(it["chaos"]), T.MUTED, 8).pack(side="left", padx=8)
                        rm = _lbl(li, "✕", T.DIM, 8, cursor="hand2")
                        rm.pack(side="right")
                        rm.bind("<Button-1>", lambda ev, k=r["id"], j=i: tr.remove_loot(k, j))

    def _toggle_run(self, rid):
        self.open_run = None if self.open_run == rid else rid
        self.rebuild()
