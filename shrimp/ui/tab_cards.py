"""Div card explorer: which maps are worth running for divination cards (By map), and every card with its price,
trend and where it drops (By card). Data: divcards.py (drop weights, map pools) + poe.ninja prices."""
from __future__ import annotations

import tkinter as tk

from .. import divcards, icons, lootfilter
from ..ninja import key
from . import fx, gfx
from . import theme as T
from .fx import Chip
from .tab_market import MarketTab
from .widgets import ScrollFrame, make_entry, shown

PAGE = 30                                 # map rows drawn at a time (more on "Show more")
MAP_COL = 96                              # width of the map block on the left of a row
ART_W, CHIP_H = 42, 26                    # card-art strip in a chip
CHIPS_PER_MAP = 8


def _hex(c):
    return c if isinstance(c, str) else "#%02x%02x%02x" % tuple(c[:3])


def _tier_label(st):
    t = st.get("tier") or ""
    if not t:
        return ""
    return f"tier {t.upper()}" + (" by price" if st.get("by_price") else "")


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
        self._styles = {}                  # card name -> loot filter style
        self._note_text = ""
        self._filter_source = None
        self._filter_ident = None          # (source, id of the parsed blocks): changes when you retier a card
        self._drawn = None                 # what the map list shows now (skip identical redraws)
        self._gen = 0                      # bumps on every redraw; stale chunks stop
        self.rows = None                   # frame holding the map rows (swapped whole, not emptied widget by widget)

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
        self.map_note = _lbl(head, "", T.DIM, 8, anchor="w", justify="left")
        self.map_note.pack(fill="x")
        self.look_note = _lbl(head, "", T.DIM, 8, anchor="w", justify="left")
        self.look_note.pack(fill="x")
        head.bind("<Configure>", lambda e: [n.configure(wraplength=max(e.width - 4, 100))
                                            for n in (self.map_note, self.look_note)], add="+")
        self.list = ScrollFrame(self.map_view)
        self.list.pack(fill="both", expand=True, padx=(10, 4), pady=(2, 6))
        self._laid_width, self._reflow_job = 0, None
        self.list.cv.bind("<Configure>", self._list_resized, add="+")

        # -- By card: the price list with trend graph and card panel, plus where each card drops ------------------
        self.card_view = MarketTab(app, self, "cards", info_extra=self._card_drop_info, search_var=self.search)

        self._show_view()

    # -- data ----------------------------------------------------------------------------------------------------------
    @property
    def eng(self):
        return self.app.engine

    def _prices_src(self):
        st = self.eng.ninja if self.eng else None
        return st.lists.get("DivinationCard") if st else None

    def _prices(self):
        st = self.eng.ninja if self.eng else None
        return {key(i["name"]): i["chaos"] for i in (st.lists.get("DivinationCard", []) if st else [])}

    def _flags(self):
        return self.app.cfg.setdefault("card_flags", {})

    def on_show(self):
        if self.eng:
            self.eng.load_divcards_async()
            self.eng.load_drops_async()
            if hasattr(self.eng, "load_lootfilter_async"):
                self.eng.load_lootfilter_async()
        self.card_view._ensure()
        self.rebuild()

    def data_updated(self):
        if shown(self):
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
        lf = getattr(self.eng, "lootfilter", None)
        ident = (lf[1], id(lf[0])) if lf else None
        if ident != self._filter_ident:
            self._filter_ident = ident
            self._filter_source = lf[1] if lf else None
            self._styles = {}
        hidden = {k for k, c in model["cards"].items() if self.card_style(c["name"], prices.get(k)).get("hidden")
                  and not self.card_style(c["name"]).get("by_price")}
        sig = (id(model), id(prices_src := self._prices_src()), self._filter_ident, tuple(sorted(
            self._flags().items())), self.query, self.shown)
        if sig == self._drawn and self.rows is not None:
            return                              # nothing changed since the list was drawn: opening the tab is instant
        self.result = divcards.explore(model, prices, self._flags(), hidden=hidden)
        self._drawn = sig
        self._draw_maps()

    # -- By map list ---------------------------------------------------------------------------------------------------
    def _clear_list(self):
        """Swap in an empty rows frame; the old one is unpacked at once (one relayout) and destroyed when idle -
        destroying a thousand chips one by one while they are packed costs seconds."""
        self._gen += 1
        old, self.rows = self.rows, tk.Frame(self.list.body, bg=T.GLASS)
        for w in self.list.body.winfo_children():
            if w is not self.rows and w is not old:
                w.destroy()
        if old is not None:
            old.pack_forget()
            self.after_idle(old.destroy)
        self.rows.pack(fill="x")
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
        look = self._filter_source or "by price (no loot filter found)"
        self._note_text = (f"{len(maps)} maps · value of the cards that only drop there, per 1,000 cards · {src}"
                           + (f" · {err}" if err else ""))
        self.map_note.configure(text=self._note_text, fg=T.DIM)
        editable = bool(self.eng and getattr(self.eng, "filter_editable", lambda: False)())
        self.look_note.configure(text=f"Card colours: {look}" + (" · cards it hides are not counted"
                                                                  if self._filter_source else "")
                                 + (" · right-click a card to retier or hide it" if editable else ""))
        div = self.eng.ninja.chaos_per_div() if self.eng.ninja else 0
        top_q = sorted((m["ev"] for m in maps), reverse=True)[max(len(maps) // 4 - 1, 0)] if maps else 0
        self._draw_chunk(self._gen, maps[:self.shown], div, top_q, len(maps))

    FIRST, CHUNK = 6, 6

    def _draw_chunk(self, gen, todo, div, top_q, total, first=True):
        """The first rows appear at once, the rest a few at a time so the tab answers while it fills."""
        if gen != self._gen or not self.rows or not self.rows.winfo_exists():
            return
        n = self.FIRST if first else self.CHUNK
        for m in todo[:n]:
            self._map_row(m, div, m["ev"] >= top_q and m["ev"] > 0)
        rest = todo[n:]
        if rest:
            self.after(1, lambda: self._draw_chunk(gen, rest, div, top_q, total, False))
            return
        maps_n = total
        if maps_n > self.shown:
            more = tk.Label(self.rows, text=f"Show {min(PAGE, maps_n - self.shown)} more  ▾", fg=T.GOLD,
                            bg=T.GLASS, font=(T.FONT, 9, "bold"), cursor="hand2")
            more.pack(pady=6)
            more.bind("<Button-1>", lambda e: self._more())
        if not maps_n:
            _lbl(self.rows, "No map drops a card matching that search.", T.MUTED, 9).pack(pady=20)

    def _list_resized(self, e):
        """The window got narrower or wider: lay the card chips out again for the new width (once it settles)."""
        if self.view != "map" or abs(e.width - self._laid_width) < 24 or not shown(self):
            return
        if self._reflow_job:
            self.after_cancel(self._reflow_job)
        self._reflow_job = self.after(180, self._reflow)

    def _reflow(self):
        self._reflow_job = None
        if shown(self):
            self._drawn = None                  # same data, new width: draw again
            self.rebuild()

    def _more(self):
        self.shown += PAGE
        self.rebuild()

    def _map_row(self, m, div, top):
        """A map block tinted by how good the map is, then the map's cards as they look in
        your loot filter (card art + the filter's label), wrapping onto as many lines as they need."""
        outer = tk.Frame(self.rows, bg=T.GLASS)
        outer.pack(fill="x", pady=1)
        row = tk.Frame(outer, bg=T.GLASS2)
        row.pack(fill="x")
        col = divcards.ev_color(m["share"])
        tk.Frame(row, bg=col, width=3).pack(side="left", fill="y")
        tint = T.blend(T.GLASS2, col, 0.22)
        block = tk.Frame(row, bg=tint, width=MAP_COL)
        block.pack(side="left", fill="y")
        block.pack_propagate(False)
        inner = tk.Frame(block, bg=tint)
        inner.place(relx=0.5, rely=0.5, anchor="center")
        _lbl(inner, m["name"], T.TEXT, font=(T.DISPLAY, 9, "bold"), bg=tint, wraplength=MAP_COL - 10,
             justify="center").pack()
        lv = level_text(m["levels"])
        if lv:
            _lbl(inner, lv, T.DIM, 7, bg=tint).pack()
        pill = tk.Frame(inner, bg=T.blend(tint, "#000000", 0.45))
        pill.pack(pady=(3, 0))
        _lbl(pill, f"{m['ev']:,.1f}c" if m["ev"] < 100 else f"{m['ev']:,.0f}c", T.GOLD_HI if top else T.TEXT,
             font=(T.MONO, 9, "bold"), bg=pill.cget("bg"), padx=6).pack()
        chips = tk.Frame(row, bg=T.GLASS2)
        chips.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=5)
        cards = [r for r in m["card_rows"] if r["chaos"]] or m["card_rows"]
        self._flow(chips, cards[:CHIPS_PER_MAP], div, extra=len(cards) - CHIPS_PER_MAP)
        block.configure(height=max(84 if len(m["name"]) > 13 else 70, self._flow_height))
        detail = {"frame": None}

        def toggle(_e=None):
            if detail["frame"] is not None:
                detail["frame"].destroy()
                detail["frame"] = None
                self.open_maps.discard(m["name"])
                return
            detail["frame"] = self._map_detail(outer, m, div, col)
            self.open_maps.add(m["name"])
        outer.toggle_detail = toggle
        for w in (block, inner, pill, *inner.winfo_children(), *pill.winfo_children()):
            w.configure(cursor="hand2")
            w.bind("<Button-1>", toggle, add="+")
        if m["name"] in self.open_maps:
            toggle()

    def _flow(self, parent, cards, div, extra=0):
        """Lay chips out left to right, starting a new line when the next one would not fit."""
        width = self.list.cv.winfo_width()
        width = width if width > 50 else 560                        # not laid out yet: the default window
        self._laid_width = width
        avail = max(width - MAP_COL - 34, 120)                      # a chip wider than that gets a line of its own
        line, used, lines = None, avail + 1, 0
        for r in cards:
            w = self._chip_width(r["name"])
            if used + w > avail:
                line = tk.Frame(parent, bg=parent.cget("bg"))
                line.pack(anchor="w", pady=2)
                used, lines = 0, lines + 1
            self._card_chip(line, r, div).pack(side="left", padx=(0, 5))
            used += w + 5
        if extra > 0:
            more = _lbl(line or parent, f"+{extra} more", T.DIM, 8)
            more.pack(side="left", padx=2)
        self._flow_height = 10 + lines * (CHIP_H + 4)

    @staticmethod
    def _chip_width(name):
        return ART_W + fx.text_width(name, 10, True, T.DISPLAY) + 20

    def card_style(self, name, chaos=None):
        """The card's loot-filter look: from your filter / NeverSink's, else by price."""
        st = self._styles.get(name)
        if st is None:
            lf = self.eng.lootfilter if self.eng else None
            st = lootfilter.style_for(lf[0], "Divination Cards", name) if lf else None
            if st is None:
                div = self.eng.ninja.chaos_per_div() if self.eng and self.eng.ninja else 0
                st = lootfilter.price_style(chaos, div) or dict(lootfilter.DEFAULT_STYLE, hidden=False, tier="")
                st["by_price"] = True
            self._styles[name] = st
        return st

    def _card_chip(self, parent, r, div, art=True):
        st = self.card_style(r["name"], r["chaos"])
        hidden = st.get("hidden") or r.get("excluded")
        dim = (lambda c: T.blend(_hex(c), T.GLASS2, 0.62)) if hidden else _hex
        border = st.get("border") or st.get("bg")
        ch = tk.Frame(parent, bg=dim(border), padx=1, pady=1)
        holder = tk.Frame(ch, bg=dim(st["bg"]))
        holder.pack()
        if art:
            slot = tk.Frame(holder, bg=T.blend(dim(st["bg"]), "#000000", 0.4), width=ART_W, height=CHIP_H)
            slot.pack(side="left")
            slot.pack_propagate(False)
            self._fill_art(slot, r["name"])
        name = tk.Label(holder, text=r["name"], fg=dim(st["text"]), bg=dim(st["bg"]), font=(T.DISPLAY, 10, "bold"),
                        padx=8, pady=0, height=1)
        name.pack(side="left", fill="y")
        tip = "  \u00b7  ".join(x for x in (fmt_value(r["chaos"], div), _tier_label(st),
                                            "hidden by your filter" if st.get("hidden") else "") if x)
        for w in (ch, holder, name, *holder.winfo_children()):
            w.configure(cursor="hand2")
            w.bind("<Button-1>", lambda e, n=r["name"]: self._open_card(n))
            w.bind("<Button-3>", lambda e, n=r["name"]: self._retier(n, e))
            w.bind("<Enter>", lambda e, t=tip: self._hint(t), add="+")
            w.bind("<Leave>", lambda e: self._hint(None), add="+")
        return ch

    def _retier(self, name, e):
        from .filtermenu import card_ctx, open_menu
        open_menu(self.app, e.widget, card_ctx(name), x=e.x_root, y=e.y_root)

    def _hint(self, text):
        base = self._note_text
        self.map_note.configure(text=text or base, fg=T.TEXT if text else T.DIM)

    def art_url(self, name):
        """The card's artwork: the game's image server (poe.ninja's file name, else the name in CamelCase); for the
        few cards whose art file is named differently, the wiki copy Maps of Exile links to."""
        ninja = self.eng.ninja.card(name) if self.eng and self.eng.ninja else None
        url = icons.card_art_url(name, (ninja or {}).get("art"))
        if self.app.icons.failed(url):
            model = self.eng.divcards if self.eng else None
            alt = ((model or {}).get("cards", {}).get(key(name)) or {}).get("art")
            if alt:
                return alt
        return url

    def _fill_art(self, slot, name, size=(ART_W, CHIP_H)):
        """Put the card art into its slot - now if it is cached, else when it arrives (only that slot changes;
        the list is not redrawn)."""
        if not slot.winfo_exists() or slot.winfo_children():
            return
        ph = self.app.icons.photo(self.art_url(name), size, cover=True, lazy=True,
                                  on_ready=lambda: self._fill_art(slot, name, size))
        if ph is not None:
            self._art.append(ph)
            lbl = tk.Label(slot, image=ph, bd=0, bg=slot.cget("bg"), cursor="hand2")
            lbl.pack(fill="both", expand=True)
            for seq in ("<Button-1>", "<Enter>", "<Leave>"):        # behave like the rest of the chip
                lbl.bind(seq, lambda e, s=seq: slot.event_generate(s, x=e.x, y=e.y), add="+")

    def _map_detail(self, parent, m, div, col):
        d = tk.Frame(parent, bg=T.GLASS, highlightthickness=1, highlightbackground=T.EDGE)
        d.pack(fill="x", padx=(10, 2), pady=(0, 3))
        tk.Frame(d, bg=col, width=2).pack(side="left", fill="y")
        body = tk.Frame(d, bg=T.GLASS)
        body.pack(side="left", fill="both", expand=True, padx=(6, 6), pady=4)
        facts = "  ·  ".join(x for x in (level_text(m["levels"]), "unique map" if m["type"] == "unique map" else "",
                                             rating_text(m["rating"]),
                                             f"{m['n_priced']} priced card(s)") if x)
        _lbl(body, facts, T.MUTED, 8, anchor="w").pack(fill="x", pady=(0, 3))
        hdr = tk.Frame(body, bg=T.GLASS)
        hdr.pack(fill="x")
        _lbl(hdr, "CARD", T.DIM, 7, True, anchor="w").pack(side="left", padx=(40, 0))
        for text, w in (("", 3), ("PER 1K", 7), ("PRICE", 9), ("WEIGHT", 7)):
            _lbl(hdr, text, T.DIM, 7, True, width=w, anchor="e").pack(side="right")
        if any(r["weight_src"] == "reference" for r in m["card_rows"]):
            _lbl(body, "* reference weight (not enough drops recorded this league)", T.DIM, 7, anchor="w").pack(
                fill="x", side="bottom")
        if m["n_excluded"]:
            _lbl(body, f"{m['n_excluded']} card(s) not counted: hidden by your loot filter, or a price that looks off "
                       "for how common the card is - click ✖ to count one", T.blend(T.CORAL, T.GOLD, 0.4), 8, anchor="w",
                 justify="left", wraplength=max(self._laid_width - 70, 200)).pack(fill="x", pady=(2, 0))
        for r in m["card_rows"]:
            self._detail_row(body, r, div)
        return d

    def _detail_row(self, parent, r, div):
        line = tk.Frame(parent, bg=T.GLASS)
        line.pack(fill="x", pady=1)
        dim = r["excluded"] or not r["chaos"]
        slot = tk.Frame(line, bg=T.GLASS2, width=34, height=24)
        slot.pack(side="left")
        slot.pack_propagate(False)
        self._fill_art(slot, r["name"], (34, 24))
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
        self._card_chip(line, r, div, art=False).pack(side="left", padx=(6, 0))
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
