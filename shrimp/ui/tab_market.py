"""Economy tab (ticker + any poe.ninja category) and Divination Cards tab - with the real item icons,
prices in both chaos and divine (each followed by its icon), and the card fly-out."""
from __future__ import annotations

import threading
import time
import tkinter as tk
from tkinter import ttk

from .. import ninja as nj
from . import theme as T
from .fx import Button, Chip
from .graphmodel import smooth_samples
from .widgets import RowTable, TrendGraph, card, make_entry, shown


def _lbl(parent, text="", fg=T.TEXT, size=9, bold=False, bg=None, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=bg or parent.cget("bg"),
                    font=(T.FONT, size, "bold" if bold else "normal"), **kw)


class Ticker(tk.Canvas):
    """Divine / Exalted / Stacked Deck tiles with the real icons and animated sparklines."""
    H = 84

    def __init__(self, master, app):
        super().__init__(master, height=self.H, bg=T.GLASS, highlightthickness=0, bd=0)
        self.app, self.entries = app, []
        self._t0 = 0.0
        self._reveal = 1.0
        self._refs = []
        self.bind("<Configure>", lambda e: self.redraw())
        app.anim.add(self._tick)

    def set_entries(self, entries):
        self.entries = entries
        self._t0 = time.time()
        self._reveal = 0.0 if self.app.anim.enabled else 1.0
        self.redraw()

    def _tick(self, now):
        if self._reveal < 1.0 and shown(self):
            self._reveal = min(1.0, (now - self._t0) / 1.0)
            self.redraw()

    def _face(self, w, h, accent):
        """Rounded glass tile (cached: the reveal animation redraws often, the face only changes with size)."""
        key = (w, h, accent)
        cache = self.__dict__.setdefault("_faces", {})
        if key not in cache:
            from .fx import to_photo
            from . import gfx
            if len(cache) > 12:
                cache.clear()
            cache[key] = to_photo(gfx.card_img(w, h, T.GLASS2, T.GLASS, accent=accent))
        return cache[key]

    def _icon_ready(self):
        if not self.__dict__.get("_icon_job"):                  # icons arrive in bursts: one redraw for all
            self._icon_job = self.after(60, self._icon_redraw)

    def _icon_redraw(self):
        self._icon_job = None
        self.redraw()

    def redraw(self):
        self.delete("all")
        self._refs = []
        W = max(self.winfo_width(), 300)
        if not self.entries:
            self.create_text(W / 2, self.H / 2, text="Waiting for poe.ninja...", fill=T.DIM, font=(T.FONT, 9))
            return
        n = len(self.entries)
        tw = (W - 8 * (n + 1)) / n
        ease = T.ease_out_cubic(self._reveal)
        eng = self.app.engine
        ci = eng.currency_icon("chaos") if eng else None
        for i, e in enumerate(self.entries):
            x0 = 8 + i * (tw + 8)
            y0, y1 = 6, self.H - 6
            col = T.trend_color(e.get("change"))
            face = self._face(int(tw), int(y1 - y0), col)
            if face is not None:
                self.create_image(x0, y0, image=face, anchor="nw")
            else:
                self.create_rectangle(x0, y0, x0 + tw, y1, fill=T.GLASS2, outline=T.EDGE)
            ph = self.app.icons.photo(e.get("icon"), T.px(26), on_ready=self._icon_ready, lazy=True)
            tx = x0 + 12
            if ph is not None:
                self._refs.append(ph)
                self.create_image(x0 + 26, y0 + 20, image=ph)
                tx = x0 + 44
            self.create_text(tx, y0 + 12, text=e["label"], fill=T.MUTED, anchor="w", font=(T.DISPLAY, 11, "bold"))
            self.create_text(x0 + 12, y0 + 44, text=T.fmt_amount(e["chaos"]), fill=T.GOLD, anchor="w",
                             font=(T.FONT, 14, "bold"))
            cph = self.app.icons.photo(ci, T.px(18), on_ready=self._icon_ready, lazy=True) if ci else None
            if cph is not None:
                self._refs.append(cph)
                self.create_image(x0 + 12 + 8 * len(T.fmt_amount(e["chaos"])) + 20, y0 + 45, image=cph)
            ch = e.get("change")
            if ch is not None:
                arrow = "\u25b2" if ch >= 0 else "\u25bc"
                self.create_text(x0 + 12, y1 - 10, text=f"{arrow} {abs(ch * ease):.1f}%  7d", fill=col, anchor="w",
                                 font=(T.FONT, 8, "bold"))
            s = e.get("series")
            if s and len(s) >= 2:
                sm = smooth_samples(s, 40)[:max(2, int(40 * ease))]
                lo, hi = min(s), max(s)
                span = (hi - lo) or 1
                sx, sy, sw, sh = x0 + tw * 0.56, y0 + 14, tw * 0.38, (y1 - y0) - 34
                pts = []
                for j, v in enumerate(sm):
                    pts += [sx + sw * j / 39, sy + sh - (v - lo) / span * sh]
                self.create_line(*pts, fill=T.blend(col, T.GLASS2, 0.78), width=5, capstyle="round", joinstyle="round")
                self.create_line(*pts, fill=col, width=1.8, capstyle="round", joinstyle="round")
                self.create_oval(pts[-2] - 2.5, pts[-1] - 2.5, pts[-2] + 2.5, pts[-1] + 2.5, fill=col, outline="")


