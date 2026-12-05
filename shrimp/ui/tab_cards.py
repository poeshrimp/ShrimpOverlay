"""Div card explorer: which maps are worth running for divination cards (By map), and every card with its price,
trend and where it drops (By card). Data: divcards.py (drop weights, map pools) + poe.ninja prices."""
from __future__ import annotations

import tkinter as tk

from .. import divcards, icons
from ..ninja import key
from . import fx, gfx
from . import theme as T
from .fx import Chip
from .tab_market import MarketTab
from .widgets import ScrollFrame, make_entry

PAGE = 30                                 # map rows drawn at a time (more on "Show more")


def _lbl(parent, text="", fg=T.TEXT, size=9, bold=False, bg=None, font=None, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=bg or parent.cget("bg"),
                    font=font or (T.FONT, size, "bold" if bold else "normal"), **kw)


def fmt_value(chaos, div):
    """Card prices: divines from 1 divine up (as the game's economy thinks), chaos below."""
    if chaos is None:
        return "-"
    if div and chaos >= div:
        d = chaos / div
        return f"{d:,.0f} div" if d >= 100 else f"{d:,.1f} div"
    return f"{chaos:,.0f}c" if chaos >= 100 else f"{chaos:,.1f}c"


def level_text(levels):
    if not levels:
        return ""
    lo, hi = min(levels), max(levels)
    return f"lvl {lo}" if lo == hi else f"lvl {lo}–{hi}"


def rating_text(r):
    return "  ".join(f"{k} {r[k]:g}" for k in ("layout", "density", "boss") if k in (r or {}))


