"""Items tab: uniques, corrupted implicits, Foulborn variants, vestigial modifiers and bases - prices from poe.watch,
corrupted implicits from live trade listings (poe.watch does not track corrupted items)."""
from __future__ import annotations

import time
import tkinter as tk
import webbrowser
from tkinter import ttk

from .. import dust as D
from .. import trends
from .. import watch as W
from . import theme as T
from .fx import Button, Chip
from .widgets import RowTable, TrendGraph, card, make_entry, money, money_label, money_text, shown

VIEWS = (("uniques", "Uniques"), ("corrupted", "Corruptions"), ("foulborn", "Foulborn"), ("vestigial", "Vestigial"),
         ("bases", "Bases"), ("dust", "Dust"))
DUST_SORTS = (("per_chaos", "Dust / c"), ("per_slot", "Per slot"), ("dust", "Most dust"))
DUST_MAX = (("Any price", None), ("Up to 5c", 5.0), ("Up to 20c", 20.0), ("Up to 100c", 100.0))
ALL = "All uniques"
CAT_CHOICES = [ALL] + [W.CAT_LABELS[c] for c in W.UNIQUE_CATS]
MINS = (("≥ 10c", 10.0), ("≥ 100c", 100.0), ("≥ 1 div", "div"))
INFL_CHOICES = (("Any influence", "any"), ("No influence", "none"), ("Two influences", "double"),
                *((n.title(), n) for n in W.INFLUENCES))
ILVL_CHOICES = (("Any item level", 0), ("Item level 84+", 84), ("Item level 85+", 85), ("Item level 86", 86))
SCAN_N = 40


def _lbl(parent, text="", fg=T.TEXT, size=9, bold=False, bg=None, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=bg or parent.cget("bg"),
                    font=(T.FONT, size, "bold" if bold else "normal"), **kw)


def _change(r):
    return trends.change_7d({"series": r.get("series"), "change": r.get("change")})


