"""Map Scry Intel: which map is worth scrying for divination cards."""
from __future__ import annotations

import threading
import tkinter as tk

from .. import scry
from ..config import save_config
from ..ninja import key
from . import theme as T
from .widgets import Chip, RowTable, TrendGraph, card, make_entry


def _lbl(parent, text="", fg=T.TEXT, size=9, bold=False, bg=None, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=bg or parent.cget("bg"),
                    font=(T.FONT, size, "bold" if bold else "normal"), **kw)


class ScryTab(tk.Frame):
    SORTS = {"Total value": lambda m: -m["total"], "Top card": lambda m: -m["top"]["chaos"],
             "# cards": lambda m: -m["count"]}

    def __init__(self, app, parent):
        super().__init__(parent, bg=T.GLASS)
        self.app = app
        self.maps, self.anywhere = [], []
        self.sort = "Total value"
        self.min_value = float(app.cfg.get("scry_min_card_value", 5))
        self.query = ""
        self.sel_map = None
        pad = {"padx": 10}

        bar = tk.Frame(self, bg=T.GLASS)
        bar.pack(fill="x", pady=(8, 2), **pad)
        _lbl(bar, "SORT", T.DIM, 8, True).pack(side="left", padx=(0, 6))
        self.sort_chips = []
        for name in self.SORTS:
            c = Chip(bar, name, name == self.sort, None, T.GOLD)
            c.unbind("<Button-1>")
            c.bind("<Button-1>", lambda e, n=name, c=c: self._set_sort(n, c))
            c.pack(side="left", padx=2)
            self.sort_chips.append(c)
        refresh = tk.Label(bar, text="\u21bb", fg=T.MUTED, bg=T.GLASS, font=(T.FONT, 12), cursor="hand2")
        refresh.bind("<Enter>", lambda e: refresh.configure(fg=T.GOLD_HI))
        refresh.bind("<Leave>", lambda e: refresh.configure(fg=T.MUTED))
        refresh.pack(side="right", padx=6)
        refresh.bind("<Button-1>", lambda e: self.load(force=True))
        self.search = tk.StringVar()
        ent = make_entry(bar, self.search, width=14)
        ent.configure(bg=T.GLASS2)
        ent.pack(side="right", ipady=3)
        app.bind_entry(ent)
        _lbl(bar, "\u2315", T.MUTED, 11).pack(side="right", padx=(0, 4))
        self.search.trace_add("write", lambda *a: self._q())

        bar2 = tk.Frame(self, bg=T.GLASS)
        bar2.pack(fill="x", pady=(2, 4), **pad)
        _lbl(bar2, "COUNT CARDS WORTH", T.DIM, 8, True).pack(side="left", padx=(0, 6))
        self.min_chips = []
        for v in (2, 5, 20, 50, 150):
            c = Chip(bar2, f"\u2265 {v}c", v == self.min_value, None, T.GOLD)
            c.unbind("<Button-1>")
            c.bind("<Button-1>", lambda e, v=v, c=c: self._set_min(v, c))
            c.pack(side="left", padx=2)
            self.min_chips.append(c)

        cols = [dict(key="map", title="MAP", w=170), dict(key="grade", title="VALUE", w=52, kind="grade", color_key="gcol"),
                dict(key="layout", title="LAYOUT", w=56, kind="grade", color_key="lcol"),
                dict(key="total", title="TOTAL", w=76, kind="num", anchor="e"),
                dict(key="top", title="TOP CARD", w=160), dict(key="count", title="#", w=28, anchor="e")]
        self.maps_table = RowTable(self, cols, row_h=28, on_select=self._pick_map, height=210)
        self.maps_table.pack(fill="x", pady=2, **pad)

        head = tk.Frame(self, bg=T.GLASS)
        head.pack(fill="x", pady=(6, 2), **pad)
        self.sel_title = _lbl(head, "Select a map", T.TEXT, 12, True)
        self.sel_title.configure(font=(T.DISPLAY, 13, "bold"))
        self.sel_title.pack(side="left")
        self.layout_btn = tk.Label(head, text="Layout: - (click to grade)", fg=T.MUTED, bg=T.GLASS2,
                                   font=(T.FONT, 8, "bold"), padx=10, pady=3, cursor="hand2",
                                   highlightbackground=T.EDGE, highlightthickness=1)
        self.layout_btn.pack(side="right")
        self.layout_btn.bind("<Button-1>", lambda e: self._cycle_layout())
        self.any_chip = Chip(head, "Show unrestricted cards", False, self._toggle_any, T.VIOLET)
        self.any_chip.pack(side="right", padx=6)

        ccols = [dict(key="name", title="CARD", w=200, kind="item"),
                 dict(key="chaos_m", title="CHAOS", w=92, kind="money"),
                 dict(key="div_m", title="DIVINE", w=88, kind="money"),
                 dict(key="chg", title="7D", w=72, kind="pct"), dict(key="series", title="TREND", w=84, kind="spark")]
        self.cards_table = RowTable(self, ccols, row_h=30, on_select=self._pick_card, height=170, icons=app.icons,
                                    on_hover=lambda i, row: self.app.flyout.show_card(row["name"]))
        self.cards_table.pack(fill="x", pady=2, **pad)
        gw = card(self)
        gw.pack(fill="x", pady=(4, 4), **pad)
        self.graph = TrendGraph(gw, app.anim, width=560, height=120)
        self.graph.pack(fill="x", padx=2, pady=2)
        self.graph.clear("Select a card to see its trend")
        self.note = _lbl(self, "", T.DIM, 8, anchor="w", justify="left", wraplength=540)
        self.note.pack(fill="x", padx=12, pady=(0, 8))

    @property
    def store(self):
        return self.app.engine.ninja if self.app.engine else None

    @property
    def drops(self):
        return self.app.engine.drops if self.app.engine else {}

    @property
    def _error(self):
        return getattr(self.app.engine, "drops_error", None) if self.app.engine else None

    @property
    def _loading(self):
        return bool(self.app.engine and getattr(self.app.engine, "_drops_busy", False))

    # -- data -------------------------------------------------------------------------------
    def on_show(self):
        if self.app.engine:
            self.app.engine.load_drops_async()
        self.rebuild()

    def data_updated(self):
        if self.winfo_ismapped():
            self.rebuild()

    def load(self, force=False):
        if self.app.engine:
            self.note.configure(text="Loading card drop data from poewiki.net...")
            self.app.engine.load_drops_async(force)

    def _prices(self):
        st = self.store
        return {key(i["name"]): i for i in (st.lists.get("DivinationCard", []) if st else [])}

    def rebuild(self):
        prices = self._prices()
        if not self.drops or not prices:
            self.maps_table.set_rows([])
            if self._loading:
                self.note.configure(text="Loading card drop data...")
            elif self._error and not self.drops:
                self.note.configure(text=f"Drop data unavailable: {self._error}. The Cards tab still works.")
            else:
                self.note.configure(text="Waiting for poe.ninja card prices...")
            return
        self.maps, self.anywhere = scry.build_map_table(self.drops, prices, self.min_value)
        grades = self.app.cfg.setdefault("layout_grades", {})
        rows = []
        q = self.query
        for m in sorted(self.maps, key=self.SORTS[self.sort]):
            if q and q not in m["map"].lower() and not any(q in c["name"].lower() for c in m["cards"]):
                continue
            lg = grades.get(m["map"])
            rows.append({"_id": m["map"], "map": m["map"], "grade": m["grade"], "gcol": scry.GRADE_COLORS[m["grade"]],
                         "layout": lg or "-", "lcol": scry.GRADE_COLORS.get(lg or "-"),
                         "total": T.fmt_chaos(m["total"]), "top": f"{m['top']['name']} ({T.fmt_chaos(m['top']['chaos'])})",
                         "count": m["count"], "_map": m})
        self.maps_table.set_rows(rows, keep_selection=True)
        msg = (f"{len(self.maps)} maps have restricted cards worth \u2265 {self.min_value:g}c. "
               "VALUE grade = percentile of total restricted-card value. LAYOUT grades are yours - click to set.")
        if self._error:
            msg = self._error + ". " + msg
        self.note.configure(text=msg + " Cards that drop in any map are under 'Show unrestricted cards'.")
        if self.sel_map:
            self._show_cards()

    # -- interaction ----------------------------------------------------------------------------
    def _set_sort(self, name, chip):
        for c in self.sort_chips:
            c.on = c is chip
            c._style()
        self.sort = name
        self.rebuild()

    def _set_min(self, v, chip):
        for c in self.min_chips:
            c.on = c is chip
            c._style()
        self.min_value = v
        self.app.cfg["scry_min_card_value"] = v
        self.rebuild()

    def _q(self):
        self.query = self.search.get().strip().lower()
        self.rebuild()

    def _pick_map(self, i, row):
        self.sel_map = row["_map"]
        self.any_chip.on = False
        self.any_chip._style()
        self._show_cards()

    def _toggle_any(self, on):
        self._show_cards()

    def _show_cards(self):
        if self.any_chip.on:
            cards, title = self.anywhere, "Cards that drop in any map"
        elif self.sel_map:
            cards, title = self.sel_map["cards"], self.sel_map["map"]
        else:
            return
        self.sel_title.configure(text=title)
        g = self.app.cfg.get("layout_grades", {}).get(self.sel_map["map"]) if self.sel_map else None
        self.layout_btn.configure(text=f"Layout: {g or '-'} (click to grade)",
                                  fg=scry.GRADE_COLORS.get(g or "-", T.MUTED))
        eng = self.app.engine
        div = eng.ninja.chaos_per_div()
        ci, di = eng.currency_icon("chaos"), eng.currency_icon("divine")
        fallback = eng.card_icon()
        rows = [{"_id": c["name"], "name": c["name"], "icon": (self.store.card(c["name"]) or {}).get("icon"),
                 "icon_fallback": fallback,
                 "chaos_m": (T.fmt_amount(c["chaos"]), ci),
                 "div_m": (T.fmt_amount(c["chaos"] / div, True), di) if div else None,
                 "chg": c.get("change"), "series": c.get("series"), "_card": c} for c in cards]
        self.cards_table.set_rows(rows)
        if rows:
            self.cards_table.select(0)

    def _pick_card(self, i, row):
        c = row["_card"]
        self.app.flyout.show_card(c["name"], pin=True)
        if c.get("series"):
            self.graph.set_data(c["series"], ("7 days ago", "now"), title=f"{c['name']} \u00b7 poe.ninja", kind="trend")
        else:
            self.graph.clear("No 7-day history for this card")

    def _cycle_layout(self):
        if not self.sel_map:
            return
        grades = self.app.cfg.setdefault("layout_grades", {})
        order = ["-"] + scry.GRADES
        cur = grades.get(self.sel_map["map"], "-")
        nxt = order[(order.index(cur) + 1) % len(order)]
        if nxt == "-":
            grades.pop(self.sel_map["map"], None)
        else:
            grades[self.sel_map["map"]] = nxt
        save_config(self.app.cfg)
        self.rebuild()
        self._show_cards()