class DivCardTab(tk.Frame):
    def __init__(self, app, parent):
        super().__init__(parent, bg=T.GLASS)
        self.app = app
        self.view = app.cfg.get("cards_view", "map")
        self.query = ""
        self.shown = PAGE
        self.open_maps = set()
        self.result = None
        self._art = []                     # PhotoImage refs for the map list

        bar = tk.Frame(self, bg=T.GLASS)
        bar.pack(fill="x", padx=10, pady=(8, 4))
        self.view_chips = {}
        for v, label in (("map", "By map"), ("card", "By card")):
            c = Chip(bar, label, v == self.view, None, T.GOLD)
            c.unbind("<Button-1>")
            c.bind("<Button-1>", lambda e, v=v: self.set_view(v))
            c.pack(side="left", padx=(0, 4))
            self.view_chips[v] = c
        self.search = tk.StringVar()
        self.search_box = make_entry(bar, self.search, width=16)
        self.search_box.configure(bg=T.GLASS2)
        self.search_box.pack(side="right", ipady=3)
        app.bind_entry(self.search_box)
        self._search_icon = fx.to_photo(gfx.nav_icon("search", 14, T.MUTED))
        tk.Label(bar, image=self._search_icon, bg=T.GLASS).pack(side="right", padx=(0, 5))
        self.search.trace_add("write", lambda *a: self._search_changed())
        refresh = tk.Label(bar, text="↻", fg=T.MUTED, bg=T.GLASS, font=(T.FONT, 12), cursor="hand2")
        refresh.bind("<Enter>", lambda e: refresh.configure(fg=T.GOLD_HI))
        refresh.bind("<Leave>", lambda e: refresh.configure(fg=T.MUTED))
        refresh.bind("<Button-1>", lambda e: self.force_refresh())
        refresh.pack(side="right", padx=8)

        # -- By map ------------------------------------------------------------------------------------------------
        self.map_view = tk.Frame(self, bg=T.GLASS)
        head = tk.Frame(self.map_view, bg=T.GLASS)
        head.pack(fill="x", padx=12, pady=(0, 2))
        self.map_note = _lbl(head, "", T.DIM, 8, anchor="w", justify="left", wraplength=560)
        self.map_note.pack(side="left", fill="x", expand=True)
        self.list = ScrollFrame(self.map_view)
        self.list.pack(fill="both", expand=True, padx=(10, 4), pady=(2, 6))

        # -- By card: the price list with trend graph and card panel, plus where each card drops ------------------
        self.card_view = MarketTab(app, self, "cards", info_extra=self._card_drop_info, search_var=self.search)

        self._show_view()

    # -- data ----------------------------------------------------------------------------------------------------------
    @property
    def eng(self):
        return self.app.engine

    def _prices(self):
        st = self.eng.ninja if self.eng else None
        return {key(i["name"]): i["chaos"] for i in (st.lists.get("DivinationCard", []) if st else [])}

    def _flags(self):
        return self.app.cfg.setdefault("card_flags", {})

    def on_show(self):
        if self.eng:
            self.eng.load_divcards_async()
            self.eng.load_drops_async()
        self.card_view._ensure()
        self.rebuild()

    def data_updated(self):
        if self.winfo_ismapped():
            self.rebuild()

    def force_refresh(self):
        if self.eng:
            self.eng.load_divcards_async(force=True)
        self.card_view.force_refresh()

    def set_view(self, v):
        if v == self.view:
            return
        self.view = self.app.cfg["cards_view"] = v
        for k, c in self.view_chips.items():
            c.on = k == v
            c._style()
        self._show_view()
        self.rebuild()

    def _show_view(self):
        (self.card_view if self.view == "map" else self.map_view).pack_forget()
        (self.map_view if self.view == "map" else self.card_view).pack(fill="both", expand=True)

    def _search_changed(self):
        self.query = self.search.get().strip().lower()
        self.shown = PAGE
        if self.view == "map":
            self.rebuild()                      # the card list follows the same box by itself

    def rebuild(self):
        if self.view == "card":
            self.card_view.rebuild()
            return
        model = self.eng.divcards if self.eng else None
        prices = self._prices()
        if not model or not prices:
            err = getattr(self.eng, "divcards_error", None) if self.eng else None
            self.result = None
            self._clear_list()
            if err and not model:
                msg = f"Card drop data unavailable ({err}). The By card view still works."
            elif not prices:
                msg = "Waiting for poe.ninja card prices..."
            else:
                msg = "Loading card drop weights (Maps of Exile, wraeclast.cards)..."
            self.map_note.configure(text=msg)
            return
        self.result = divcards.explore(model, prices, self._flags())
        self._draw_maps()

    # -- By map list ---------------------------------------------------------------------------------------------------
    def _clear_list(self):
        for w in self.list.body.winfo_children():
            w.destroy()
        self._art = []

    def _visible_maps(self):
        q = self.query
        maps = self.result["maps"] if self.result else []
        if not q:
            return maps
        return [m for m in maps if q in m["name"].lower() or any(q in c["name"].lower() for c in m["card_rows"])]

    def _draw_maps(self):
        self._clear_list()
        model = self.eng.divcards
        maps = self._visible_maps()
        src = f"weights from {model['league']} league drops" if model.get("league") else "reference drop weights"
        err = self.eng.divcards_error
        self.map_note.configure(text=(f"{len(maps)} maps · value of the cards that only drop there, per 1,000 cards "
                                      f"· {src}" + (f" · {err}" if err else "")))
        div = self.eng.ninja.chaos_per_div() if self.eng.ninja else 0
        top_q = sorted((m["ev"] for m in maps), reverse=True)[max(len(maps) // 4 - 1, 0)] if maps else 0
        for m in maps[:self.shown]:
            self._map_row(m, div, m["ev"] >= top_q and m["ev"] > 0)
        if len(maps) > self.shown:
            more = tk.Label(self.list.body, text=f"Show {min(PAGE, len(maps) - self.shown)} more  ▾", fg=T.GOLD,
                            bg=T.GLASS, font=(T.FONT, 9, "bold"), cursor="hand2")
            more.pack(pady=6)
            more.bind("<Button-1>", lambda e: self._more())
        if not maps:
            _lbl(self.list.body, "No map drops a card matching that search.", T.MUTED, 9).pack(pady=20)

    def _more(self):
        self.shown += PAGE
        self._draw_maps()

    def _map_row(self, m, div, top):
        outer = tk.Frame(self.list.body, bg=T.GLASS)
        outer.pack(fill="x", pady=2)
        row = tk.Frame(outer, bg=T.GLASS2, highlightthickness=1, highlightbackground=T.EDGE)
        row.pack(fill="x")
        col = divcards.ev_color(m["share"])
        tk.Frame(row, bg=col, width=3).pack(side="left", fill="y")
        info = tk.Frame(row, bg=T.GLASS2)
        info.pack(side="left", fill="y", padx=(8, 4), pady=5)
        tk.Frame(info, bg=T.GLASS2, width=170, height=0).pack()          # fixed column width, height follows text
        _lbl(info, m["name"], T.TEXT, font=(T.DISPLAY, 10, "bold"), anchor="w").pack(fill="x")
        sub = "  ·  ".join(x for x in (level_text(m["levels"]), "unique" if m["type"] == "unique map" else "") if x)
        _lbl(info, sub, T.DIM, 8, anchor="w").pack(fill="x")
        if m["rating"]:
            _lbl(info, rating_text(m["rating"]), T.MUTED, 7, anchor="w").pack(fill="x")
        val = tk.Frame(row, bg=T.GLASS2)
        val.pack(side="right", padx=10)
        _lbl(val, f"{m['ev']:,.1f}c" if m["ev"] < 100 else f"{m['ev']:,.0f}c", T.GOLD if top else T.TEXT,
             font=(T.MONO, 11, "bold"), anchor="e").pack(anchor="e")
        _lbl(val, "per 1k cards", T.DIM, 7, anchor="e").pack(anchor="e")
        chips = tk.Frame(row, bg=T.GLASS2)
        chips.pack(side="left", fill="both", expand=True, pady=4)
        rows = [r for r in m["card_rows"] if r["chaos"]]
        shown = rows if len(rows) <= 4 else rows[:3]
        for r in shown:
            self._card_chip(chips, r, div)
        if len(rows) > len(shown):
            _lbl(chips, f"+{len(rows) - len(shown)} more", T.DIM, 8, anchor="w").pack(anchor="w", padx=4)
        detail = {"frame": None}

        def toggle(_e=None):
            if detail["frame"] is not None:
                detail["frame"].destroy()
                detail["frame"] = None
                self.open_maps.discard(m["name"])
                row.configure(highlightbackground=T.EDGE)
                return
            detail["frame"] = self._map_detail(outer, m, div, col)
            self.open_maps.add(m["name"])
            row.configure(highlightbackground=T.GOLD_LO)
        outer.toggle_detail = toggle
        for w in {row, info, val, chips, *info.winfo_children(), *val.winfo_children()}:
            w.configure(cursor="hand2")
            w.bind("<Button-1>", toggle, add="+")
        if m["name"] in self.open_maps:
            toggle()

    def _card_chip(self, parent, r, div):
        ch = tk.Frame(parent, bg=T.blend(T.GLASS2, "#ffffff", 0.04))
        ch.pack(anchor="w", pady=1, padx=2)
        art = self._art_photo(r["name"], (40, 22), ch)
        if art is not None:
            tk.Label(ch, image=art, bg=ch.cget("bg"), bd=0).pack(side="left")
        dear = bool(div and r["chaos"] and r["chaos"] >= div)
        _lbl(ch, r["name"], T.GOLD_HI if dear else T.rarity_color("card"), font=(T.DISPLAY, 9, "bold" if dear else "normal"),
             bg=ch.cget("bg")).pack(side="left", padx=(5, 4))
        _lbl(ch, fmt_value(r["chaos"], div), T.MUTED, 8, bg=ch.cget("bg")).pack(side="left", padx=(0, 6))
        if r["excluded"]:
            ch.configure(bg=T.blend(T.GLASS2, T.CORAL, 0.10))
        for w in (ch, *ch.winfo_children()):
            w.configure(cursor="hand2")
            w.bind("<Button-1>", lambda e, n=r["name"]: self._open_card(n))

    def _art_photo(self, name, size, widget):
        ninja = self.eng.ninja.card(name) if self.eng and self.eng.ninja else None
        url = icons.card_art_url(name, (ninja or {}).get("art"))
        ph = self.app.icons.photo(url, size, on_ready=lambda: self._art_ready())
        if ph is not None:
            self._art.append(ph)
        return ph

    def _art_ready(self):
        if self.view == "map" and self.winfo_ismapped() and not getattr(self, "_art_job", None):
            self._art_job = self.after(250, self._redraw_after_art)

    def _redraw_after_art(self):
        self._art_job = None
        if self.result:
            y = self.list.cv.yview()[0]
            self._draw_maps()
            self.list.cv.yview_moveto(y)

    def _map_detail(self, parent, m, div, col):
        d = tk.Frame(parent, bg=T.GLASS, highlightthickness=1, highlightbackground=T.EDGE)
        d.pack(fill="x", padx=(10, 2), pady=(0, 3))
        tk.Frame(d, bg=col, width=2).pack(side="left", fill="y")
        body = tk.Frame(d, bg=T.GLASS)
        body.pack(side="left", fill="both", expand=True, padx=(6, 6), pady=4)
        hdr = tk.Frame(body, bg=T.GLASS)
        hdr.pack(fill="x")
        _lbl(hdr, "CARD", T.DIM, 7, True, anchor="w").pack(side="left", padx=(40, 0))
        for text, w in (("", 3), ("PER 1K", 7), ("PRICE", 9), ("WEIGHT", 7)):
            _lbl(hdr, text, T.DIM, 7, True, width=w, anchor="e").pack(side="right")
        if any(r["weight_src"] == "reference" for r in m["card_rows"]):
            _lbl(body, "* reference weight (not enough drops recorded this league)", T.DIM, 7, anchor="w").pack(
                fill="x", side="bottom")
        if m["n_excluded"]:
            _lbl(body, f"{m['n_excluded']} card(s) left out of the value (price looks off for how common it is - "
                       "click ✖ to count it)", T.blend(T.CORAL, T.GOLD, 0.4), 8, anchor="w").pack(fill="x", pady=(2, 0))
        for r in m["card_rows"]:
            self._detail_row(body, r, div)
        return d

    def _detail_row(self, parent, r, div):
        line = tk.Frame(parent, bg=T.GLASS)
        line.pack(fill="x", pady=1)
        dim = r["excluded"] or not r["chaos"]
        art = self._art_photo(r["name"], (34, 24), line)
        if art is not None:
            tk.Label(line, image=art, bg=T.GLASS, bd=0).pack(side="left")
        flag_txt = "✖" if r["excluded"] else "⚑"
        flag = _lbl(line, flag_txt if r["chaos"] else "", T.CORAL if r["excluded"] else T.DIM, 9, width=3, anchor="e",
                    cursor="hand2")
        flag.pack(side="right")
        flag.bind("<Button-1>", lambda e, r=r: self._toggle_flag(r))
        ev = "--" if r["excluded"] else (f"{r['ev']:,.2f}c" if r["ev"] < 10 else f"{r['ev']:,.1f}c")
        _lbl(line, ev if r["chaos"] else "", T.MUTED if dim else T.TEXT, 8, width=7, anchor="e").pack(side="right")
        price = fmt_value(r["chaos"], div)
        dear = bool(div and r["chaos"] and r["chaos"] >= div)
        _lbl(line, price, T.DIM if dim else (T.GOLD_HI if dear else T.TEXT), 8, dear and not dim, width=9,
             anchor="e", font=(T.MONO, 8, "overstrike") if r["excluded"] else None).pack(side="right")
        wt = f"{r['weight']:,.0f}" + ("" if r["weight_src"] == "league" else "*") if r["weight"] else "?"
        _lbl(line, wt, T.DIM, 8, width=7, anchor="e").pack(side="right")
        name = _lbl(line, r["name"], T.DIM if dim else (T.GOLD_HI if dear else T.rarity_color("card")), 9,
                    dear and not dim, anchor="w", cursor="hand2")
        name.pack(side="left", padx=(6, 0))
        name.bind("<Button-1>", lambda e, n=r["name"]: self._open_card(n))
        name.bind("<Enter>", lambda e, w=name: w.configure(font=(T.FONT, 9, "underline")))
        name.bind("<Leave>", lambda e, w=name, b=dear and not dim: w.configure(font=(T.FONT, 9, "bold" if b else "normal")))
        if r["stack"]:
            _lbl(line, f"×{r['stack']}", T.DIM, 7).pack(side="left", padx=(4, 0))

    def _toggle_flag(self, r):
        """Flip a card in / out of the map value. A manual choice beats the automatic outlier rule; flipping back
        returns to the automatic decision."""
        flags, k = self._flags(), r["key"]
        if r["excluded"]:
            if r["auto_outlier"]:
                flags[k] = "in"
            else:
                flags.pop(k, None)
        elif r["auto_outlier"]:
            flags.pop(k, None)
        else:
            flags[k] = "out"
        y = self.list.cv.yview()[0]
        self.rebuild()
        self.list.cv.yview_moveto(y)

    def _open_card(self, name):
        self.app.flyout.show_card(name, pin=True)

    # -- By card: where the selected card drops ------------------------------------------------------------------------------
    def _card_drop_info(self, name):
        model = self.eng.divcards if self.eng else None
        c = (model or {}).get("cards", {}).get(key(name)) if model else None
        if not c:
            return []
        bits = []
        if c["maps"]:
            bits.append("drops in " + ", ".join(c["maps"][:6]) + (f" +{len(c['maps']) - 6}" if len(c["maps"]) > 6 else ""))
        elif c["anywhere"]:
            bits.append("drops anywhere")
        if c["weight"]:
            bits.append(f"weight {c['weight']:,.0f}" + ("" if c["weight_src"] == "league" else " (reference)"))
        return bits