class ItemsTab(tk.Frame):
    def __init__(self, app, parent):
        super().__init__(parent, bg=T.GLASS)
        self.app = app
        cfg = app.cfg
        self.view = cfg.get("items_view", "corrupted")
        self.min_key = cfg.get("items_min", MINS[0][0])
        self.cats = None
        self.influence, self.min_ilvl = "any", 0
        self.query = ""
        self.chips = {}
        self._scan_for = None

        bar = tk.Frame(self, bg=T.GLASS)
        bar.pack(fill="x", padx=10, pady=(8, 2))
        self._group(bar, "view", VIEWS, self.view, self._set_view)
        refresh = tk.Label(bar, text="↻", fg=T.MUTED, bg=T.GLASS, font=(T.FONT, 12), cursor="hand2")
        refresh.bind("<Enter>", lambda e: refresh.configure(fg=T.GOLD_HI))
        refresh.bind("<Leave>", lambda e: refresh.configure(fg=T.MUTED))
        refresh.bind("<Button-1>", lambda e: self.force_refresh())
        refresh.pack(side="right", padx=4)

        opts = tk.Frame(self, bg=T.GLASS)
        opts.pack(fill="x", padx=10, pady=(2, 4))
        self.cat_combo = ttk.Combobox(opts, state="readonly", width=13, values=CAT_CHOICES)
        self.cat_combo.set(ALL)
        self.cat_combo.bind("<<ComboboxSelected>>", self._cat_changed)
        self.infl_combo = ttk.Combobox(opts, state="readonly", width=13, values=[l for l, _ in INFL_CHOICES])
        self.infl_combo.set(INFL_CHOICES[0][0])
        self.infl_combo.bind("<<ComboboxSelected>>", self._infl_changed)
        self.ilvl_combo = ttk.Combobox(opts, state="readonly", width=13, values=[l for l, _ in ILVL_CHOICES])
        self.ilvl_combo.set(ILVL_CHOICES[0][0])
        self.ilvl_combo.bind("<<ComboboxSelected>>", self._ilvl_changed)
        self.dust_sort = cfg.get("dust_sort", "per_chaos")
        self.dust_max = None
        self.dust_frame = tk.Frame(opts, bg=T.GLASS)
        self._group(self.dust_frame, "dsort", DUST_SORTS, self.dust_sort, self._set_dust_sort)
        self.dmax_combo = ttk.Combobox(opts, state="readonly", width=10, values=[l for l, _ in DUST_MAX])
        self.dmax_combo.set(DUST_MAX[0][0])
        self.dmax_combo.bind("<<ComboboxSelected>>", self._dmax_changed)
        self.min_frame = tk.Frame(opts, bg=T.GLASS)
        self._group(self.min_frame, "min", tuple((k, k) for k, _ in MINS), self.min_key, self._set_min)
        self.search = tk.StringVar()
        ent = make_entry(opts, self.search, width=14)
        ent.configure(bg=T.GLASS2)
        ent.pack(side="right", ipady=3)
        app.bind_entry(ent)
        self.search.trace_add("write", lambda *a: self._search_changed())
        self._opts = opts

        self.table = RowTable(self, [], row_h=30, on_select=self._selected, height=300, icons=app.icons)
        self.table.pack(fill="both", expand=True, padx=10, pady=2)
        self.info = _lbl(self, "", T.MUTED, 8, anchor="w", justify="left", wraplength=560)
        self.info.pack(fill="x", padx=12)
        self.detail = card(self)
        self.detail.pack(fill="x", padx=10, pady=(4, 4))
        self.graph = TrendGraph(self.detail, app.anim, width=560, height=118)
        self.panel = tk.Frame(self.detail, bg=T.GLASS2)
        self.note = _lbl(self, "", T.DIM, 8, anchor="w", justify="left", wraplength=560)
        self.note.pack(fill="x", padx=12, pady=(0, 6))
        self._layout()

    # -- options ---------------------------------------------------------------------------------------------------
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

    def _layout(self):
        for w in (self.cat_combo, self.infl_combo, self.ilvl_combo, self.min_frame, self.dust_frame, self.dmax_combo):
            w.pack_forget()
        if self.view == "bases":
            self.infl_combo.pack(side="left", padx=(0, 6))
            self.ilvl_combo.pack(side="left", padx=(0, 6))
        elif self.view != "vestigial":
            self.cat_combo.pack(side="left", padx=(0, 8))
        if self.view == "dust":
            self.dust_frame.pack(side="left")
            self.dmax_combo.pack(side="left", padx=(4, 0))
        else:
            self.min_frame.pack(side="left")
        cols = {
            "uniques": [dict(key="name", title="UNIQUE", w=236, kind="item"),
                        dict(key="group", title="TYPE", w=90, kind="text", muted=True),
                        dict(key="price", title="PRICE", w=72, kind="money"), dict(key="chg", title="7D", w=62, kind="pct"),
                        dict(key="series", title="7 DAYS", w=80, kind="spark")],
            "corrupted": [dict(key="name", title="UNIQUE  (select it: the game's odds, then scan prices)", w=300,
                               kind="item"),
                          dict(key="group", title="TYPE", w=90, kind="text", muted=True),
                          dict(key="price", title="UNCORRUPTED", w=96, kind="money")],
            "foulborn": [dict(key="name", title="FOULBORN VARIANT", w=272, kind="item"),
                         dict(key="price", title="PRICE", w=70, kind="money"),
                         dict(key="normal", title="NORMAL", w=66, kind="money"),
                         dict(key="ratio", title="VS NORMAL", w=78, kind="text", anchor="e", color_key="ratio_col"),
                         dict(key="chg", title="7D", w=58, kind="pct")],
            "vestigial": [dict(key="name", title="VESTIGIAL MODIFIER", w=232, kind="text"),
                          dict(key="best", title="BEST ITEM", w=170, kind="text", muted=True),
                          dict(key="price", title="PRICE", w=70, kind="money"),
                          dict(key="n", title="ITEMS", w=50, kind="text", anchor="e", muted=True)],
            "dust": [dict(key="name", title="UNIQUE", w=180, kind="item"),
                     dict(key="price", title="PRICE", w=62, kind="money"),
                     dict(key="dust", title="DUST (ILVL 84)", w=96, kind="text", anchor="e"),
                     dict(key="per_chaos", title="PER CHAOS", w=78, kind="text", anchor="e", color_key="pc_col"),
                     dict(key="per_slot", title="PER SLOT", w=66, kind="text", anchor="e", muted=True),
                     dict(key="filt", title="FILTER", w=86, kind="text", anchor="e", color_key="filt_col")],
            "bases": [dict(key="name", title="BASE", w=200, kind="item"),
                      dict(key="infl", title="INFLUENCE", w=130, kind="text", muted=True),
                      dict(key="ilvl", title="ILVL", w=44, kind="text", anchor="e"),
                      dict(key="price", title="PRICE", w=72, kind="money"), dict(key="chg", title="7D", w=60, kind="pct")],
        }[self.view]
        self.table.cols = cols
        self.graph.pack_forget()
        self.panel.pack_forget()
        if self.view in ("corrupted", "vestigial"):
            self.panel.pack(fill="x", padx=8, pady=6)
            self._clear_panel("Select a unique: every implicit a Vaal Orb can add, with the game's odds - "
                              "Scan prices adds what corrupted copies sell for."
                              if self.view == "corrupted" else "Select a modifier to see every unique that has it.")
        else:
            self.graph.pack(fill="x", padx=2, pady=2)
            self.graph.clear("Select a row to see its 7-day trend")

    def _set_view(self, v):
        self.view = self.app.cfg["items_view"] = v
        self._mark("view", v)
        self.info.configure(text="")
        self._layout()
        self.on_show()

    def _set_min(self, v):
        self.min_key = self.app.cfg["items_min"] = v
        self._mark("min", v)
        self.rebuild()

    def _set_dust_sort(self, v):
        self.dust_sort = self.app.cfg["dust_sort"] = v
        self._mark("dsort", v)
        self.rebuild()

    def _dmax_changed(self, _e=None):
        self.dust_max = dict(DUST_MAX)[self.dmax_combo.get()]
        self.rebuild()

    def _filter_look(self, unique, group=""):
        """('T1' / 'hidden' / '', colour) - how your loot filter treats this unique's base, if a filter is loaded."""
        eng = self.app.engine
        lf = getattr(eng, "lootfilter", None) if eng else None
        idx = getattr(eng, "item_idx", None) if eng else None
        if not lf or not idx:
            return "", T.DIM
        from .. import items, lootfilter
        ent = (idx.by_name.get(items.norm(unique)) or [{}])[0]
        klass = W.item_class(group)
        if not ent.get("type") or not klass:
            return "", T.DIM                            # without the base and class the answer would be a guess
        st = lootfilter.style_for(lf[0], klass, ent["type"], rarity="Unique", ilvl=84, quality=0, corrupted=False,
                                 identified=False, mirrored=False, fractured=False, synthesised=False,
                                 foulborn=False)          # a plain fresh drop, like the dust column assumes
        if not st:
            return "", T.DIM
        if st["hidden"]:
            return "hidden", T.CORAL
        return (st["tier"] or "shown").lower(), T.MUTED

    def _cat_changed(self, _e=None):
        lbl = self.cat_combo.get()
        self.cats = None if lbl == ALL else {k for k, v in W.CAT_LABELS.items() if v == lbl}
        self.rebuild()

    def _infl_changed(self, _e=None):
        self.influence = dict(INFL_CHOICES)[self.infl_combo.get()]
        self.rebuild()

    def _ilvl_changed(self, _e=None):
        self.min_ilvl = dict(ILVL_CHOICES)[self.ilvl_combo.get()]
        self.rebuild()

    def _search_changed(self):
        self.query = self.search.get().strip()
        self.rebuild()

    # -- data ------------------------------------------------------------------------------------------------------
    @property
    def store(self):
        eng = self.app.engine
        return getattr(eng, "watch", None) if eng else None

    def _league(self):
        eng = self.app.engine
        return (eng.league or eng.ninja.league or "Standard") if eng else "Standard"

    def _keys(self):
        return {"bases": ("bases",), "vestigial": ("vestigial",)}.get(self.view, W.UNIQUE_CATS)

    def on_show(self):
        st = self.store
        if st is not None:
            st.load_async(self._keys(), self._league(), lambda: self.app.post(self.data_updated))
        self.rebuild()

    def data_updated(self):
        if shown(self):
            self.rebuild()

    def force_refresh(self):
        st = self.store
        if st is not None:
            self.note.configure(text="Refreshing from poe.watch...")
            st.load_async(self._keys(), self._league(), lambda: self.app.post(self.data_updated), force=True)

    def _min_chaos(self):
        v = dict(MINS).get(self.min_key, 10.0)
        if v == "div":
            eng = self.app.engine
            return (eng.ninja.chaos_per_div() if eng and eng.ninja else 0) or 150.0
        return v

    def _m(self, chaos):
        return money(self.app, chaos)

    def _t(self, chaos):
        return money_text(self.app, chaos)

    def rebuild(self):
        st = self.store
        if st is None:
            return
        keys = self._keys()
        mn, q = self._min_chaos(), self.query
        rows = []
        if self.view == "dust":
            found = D.rows(W.plain_uniques(st.records(keys)), None, self.cats, self.dust_max, q, self.dust_sort)[:400]
            best = max((d["per_chaos"] for d in found), default=0)
            for d in found:
                look, col = self._filter_look(d["name"], d["rec"].get("group"))
                rows.append({"_id": d["name"], "name": d["name"], "icon": d["rec"]["icon"], "price": self._m(d["chaos"]),
                             "dust": f"{d['dust']:,}", "per_chaos": f"{d['per_chaos']:,.0f}",
                             "pc_col": T.GOLD_HI if d["per_chaos"] >= 0.5 * best else T.TEXT,
                             "per_slot": f"{d['per_slot']:,.0f}", "filt": look, "filt_col": col,
                             "_rec": {**d["rec"], "name": d["name"]}, "_dust": d})
        elif self.view == "vestigial":
            for m in W.vestigial(st.data.get("vestigial"), mn, q):
                top = m["items"][0]
                rows.append({"_id": m["mod"], "name": " ".join(m["mod"].split()), "best": top.get("name", ""),
                             "price": self._m(m["best"]),
                             "n": str(m["n"]), "_mod": m})
        elif self.view == "bases":
            for r in W.bases(st.data.get("bases") or [], self.influence, self.min_ilvl, mn, q)[:500]:
                rows.append({"_id": (r["name"], tuple(r["influences"]), r["ilvl"]), "name": r["name"],
                             "icon": r["icon"], "infl": " + ".join(i.title() for i in r["influences"]) or "-",
                             "ilvl": str(r["ilvl"] or "-"), "price": self._m(r["chaos"]), "chg": _change(r),
                             "series": r["series"], "_rec": r})
        else:
            recs = st.records(keys)
            if self.view == "foulborn":
                for r in W.foulborn(recs, self.cats, mn, q)[:500]:
                    ratio = r["ratio"]
                    rows.append({"_id": r["id"], "name": W.label(r), "icon": r["icon"], "price": self._m(r["chaos"]),
                                 "normal": self._m(r["normal"]), "ratio": f"×{ratio:.1f}" if ratio else "-",
                                 "ratio_col": T.EMERALD if ratio and ratio >= 1.5 else (T.CORAL if ratio and ratio < 1
                                                                                        else T.TEXT),
                                 "chg": _change(r), "_rec": r})
            elif self.view == "corrupted":
                for r in W.plain_uniques(recs, self.cats, mn, q)[:500]:
                    name = r["unique"] + (f"  ·  {r['variants']} variants, from" if r["variants"] > 1 else "")
                    rows.append({"_id": r["unique"], "name": name, "icon": r["icon"],
                                 "group": r["group"].replace("twohand", "2h ").replace("onehand", "1h "),
                                 "price": self._m(r["chaos"]), "_rec": {**r, "name": r["unique"]}})
            else:
                for r in W.uniques(recs, self.cats, mn, q)[:500]:
                    rows.append({"_id": r["id"], "name": W.label(r), "icon": r["icon"],
                                 "group": r["group"].replace("twohand", "2h ").replace("onehand", "1h "),
                                 "price": self._m(r["chaos"]), "chg": _change(r), "series": r["series"], "_rec": r})
        self.table.set_rows(rows, keep_selection=True)
        missing = st.missing(keys)
        err = "; ".join(st.errors[k] for k in keys if k in st.errors)
        stamp = max((st.updated.get(k, 0) for k in keys), default=0)
        when = time.strftime("%H:%M", time.localtime(stamp)) if stamp else "-"
        what = {"uniques": "Unique prices", "corrupted": "Corrupted implicits come from live trade listings "
                "(one search when you scan) - uncorrupted prices", "foulborn": "Foulborn variants against the normal "
                "unique", "vestigial": "Uniques by vestigial modifier", "bases": "Bases by influence and item level",
                "dust": "Dust a unique gives at Faustus (item level 84, no quality) for its price - plain copies, "
                        "cheapest variant"}[self.view]
        if missing and st.busy():
            text = f"Loading {', '.join(missing)} from poe.watch..."
        elif missing and err:
            text = f"poe.watch is not answering ({err})."
        else:
            text = (f"{what} · poe.watch {self._league()}, updated {when} · low-confidence prices hidden"
                    + (f" · {err}" if err else ""))
        self.note.configure(text=text)

    # -- selection -------------------------------------------------------------------------------------------------
    def _selected(self, i, row):
        if "_mod" in row:
            self._show_vestigial(row["_mod"])
            return
        r = row["_rec"]
        bits = [W.label(r)]
        if r.get("listings"):
            bits.append(f"{r['listings']:,} listed")
        if r.get("implicits"):
            bits.append("implicit: " + "; ".join(r["implicits"][:2]))
        if self.view == "foulborn" and row.get("ratio") != "-":
            bits.append(f"{row['ratio']} the normal {r['unique']} ({row['normal']})")
        self.info.configure(text="  ·  ".join(bits))
        if self.view == "corrupted":
            self._scan_panel(r)
        elif r.get("series"):
            self.graph.set_data(r["series"], ("7 days ago", "now"), title=f"{r['name']} · poe.watch", kind="trend")
        else:
            self.graph.clear("No 7-day history for this item")

    def _clear_panel(self, text=None):
        for w in self.panel.winfo_children():
            w.destroy()
        if text:
            _lbl(self.panel, text, T.DIM, 9).pack(anchor="w", pady=4)

    def _show_vestigial(self, m):
        self._clear_panel()
        self.info.configure(text=f"{' '.join(m['mod'].split())}  ·  {m['n']} unique{'s' if m['n'] != 1 else ''} "
                                 "with it")
        for it in m["items"][:8]:
            line = tk.Frame(self.panel, bg=T.GLASS2)
            line.pack(fill="x")
            _lbl(line, it.get("name", ""), T.rarity_color("unique"), 9).pack(side="left")
            _lbl(line, (it.get("group") or "").title(), T.DIM, 8).pack(side="left", padx=8)
            money_label(line, self.app, float(it.get("mean") or 0), size=9).pack(side="right")
        if m["n"] > 8:
            _lbl(self.panel, f"+{m['n'] - 8} more", T.DIM, 8).pack(anchor="w")

    SCAN_MODES = (("cheap", "Cheapest", f"the {SCAN_N} cheapest corrupted copies"),
                  ("dear", "Dearest", "the 20 dearest corrupted copies (asks over 50x the normal price left out)"),
                  ("double", "Doubles", "the 20 cheapest double-corrupted copies (two corruption implicits)"))

    def _scan_head(self, r, pady=0):
        """'Corrupting X' and the three scans: one trade search each, only when clicked (cached an hour)."""
        head = tk.Frame(self.panel, bg=T.GLASS2)
        head.pack(fill="x", pady=(0, pady))
        _lbl(head, f"Corrupting {r['name']}", T.rarity_color("unique"), 10, True).pack(side="left")
        mode = self.__dict__.get("_scan_mode")
        for key, label, _what in reversed(self.SCAN_MODES):
            Button(head, label, lambda k=key: self._scan(r, mode=k), kind="gold" if key == mode else "glass",
                   height=24, size=8).pack(side="right", padx=(4, 0))
        return head

    def _scan_panel(self, r):
        self._scan_for = r["name"]
        self._clear_panel()
        eng = self.app.engine
        mode = self.__dict__.get("_scan_mode") or "cheap"
        cached = eng.cached_corruptions(r["name"], mode) if eng and hasattr(eng, "cached_corruptions") else None
        if cached and cached[0] is not None:
            self._scan_done(r, *cached, mode=mode)
            return
        self.__dict__["_scan_mode"] = None
        self._scan_head(r)
        _lbl(self.panel, "Each button is one trade search: " + ";  ".join(f"{label} = {what}"
                                                                             for _k, label, what in self.SCAN_MODES)
             + ".", T.DIM, 8, wraplength=540, justify="left").pack(anchor="w", pady=(2, 2))
        self._odds_grid(r, None, None)

    def _scan(self, r, force=False, mode="cheap"):
        eng = self.app.engine
        if not eng:
            return
        self.__dict__["_scan_mode"] = mode
        what = next(w for k, _l, w in self.SCAN_MODES if k == mode)
        self._clear_panel(f"Searching {what}...")
        eng.scan_corruptions(r["name"], r.get("implicits"), lambda res, rows: self._scan_done(r, res, rows, mode=mode),
                             force, mode=mode, ref_chaos=r.get("chaos"))

    def _scan_done(self, r, res, rows, mode="cheap"):
        if self._scan_for != r["name"] or self.view != "corrupted":
            return
        if self.__dict__.get("_scan_mode") not in (None, mode):
            return                                         # another scan was asked for meanwhile
        self.__dict__["_scan_mode"] = mode
        self._clear_panel()
        if res is None:
            self._scan_head(r)
            _lbl(self.panel, f"Search failed: {rows}", T.CORAL, 9, wraplength=540, justify="left").pack(anchor="w")
            return
        head = self._scan_head(r, pady=2)
        rows = rows or []
        plain_c = next((g for g in rows if g.get("implicit") == "no new implicit"), None) if mode == "cheap" else None
        if plain_c and plain_c["n"] >= 2:                          # same search, same variant mix: the fairest base
            plain, ref = plain_c["floor"], f"corrupted copies that kept the normal implicit (from {self._t(plain_c['floor'])})"
        else:
            plain, ref = r["chaos"], f"poe.watch's uncorrupted price ({self._t(r['chaos'])})"
        what = next(w for k, _l, w in self.SCAN_MODES if k == mode)
        line = tk.Frame(self.panel, bg=T.GLASS2)
        line.pack(fill="x", pady=(0, 2))
        _lbl(line, f"{res['total']:,} listed, {len(res['listings'])} read: {what}  ·  × = against {ref}; "
                   "prices mix all variants of the unique", T.DIM, 8, wraplength=470, justify="left").pack(side="left")
        if res.get("url"):
            link = _lbl(line, "trade site ↗", T.GOLD, 8, cursor="hand2")
            link.pack(side="right", anchor="n")
            link.bind("<Button-1>", lambda e: webbrowser.open(res["url"]))
        if not rows:
            _lbl(self.panel, "No corrupted copies like that listed right now.", T.DIM, 9).pack(anchor="w")
        if mode == "double":
            self._pairs_grid(rows, plain)
        elif mode == "dear":
            self._odds_grid(r, [dict(g, floor=g.get("top", g["floor"])) for g in rows], plain, price_head="UP TO")
        else:
            self._odds_grid(r, rows, plain)

    def _pairs_grid(self, rows, plain, limit=10):
        """Double corruptions: each pair of implicits seen, how many are listed, the cheapest and that against the
        reference price. The game does not publish double-corruption odds, so there is no odds column."""
        if not rows:
            return
        grid = tk.Frame(self.panel, bg=T.GLASS2)
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1)
        for c, text in enumerate(("IMPLICITS", "LISTED", "FROM", "×")):
            _lbl(grid, text, T.DIM, 7, True).grid(row=0, column=c, sticky="w" if c == 0 else "e", padx=(0, 8))
        i = 1
        for g in rows[:limit]:
            ratio = (g["floor"] / plain) if plain and g.get("floor") else None
            col = T.EMERALD if ratio and ratio >= 1.5 else (T.CORAL if ratio and ratio < 1 else T.TEXT)
            parts = [p if len(p) <= 52 else p[:51].rstrip() + "\u2026" for p in g["parts"]]
            _lbl(grid, "\n".join(parts), T.TEXT, 8, anchor="w", justify="left").grid(row=i, column=0, sticky="w",
                                                                                     padx=(0, 8), pady=(0, 3))
            _lbl(grid, str(g["n"]), T.MUTED, 8).grid(row=i, column=1, sticky="ne", padx=(0, 8))
            money_label(grid, self.app, g["floor"]).grid(row=i, column=2, sticky="ne", padx=(0, 2))
            _lbl(grid, f"×{ratio:.1f}" if ratio else "", col, 8, True).grid(row=i, column=3, sticky="ne")
            i += 1
        note = "Pairs of implicits from a double corruption (Temple of Atzoatl's Locus of Corruption); the game does not " \
               "publish their odds."
        if len(rows) > limit:
            note += f"  {len(rows) - limit} more pairs on the trade site."
        _lbl(self.panel, note, T.DIM, 7, anchor="w", justify="left", wraplength=540).pack(anchor="w", pady=(2, 0))

    def _odds_grid(self, r, rows, plain, limit=9, price_head="FROM"):
        """Every implicit a Vaal Orb can add to the unique's base: the game's odds, and once scanned how many are
        listed, the cheapest, and that against the reference price. Listed implicits the game data does not have for
        this base (older versions, double corruptions) follow at the end."""
        from .. import corruptions
        eng = self.app.engine
        base = eng.unique_base(r["name"]) if eng and hasattr(eng, "unique_base") else None
        tab = corruptions.table(base, r.get("ilvl") or None, rows or [], plain)
        outs = list(tab["outcomes"])
        if rows:
            outs.sort(key=lambda o: (o["floor"] is None, -(o["floor"] or 0), -o["chance"]))
        extra = [{"text": g["implicit"], "chance": None, "n": g["n"], "floor": g["floor"]}
                 for g in tab["unmatched"]]
        if not outs and not extra:
            _lbl(self.panel, f"No corruption data for this base ({base or 'base unknown'}).", T.DIM, 8).pack(anchor="w")
            return
        grid = tk.Frame(self.panel, bg=T.GLASS2)                  # one grid: headers and rows share the columns
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)
        for c, text in enumerate(("ODDS", "IMPLICIT", "LISTED", price_head, "×")):
            _lbl(grid, text, T.DIM, 7, True).grid(row=0, column=c, sticky="w" if c < 2 else "e", padx=(0, 8))
        allrows = outs + extra

        made = []

        def fill(n):
            for i, o in enumerate(allrows[:n], start=1):
                if i <= len(made) // 5:
                    continue                                       # "all N": only the new rows are added
                ratio = (o["floor"] / plain) if plain and o.get("floor") else None
                col = T.EMERALD if ratio and ratio >= 1.5 else (T.CORAL if ratio and ratio < 1 else T.TEXT)
                odds = f"{o['chance'] * 100:.1f}%" if o.get("chance") is not None else "-"
                txt = o["text"] if len(o["text"]) <= 52 else o["text"][:51].rstrip() + "\u2026"
                cells = (_lbl(grid, odds, T.MUTED, 8),
                         _lbl(grid, txt, T.TEXT if o.get("chance") is not None else T.DIM, 8, anchor="w"),
                         _lbl(grid, str(o["n"]) if o.get("n") else "-", T.MUTED, 8),
                         money_label(grid, self.app, o.get("floor") or None),
                         _lbl(grid, f"×{ratio:.1f}" if ratio else "", col, 8, True))
                for c, w in enumerate(cells):
                    w.grid(row=i, column=c, sticky="w" if c < 2 else "e", padx=(0, 2 if c == 3 else 8) if c < 4 else 0)
                made.extend(cells)
        fill(limit)
        foot = tk.Frame(self.panel, bg=T.GLASS2)
        foot.pack(fill="x", pady=(2, 0))
        note = (f"Odds: the game's spawn weights for {base}" + ("" if r.get("ilvl") else ", item level 84")
                + ", given the Vaal Orb adds an implicit.")
        if tab["value"] is not None:
            note += f"  Odds-weighted value of a new implicit ≈ {self._t(tab['value'])}."
        _lbl(foot, note, T.DIM, 7, anchor="w", justify="left", wraplength=470).pack(side="left")
        if len(allrows) > limit:
            more = _lbl(foot, f"all {len(allrows)} ▾", T.GOLD, 8, True, cursor="hand2")
            more.pack(side="right")

            def show_all(_e=None):
                fill(len(allrows))
                more.destroy()
            more.bind("<Button-1>", show_all)
