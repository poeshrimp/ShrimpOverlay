"""Trends tab: the items whose price moved most (24 hours / 7 days, up or down) and how the loot of each league
mechanic is moving - from poe.ninja's daily price series, nothing estimated."""
from __future__ import annotations

import threading
import time
import tkinter as tk
from tkinter import ttk

from .. import ninja as nj
from .. import gameicons, radar, trends
from . import theme as T
from .fx import Button, Chip
from .widgets import RowTable, TrendGraph, card, money, money_text, shown

ALL = "All categories"
MINS = (("≥ 5c", 5.0), ("≥ 50c", 50.0), ("≥ 1 div", "div"))


def _lbl(parent, text="", fg=T.TEXT, size=9, bold=False, bg=None, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=bg or parent.cget("bg"),
                    font=(T.FONT, size, "bold" if bold else "normal"), **kw)


class TrendsTab(tk.Frame):
    def _short(self, chaos):
        return money_text(self.app, chaos)

    def __init__(self, app, parent):
        super().__init__(parent, bg=T.GLASS)
        self.app = app
        cfg = app.cfg
        self.view = cfg.get("trends_view", "movers")
        self.period = cfg.get("trends_period", "24h")
        self.direction = "up"
        self.min_key = cfg.get("trends_min", MINS[0][0])
        self.mech_sort = cfg.get("trends_mech_sort", "7d")
        self.type = None
        self._loading = False
        self.chips = {}

        bar = tk.Frame(self, bg=T.GLASS)
        bar.pack(fill="x", padx=10, pady=(8, 2))
        self._group(bar, "view", (("movers", "Biggest movers"), ("mechanics", "Mechanics"), ("radar", "Radar")),
                    self.view, self._set_view)
        refresh = tk.Label(bar, text="↻", fg=T.MUTED, bg=T.GLASS, font=(T.FONT, 12), cursor="hand2")
        refresh.bind("<Enter>", lambda e: refresh.configure(fg=T.GOLD_HI))
        refresh.bind("<Leave>", lambda e: refresh.configure(fg=T.MUTED))
        refresh.bind("<Button-1>", lambda e: self.force_refresh())
        refresh.pack(side="right", padx=4)

        # second row: options of the current view
        self.opts = tk.Frame(self, bg=T.GLASS)
        self.opts.pack(fill="x", padx=10, pady=(2, 4))
        self.mover_opts = tk.Frame(self.opts, bg=T.GLASS)
        self._group(self.mover_opts, "period", (("24h", "24h"), ("7d", "7 days")), self.period, self._set_period)
        tk.Frame(self.mover_opts, bg=T.GLASS, width=8).pack(side="left")
        self._group(self.mover_opts, "dir", (("up", "Rising"), ("down", "Falling")), self.direction, self._set_dir)
        tk.Frame(self.mover_opts, bg=T.GLASS, width=8).pack(side="left")
        self._group(self.mover_opts, "min", tuple((k, k) for k, _ in MINS), self.min_key, self._set_min)
        self.combo = ttk.Combobox(self.mover_opts, state="readonly", width=15, values=[ALL])
        self.combo.set(ALL)
        self.combo.pack(side="right")
        self.combo.bind("<<ComboboxSelected>>", self._type_changed)
        self.mech_opts = tk.Frame(self.opts, bg=T.GLASS)
        _lbl(self.mech_opts, "SORT", T.DIM, 8, True).pack(side="left", padx=(0, 6))
        self._group(self.mech_opts, "msort", (("7d", "Rising 7 days"), ("24h", "Rising 24h"), ("value", "Top drops")),
                    self.mech_sort, self._set_mech_sort)

        self.radar_kind = "all"
        self.radar_opts = tk.Frame(self.opts, bg=T.GLASS)
        self._group(self.radar_opts, "rkind", (("all", "All"),) + tuple(radar.KINDS.items()), self.radar_kind,
                    self._set_radar_kind)
        tk.Frame(self.radar_opts, bg=T.GLASS, width=8).pack(side="left")
        self._group(self.radar_opts, "rmin", tuple((k, k) for k, _ in MINS), self.min_key, self._set_min)
        self.radar_cols = [dict(key="name", title="ITEM", w=210, kind="item"),
                           dict(key="sig", title="SIGNAL", w=104, kind="text", color_key="sig_col"),
                           dict(key="price", title="PRICE", w=70, kind="money"),
                           dict(key="chg", title="24H", w=58, kind="pct"),
                           dict(key="series", title="7 DAYS", w=78, kind="spark")]
        self.mover_cols = [dict(key="name", title="ITEM", w=246, kind="item"),
                           dict(key="cat", title="CATEGORY", w=90, kind="text", muted=True),
                           dict(key="price", title="PRICE", w=78, kind="money"),
                           dict(key="chg", title="24H", w=66, kind="pct"),
                           dict(key="series", title="7 DAYS", w=84, kind="spark")]
        self.mech_cols = [dict(key="name", title="MECHANIC", w=158, kind="item"),
                          dict(key="top", title="MOST VALUABLE DROP", w=184, kind="text", muted=True),
                          dict(key="chg24", title="24H", w=56, kind="pct"),
                          dict(key="chg", title="7D", w=60, kind="pct"),
                          dict(key="series", title="7 DAYS", w=78, kind="spark")]
        self.table = RowTable(self, self.mover_cols, row_h=30, on_select=self._selected, height=300, icons=app.icons)
        self.table.pack(fill="both", expand=True, padx=10, pady=2)
        self.info = _lbl(self, "", T.MUTED, 8, anchor="w", justify="left", wraplength=560)
        self.info.pack(fill="x", padx=12)
        gw = card(self)
        gw.pack(fill="x", padx=10, pady=(4, 4))
        self.graph = TrendGraph(gw, app.anim, width=560, height=118)
        self.graph.pack(fill="x", padx=2, pady=2)
        self.graph.clear("Select a row to see its 7-day trend")
        self.actions = tk.Frame(self, bg=T.GLASS)               # Radar: monitor the selected item
        self.watch_btn = Button(self.actions, "Monitor", self._toggle_watch, kind="glass", height=24, size=8)
        self.watch_btn.pack(side="left")
        self.sel = None
        self.note = _lbl(self, "", T.DIM, 8, anchor="w", justify="left", wraplength=560)
        self.note.pack(fill="x", padx=12, pady=(0, 6))
        self._show_opts()

    # -- chip groups -----------------------------------------------------------------------------------------------
    def _group(self, parent, name, options, current, on_pick):
        chips = {}
        for value, text in options:
            c = Chip(parent, text, value == current, None, T.GOLD)
            c.unbind("<Button-1>")
            c.bind("<Button-1>", lambda e, v=value: on_pick(v))
            c.pack(side="left", padx=(0, 4))
            chips[value] = c
        self.chips[name] = chips

    def _mark(self, name, value):
        for v, c in self.chips[name].items():
            c.on = v == value
            c._style()

    def _set_view(self, v):
        self.view = self.app.cfg["trends_view"] = v
        self._mark("view", v)
        self._show_opts()
        self.graph.clear("Select a row to see its 7-day trend")
        self.info.configure(text="")
        self.rebuild()

    def _show_opts(self):
        frames = {"movers": self.mover_opts, "mechanics": self.mech_opts, "radar": self.radar_opts}
        for k, f in frames.items():
            if k != self.view:
                f.pack_forget()
        frames.get(self.view, self.mover_opts).pack(fill="x")
        self.table.cols = {"movers": self.mover_cols, "mechanics": self.mech_cols, "radar": self.radar_cols}.get(
            self.view, self.mover_cols)
        self.actions.pack_forget()
        self.sel = None

    def _set_period(self, v):
        self.period = self.app.cfg["trends_period"] = v
        self._mark("period", v)
        self.rebuild()

    def _set_dir(self, v):
        self.direction = v
        self._mark("dir", v)
        self.rebuild()

    def _set_min(self, v):
        self.min_key = self.app.cfg["trends_min"] = v
        self._mark("min", v)
        self._mark("rmin", v)
        self.rebuild()

    def _set_radar_kind(self, v):
        self.radar_kind = v
        self._mark("rkind", v)
        self.rebuild()

    # -- radar -----------------------------------------------------------------------------------------------------
    def watchlist(self):
        w = self.app.cfg.get("radar_watch")
        if not isinstance(w, list):
            w = self.app.cfg["radar_watch"] = []
        return w

    def _watched(self, typ, label):
        return next((e for e in self.watchlist() if e.get("type") == typ and e.get("label") == label), None)

    def _toggle_watch(self):
        if not self.sel:
            return
        typ, it = self.sel
        lbl = trends.label(it)
        e = self._watched(typ, lbl)
        if e:
            self.watchlist().remove(e)
        else:
            self.watchlist().append({"type": typ, "label": lbl, "chaos": it.get("chaos"), "ts": time.time()})
        self.rebuild()
        self._sync_watch_btn()

    def _sync_watch_btn(self):
        if self.sel:
            on = self._watched(self.sel[0], trends.label(self.sel[1])) is not None
            self.watch_btn.configure(text="Stop monitoring" if on else "Monitor")

    def radar_rows(self, lists):
        eng = self.app.engine
        then, ts = eng.market_then() if eng else ({}, None)
        rows = []
        for e in self.watchlist():
            it, ch = radar.watch_change(e, lists)
            if it is None:
                continue
            since = time.strftime("%d %b", time.localtime(e.get("ts") or 0))
            days = max(0, int((time.time() - (e.get("ts") or time.time())) // 86400))
            age = f"{days} d" if days else "today"
            rows.append({"_id": ("w", e["type"], e["label"]), "name": e["label"], "icon": it.get("icon"),
                         "sig": f"\u25c9 {ch:+.0f}% \u00b7 {age}" if ch is not None else "\u25c9 watching",
                         "sig_col": T.trend_color(ch or 0), "price": money(self.app, it["chaos"]),
                         "chg": trends.change_24h(it.get("series")), "series": it.get("series"), "_item": it,
                         "_type": e["type"], "_reason": f"Monitoring since {since} at {self._short(e.get('chaos') or 0)}"})
        kinds = None if self.radar_kind == "all" else {self.radar_kind}
        cols = {"shortage": T.GOLD, "spike": T.EMERALD, "dump": T.CORAL, "climb": T.CYAN}
        for s in radar.signals(lists, then, self._min_chaos(), kinds):
            it = s["item"]
            fallback = eng.card_icon() if s["type"] == "DivinationCard" and eng else None
            rows.append({"_id": (s["type"], trends.label(it)), "name": trends.label(it), "icon": it.get("icon"),
                         "icon_fallback": fallback,
                         "sig": radar.KINDS[s["kind"]] + ("" if s["confidence"] == "high" else " ?"),
                         "sig_col": cols[s["kind"]], "price": money(self.app, it["chaos"]),
                         "chg": trends.change_24h(it.get("series")), "series": it.get("series"), "_item": it,
                         "_type": s["type"], "_reason": f"{s['reason']} \u00b7 {s['confidence']} confidence"})
        return rows, ts

    def _set_mech_sort(self, v):
        self.mech_sort = self.app.cfg["trends_mech_sort"] = v
        self._mark("msort", v)
        self.rebuild()

    def _type_changed(self, _e=None):
        lbl = self.combo.get()
        self.type = next((t for t in nj.ALL_TYPES if nj.TYPE_LABELS[t] == lbl), None)
        self.rebuild()

    # -- data ------------------------------------------------------------------------------------------------------
    @property
    def store(self):
        return self.app.engine.ninja if self.app.engine else None

    def _missing(self):
        st = self.store
        return [t for t in nj.ALL_TYPES if st and t not in st.lists and not st._recently_empty(t)] if st else []

    def on_show(self):
        self._load_missing()
        self.rebuild()

    def data_updated(self):
        if shown(self):
            self.rebuild()

    def _load_missing(self, force=False):
        st = self.store
        todo = list(nj.ALL_TYPES) if force else self._missing()
        if not st or not todo or self._loading:
            return
        self._loading = True

        def run():
            try:
                for t in todo:
                    try:
                        st.load_type(t, force=force) if force else st.ensure(t)
                    except Exception:
                        pass
                    self.app.post(self.data_updated)
            finally:
                self._loading = False
                self.app.post(self.data_updated)
        threading.Thread(target=run, daemon=True, name="trends-load").start()

    def force_refresh(self):
        self.note.configure(text="Refreshing every category from poe.ninja...")
        self._load_missing(force=True)

    def _min_chaos(self):
        v = dict(MINS).get(self.min_key, 5.0)
        if v == "div":
            st = self.store
            return (st.chaos_per_div() if st else 0) or 150.0
        return v

    def rebuild(self):
        st = self.store
        if not st:
            return
        lists = dict(st.lists)
        labels = [ALL] + [nj.TYPE_LABELS[t] for t in nj.ALL_TYPES if lists.get(t)]
        if list(self.combo.cget("values")) != labels:
            self.combo.configure(values=labels)
        eng = self.app.engine
        radar_ts = None
        if self.view == "radar":
            rows, radar_ts = self.radar_rows(lists)
            self.table.set_rows(rows, keep_selection=True)
            empty = "Nothing unusual in the market right now." if lists else "Loading prices from poe.ninja..."
        elif self.view == "movers":
            self.mover_cols[3]["title"] = "24H" if self.period == "24h" else "7D"
            rows = []
            for r in trends.movers(lists, self.period, self.direction, self._min_chaos(),
                                   types={self.type} if self.type else None):
                it = r["item"]
                fallback = eng.card_icon() if r["type"] == "DivinationCard" and eng else None
                rows.append({"_id": (r["type"], trends.label(it)), "name": trends.label(it), "icon": it.get("icon"),
                             "icon_fallback": fallback, "cat": nj.TYPE_LABELS.get(r["type"], r["type"]),
                             "price": money(self.app, it["chaos"]), "chg": r["change"], "series": it.get("series"),
                             "_item": it, "_type": r["type"]})
            self.table.set_rows(rows, keep_selection=True)
            empty = "No item moved that way with these settings." if lists else "Loading prices from poe.ninja..."
        else:
            rows = []
            static = getattr(eng, "static", None) if eng else None
            for m in trends.mechanics(lists, sort=self.mech_sort):
                i0 = m["items"][0]
                top = f"{i0['name'][:22]}{'…' if len(i0['name']) > 22 else ''}  {self._short(i0['chaos'])}"
                rows.append({"_id": m["key"], "name": m["label"], "top": top, "chg24": m["change_24h"],
                             "icon": gameicons.mechanic(static, m["key"]) or i0.get("icon"),
                             "chg": m["change_7d"], "series": m["series"], "_mech": m})
            self.table.set_rows(rows, keep_selection=True)
            empty = "Loading prices from poe.ninja..."
        loading = len(self._missing())
        stamp = time.strftime("%H:%M", time.localtime(st.updated_at)) if st.updated_at else "-"
        if self.view == "radar":
            what = ("Shortage = fewer listed than ~24 h ago while the price holds; spike / dump = 20%+ in 24 h; "
                    "steady climb = up 4 days running. '?' = medium confidence"
                    + (f" · supply compared with {time.strftime('%H:%M', time.localtime(radar_ts))}" if radar_ts
                       else " · supply history builds up as the app runs (an hourly copy of poe.ninja's counts)"))
        elif self.view == "movers":
            what = ("Price change of single items" + (f" over the last {'24 hours' if self.period == '24h' else '7 days'}"
                    " · thin markets left out (under "
                    f"{trends.MIN_TRADED} traded or {trends.MIN_LISTINGS} listed)"))
        else:
            what = ("How the market for each mechanic's loot moves (price-weighted). "
                    "It says what the drops are worth now, not how many you get per hour.")
        self.note.configure(text=(f"{what} · poe.ninja {st.league or ''}, updated {stamp}"
                                  + (f" · loading {loading} more categories..." if loading else ""))
                            if rows else (empty if not loading else f"Loading {loading} categories from poe.ninja..."))

    # -- selection -------------------------------------------------------------------------------------------------
    def _selected(self, i, row):
        if "_mech" in row:
            m = row["_mech"]
            best = sorted((x for x in m["items"] if trends.change_7d(x) is not None and trends.liquid(x)),
                          key=lambda x: -trends.change_7d(x))
            up = ", ".join(f"{x['name']} {trends.change_7d(x):+.0f}%" for x in best[:3])
            top_n = min(5, m["n"])
            self.info.configure(text=f"{m['label']}: {m['n']} priced drop{'s' if m['n'] != 1 else ''} · "
                                     + (f"top {top_n} worth {self._short(m['top_value'])} together" if top_n > 1
                                        else f"worth {self._short(m['top_value'])}") + (f" · rising most: {up}" if up else ""))
            if m["series"]:
                self.graph.set_data(m["series"], ("7 days ago", "now"), title=f"{m['label']} loot index · today = 100",
                                    kind="trend", fmt=lambda v: f"{v:.0f}")
            else:
                self.graph.clear("No 7-day history for this mechanic's drops")
            return
        it = row["_item"]
        if self.view == "radar":
            self.sel = (row["_type"], it)
            self.actions.pack(fill="x", padx=12, pady=(2, 0), before=self.note)
            self._sync_watch_btn()
        bits = [trends.label(it), nj.TYPE_LABELS.get(row["_type"], row["_type"])]
        if row.get("_reason"):
            bits = [trends.label(it), row["_reason"]]
        if it.get("listings"):
            bits.append(f"{it['listings']:,.0f} listed")
        c24, c7 = trends.change_24h(it.get("series")), trends.change_7d(it)
        bits.append(" / ".join(x for x in ((f"24h {c24:+.1f}%" if c24 is not None else ""),
                                           (f"7d {c7:+.1f}%" if c7 is not None else "")) if x))
        self.info.configure(text="  ·  ".join(b for b in bits if b))
        if it.get("series"):
            self.graph.set_data(it["series"], ("7 days ago", "now"), title=f"{it['name']} · poe.ninja", kind="trend")
        else:
            self.graph.clear("No 7-day history for this item")