class MarketTab(tk.Frame):
    def __init__(self, app, parent, mode="economy", info_extra=None, search_var=None):
        """info_extra(name) -> [text]: more facts for the line under the table (the Div cards tab adds drop maps).
        search_var: a search box owned by the parent (the Div cards tab shares one box between its views)."""
        super().__init__(parent, bg=T.GLASS)
        self.app, self.mode, self.info_extra = app, mode, info_extra
        self.type = "DivinationCard" if mode == "cards" else "Currency"
        self.min_value = 0.0
        self.query = ""
        self._loading = set()
        pad = {"padx": 10}
        if mode == "economy":
            self.ticker = Ticker(self, app)
            self.ticker.pack(fill="x", pady=(8, 2), **pad)
        bar = tk.Frame(self, bg=T.GLASS)
        bar.pack(fill="x", pady=(6, 4), **pad)
        if mode == "economy":
            self.combo = ttk.Combobox(bar, state="readonly", width=17, values=self._type_labels())
            self.combo.set(nj.TYPE_LABELS[self.type])
            self.combo.pack(side="left")
            self.combo.bind("<<ComboboxSelected>>", self._type_changed)
        else:
            _lbl(bar, "MIN VALUE", T.DIM, 8, True).pack(side="left", padx=(0, 6))
            self.chips = []
            for label, v in (("All", 0), ("\u2265 1c", 1), ("\u2265 10c", 10), ("\u2265 50c", 50), ("\u2265 200c", 200)):
                c = Chip(bar, label, v == 0, None, T.GOLD)
                c.unbind("<Button-1>")
                c.bind("<Button-1>", lambda e, v=v, c=c: self._set_min(v, c))
                c.pack(side="left", padx=2)
                self.chips.append(c)
        if search_var is not None:
            self.search = search_var
        else:
            self.search = tk.StringVar()
            ent = make_entry(bar, self.search, width=14)
            ent.configure(bg=T.GLASS2)
            ent.pack(side="right", ipady=3)
            app.bind_entry(ent)
            _lbl(bar, "⌕", T.MUTED, 11).pack(side="right", padx=(0, 4))
            refresh = tk.Label(bar, text="↻", fg=T.MUTED, bg=T.GLASS, font=(T.FONT, 12), cursor="hand2")
            refresh.bind("<Enter>", lambda e: refresh.configure(fg=T.GOLD_HI))
            refresh.bind("<Leave>", lambda e: refresh.configure(fg=T.MUTED))
            refresh.pack(side="right", padx=8)
            refresh.bind("<Button-1>", lambda e: self.force_refresh())
        self.search.trace_add("write", lambda *a: self._filter_changed())
        if mode == "cards":
            self.panel_btn = Button(bar, "\u2039 panel", self._toggle_panel, kind="glass", height=26,
                                    size=8, color=T.GOLD)
            self.panel_btn.pack(side="right", padx=6)

        item = dict(key="name", title="ITEM", w=210, kind="item")
        money_c = dict(key="chaos_m", title="CHAOS", w=96, kind="money")
        money_d = dict(key="div_m", title="DIVINE", w=92, kind="money")
        if mode == "cards":
            cols = [item, money_c, money_d, dict(key="stack", title="STACK", w=46, anchor="e", kind="text"),
                    dict(key="chg", title="7D", w=74, kind="pct"), dict(key="series", title="TREND", w=84, kind="spark")]
        else:
            cols = [item, money_c, money_d, dict(key="chg", title="7D", w=76, kind="pct"),
                    dict(key="series", title="TREND", w=92, kind="spark")]
        self.table = RowTable(self, cols, row_h=30, on_select=self._selected, height=250, icons=app.icons,
                              on_hover=self._hovered)
        self.table.pack(fill="both", expand=True, pady=2, **pad)
        self.on_wheel = None
        self.info = _lbl(self, "", T.MUTED, 8, anchor="w", justify="left", wraplength=540)
        self.info.pack(fill="x", padx=12)
        gw = card(self)
        gw.pack(fill="x", pady=(4, 6), **pad)
        self.graph = TrendGraph(gw, app.anim, width=560, height=140)
        self.graph.pack(fill="x", padx=2, pady=2)
        self.graph.clear("Select a row to see its 7-day trend")
        self.updated = _lbl(self, "", T.DIM, 8, anchor="w")
        self.updated.pack(fill="x", padx=12, pady=(0, 6))

    @property
    def store(self):
        return self.app.engine.ninja if self.app.engine else None

    def _types(self):
        """Categories to offer: those with data or not yet known to be empty (Threads / Scarabs come and go)."""
        st = self.store
        types = st.available_types() if st else list(nj.ALL_TYPES)
        return types if self.type in types else [self.type] + types

    def _type_labels(self):
        return [nj.TYPE_LABELS[t] for t in self._types()]

    def _refresh_combo(self):
        if self.mode != "economy":
            return
        labels = self._type_labels()
        if list(self.combo.cget("values")) != labels:
            self.combo.configure(values=labels)
        self.combo.set(nj.TYPE_LABELS[self.type])

    # -- data ------------------------------------------------------------------------------------
    def on_show(self):
        self._ensure()
        if self.type == "DivinationCard" and self.app.engine:
            self.app.engine.load_drops_async()
        self.rebuild()

    def data_updated(self):
        if shown(self):
            self.rebuild()

    def _ensure(self):
        st = self.store
        if not st or self.type in st.lists or self.type in self._loading:
            return
        self._loading.add(self.type)

        def run():
            try:
                st.ensure(self.type)
            finally:
                self._loading.discard(self.type)
                self.app.post(self.rebuild)
        threading.Thread(target=run, daemon=True).start()

    def force_refresh(self):
        st = self.store
        if not st:
            return
        self.updated.configure(text="Refreshing...")

        def run():
            st.load_type(self.type, force=True)
            if self.mode == "economy":
                st.refresh_core(force=True)
            self.app.post(self.rebuild)
        threading.Thread(target=run, daemon=True).start()

    def _type_changed(self, _e=None):
        label = self.combo.get()
        self.type = next((t for t in nj.ALL_TYPES if nj.TYPE_LABELS[t] == label), "Currency")
        self.graph.clear("Select a row to see its 7-day trend")
        self.info.configure(text="")
        self._ensure()
        if self.type == "DivinationCard" and self.app.engine:
            self.app.engine.load_drops_async()
        else:
            self.app.flyout.collapse_quietly()
        self.rebuild()

    def _set_min(self, v, chip):
        for c in self.chips:
            c.on = c is chip
            c._style()
        self.min_value = v
        self.rebuild()

    def _filter_changed(self):
        self.query = self.search.get().strip().lower()
        self.rebuild()

    def rebuild(self):
        st = self.store
        if not st:
            return
        if self.mode == "economy" and st.updated_at != getattr(self, "_tk_stamp", None):
            self.ticker.set_entries(st.ticker())
            self._tk_stamp = st.updated_at
        self._refresh_combo()
        items = st.lists.get(self.type)
        if items is None:
            self.table.set_rows([])
            if self.type in self._loading:
                msg = "Loading from poe.ninja..."
            elif self.type in nj.OPTIONAL_TYPES and st._recently_empty(self.type):
                msg = (f"poe.ninja has no {nj.TYPE_LABELS.get(self.type, self.type)} prices in this league right now "
                       "- pick another category.")
            else:
                msg = st.last_error or "Loading from poe.ninja..."
            self.updated.configure(text=msg)
            return
        eng = self.app.engine
        div = st.chaos_per_div()
        ci, di = eng.currency_icon("chaos"), eng.currency_icon("divine")
        fallback = eng.card_icon() if self._is_cards() else None
        rows = []
        for it in sorted(items, key=lambda i: -i["chaos"]):
            if it["chaos"] < self.min_value or (self.query and self.query not in it["name"].lower()):
                continue
            stack = it.get("stack")
            if not stack and self.mode == "cards":            # poe.ninja's exchange has none: the drop data does
                dc = (getattr(eng, "divcards", None) or {}).get("cards", {}).get(nj.key(it["name"]))
                stack = (dc or {}).get("stack")
            row = {"_id": it["name"], "name": it["name"], "icon": it.get("icon"), "icon_fallback": fallback,
                   "chaos_m": (T.fmt_amount(it["chaos"]), ci),
                   "div_m": (T.fmt_amount(it["chaos"] / div, True), di) if div else None,
                   "chg": it.get("change"), "series": it.get("series"), "_item": it}
            if self.mode == "cards":
                row["stack"] = f"{stack}" if stack else "-"
            rows.append(row)
        self.table.set_rows(rows[:400], keep_selection=True)
        stamp = time.strftime("%H:%M", time.localtime(st.updated_at)) if st.updated_at else "-"
        nxt = max(0, int(st.interval - (time.time() - st.updated_at) / 60)) if st.updated_at else 0
        self.updated.configure(
            text=f"poe.ninja \u00b7 {st.league or '?'} \u00b7 updated {stamp} \u00b7 next in ~{nxt} min"
                 + (f" \u00b7 1 divine = {div:,.0f} chaos" if div else ""))

    # -- selection / hover / card panel ----------------------------------------------------------------------
    def _is_cards(self):
        return self.type == "DivinationCard"

    def _hovered(self, i, row):
        if self._is_cards():
            self.app.flyout.show_card(row["name"])

    def _toggle_panel(self):
        self.app.flyout.toggle()
        self.panel_btn.configure(text="\u2039 panel" if self.app.flyout.collapsed else "\u203a panel")

    def _selected(self, i, row):
        it = row["_item"]
        st = self.store
        div = st.chaos_per_div() if st else 0
        bits = [it["name"]]
        if it.get("listings"):
            bits.append(f"{it['listings']:,.0f} listed")
        if it.get("reward") and not self._is_cards():
            bits.append(it["reward"][:120])
        if self.info_extra:
            bits += self.info_extra(it["name"])
        self.info.configure(text="  \u00b7  ".join(bits))
        if it.get("series"):
            self.graph.set_data(it["series"], ("7 days ago", "now"), title=f"{it['name']} \u00b7 poe.ninja", kind="trend")
        else:
            self.graph.clear("No 7-day history for this item")
        if self._is_cards():
            self.app.flyout.show_card(it["name"], pin=True)
            if self.mode == "cards":
                self.panel_btn.configure(text="\u203a panel")
