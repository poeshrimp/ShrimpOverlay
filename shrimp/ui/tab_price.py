"""Main tab: the price check."""
from __future__ import annotations

import datetime as dt
import re
import threading
import tkinter as tk

from .. import pseudo, trade
from ..config import log
from ..filters import PRESETS, any_of, apply_preset as preset_rows, or_ids, slider_domain
from ..statmatch import extract_numbers, norm_stat
from . import theme as T
from . import fx, gfx
from .fx import Button, Check, Chip, RangeSlider
from .widgets import (Money, ScrollFrame, TrendGraph, card, keycap_row, make_entry, money_label, money_text,
                      section_label)

VARIANT_ORDER = ["Explicit", "Fractured", "Crafted", "Implicit", "Enchant", "Veiled"]
VARIANT_SHORT = {"Explicit": "EXP", "Fractured": "FRC", "Crafted": "CRF", "Implicit": "IMP",
                 "Enchant": "ENC", "Veiled": "VEI"}
LISTED_LABEL = {"1day": "1 day", "3days": "3 days", "1week": "1 week", "2weeks": "2 weeks", "1month": "1 month",
                "2months": "2 months"}
STATUS_COLOR = {"online": T.EMERALD, "afk": T.AMBER, "offline": T.DIM}


def _lbl(parent, text="", fg=T.TEXT, size=9, bold=False, bg=None, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=bg or parent.cget("bg"),
                    font=(T.FONT, size, "bold" if bold else "normal"), **kw)


def corruptions_default():
    from ..corruptions import DEFAULT_ILVL
    return DEFAULT_ILVL


def variant_badge(row):
    """'EXP+' = this explicit mod, fractured copies accepted too; 'EXP' = explicit only."""
    return VARIANT_SHORT.get(row.get("group"), (row.get("group") or "EXP")[:3].upper()) + ("+" if row.get("any_of") else "")


def next_variant(row):
    """Badge click: for each form the mod can take, first 'that form or better' (when it has one), then that form only."""
    variants = row.get("variants") or {}
    keys = [k for k in VARIANT_ORDER if k in variants] or list(variants)
    states = []
    for g in keys:
        if or_ids(g, variants):
            states.append((g, True))
        states.append((g, False))
    cur = (row.get("group", "Explicit"), bool(row.get("any_of")))
    g, wide = states[(states.index(cur) + 1) % len(states)] if cur in states else states[0]
    row["group"], row["id"] = g, variants[g]
    row["any_of"] = any_of(row["id"], g, variants, row.get("twins"), unique=not wide)


def searched_norms(state):
    """Normalised texts of the modifiers the last search required (ticked stat rows, plus the mods a ticked
    combined total was built from) - used to mark them in a listed item."""
    out = set()
    for r in (state or {}).get("rows") or ():
        if not r.get("enabled"):
            continue
        if r["kind"] == "stat":
            out.add(norm_stat(r["text"]))
        elif r["kind"] == "pseudo":
            out |= pseudo.source_norms(r["text"])
    return frozenset(out)


def pseudo_sources_text(row):
    """'from +37% to Lightning Resistance, +12% to all Elemental Resistances' - what a combined total adds up."""
    return "from " + ", ".join(row.get("sources") or ())


def render_text(row):
    """'+# to maximum Life' + nums -> '+95 to maximum Life'. A row matched by the game's own wording ('5% reduced
    Movement Speed', searched as -5 on 'increased') shows the item's line, without the roll range."""
    if row.get("alias") and row.get("raw"):
        return re.sub(r"\s*\(\s*-?\d+(?:\.\d+)?\s*-\s*-?\d+(?:\.\d+)?\s*\)", "", row["raw"])
    text = row["text"]
    nums = list(row.get("nums") or ([row["value"]] if row.get("value") is not None else []))
    out = []
    for ch in text:
        if ch == "#" and nums:
            n = nums.pop(0)
            out.append(f"{n:g}")
        else:
            out.append(ch)
    return "".join(out).replace("+-", "-")              # '+# to Fire Resistance' at -10: '-10%', not '+-10%'


def roll_label(row):
    """'perfect' / '78%': where the roll sits in its tier's range (from the item text), else the RePoE estimate."""
    pct = row.get("roll_pct")
    if row.get("roll_src") == "tier" and pct == 100:
        return "perfect"
    return f"{pct}%"


def tier_code(code):
    """The trade site's 'P3' / 'S1' (prefix / suffix tier) -> (3, 'P'); anything else -> (None, code)."""
    code = (code or "").strip()
    if len(code) >= 2 and code[0] in "PS" and code[1:].isdigit():
        return int(code[1:]), code[0]
    return None, code


def tier_colors(n, bg):
    """(fg, bg) of a tier pill: T1 bright accent, T2 accent, T3+ quiet (in PoE tier 1 is the best)."""
    if n == 1:
        return T.GOLD_HI, T.blend(T.GOLD, bg, 0.72)
    if n == 2:
        return T.GOLD, T.blend(T.GOLD, bg, 0.84)
    return T.MUTED, T.blend(T.MUTED, bg, 0.88)


def tier_pill(parent, n, bg, text=None):
    fg, pill = tier_colors(n, bg)
    return tk.Label(parent, text=text or f"T{n}", fg=fg, bg=pill, font=(T.FONT, 7, "bold"), padx=4, bd=0)


def tier_label(row):
    """'"Hale" 70-79': the tier's name and the range that tier rolls in (the tier number itself is the pill)."""
    text = row.get("tier_text") or ""
    if row.get("tier") and text.startswith(f"T{row['tier']}"):
        text = text[len(f"T{row['tier']}"):].strip()
    rng = row.get("range")
    if rng:
        def f(x):
            return f"{x:g}" if float(x).is_integer() else f"{x:.2f}".rstrip("0")
        text = (text + "  " if text else "") + f"{f(rng[1])}–{f(rng[2])}"
    return text


def age_text(iso):
    try:
        t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
        s = (dt.datetime.now(dt.timezone.utc) - t).total_seconds()
    except Exception:
        return ""
    if s < 90:
        return "now"
    if s < 3600:
        return f"{int(s // 60)}m"
    if s < 86400:
        return f"{int(s // 3600)}h"
    return f"{int(s // 86400)}d"


PACE_COLOR = {"fast": T.EMERALD, "steady": T.MUTED, "slow": T.AMBER}


def pace_text(res, money=lambda c: f"{c:g}c"):
    """(pace, colour, gone) for the lines under LISTINGS: the market's pace from listing ages, and what went since
    your last run of this same search. Both say what they are measured from - neither is a sale."""
    from .. import pace
    p = res.get("pace")
    g = pace.gone_text(res.get("gone"), res.get("gone_since"), fmt=money)
    return (p["text"] if p else ""), PACE_COLOR.get((p or {}).get("label"), T.MUTED), g[:1].upper() + g[1:]


LISTINGS_SHOWN = 6                        # listing rows shown before "Show N more"


class PriceTab(tk.Frame):
    def __init__(self, app, parent):
        super().__init__(parent, bg=T.GLASS)
        self.app = app
        self.state = None
        self._debounce = None
        self._row_widgets = []
        self.side = app.__dict__.get("market")           # the market panel beside the overlay (None: one column)
        self.scroll = ScrollFrame(self)
        self.scroll.pack(fill="both", expand=True)
        self.on_wheel = self.scroll.on_wheel
        body = self.scroll.body
        pad = {"padx": 10}

        # item card -----------------------------------------------------------------------
        self.card = card(body, accent=T.EDGE)
        self.card.pack(fill="x", pady=(10, 6), **pad)
        self._lower, self._lower_on = [], True
        inner = tk.Frame(self.card, bg=T.GLASS2)
        inner.pack(side="left", fill="both", expand=True)
        row = tk.Frame(inner, bg=T.GLASS2)
        row.pack(fill="x", padx=14, pady=(12, 0))
        self.preview = tk.Label(row, bg=T.GLASS2, bd=0, fg=T.DIM, text="", font=(T.FONT, 10))
        self._pv_ref = None
        mid = self._mid = tk.Frame(row, bg=T.GLASS2)
        mid.pack(side="left", fill="x", expand=True)
        self.name = _lbl(mid, "", T.TEXT, 16, True, T.GLASS2, anchor="w", justify="left", wraplength=300)
        self.name.configure(font=(T.DISPLAY, 16, "bold"))
        self.name.pack(anchor="w")
        self.base = _lbl(mid, "", T.MUTED, 9, False, T.GLASS2, anchor="w")
        self.base.pack(anchor="w")
        self.base_tip = _lbl(mid, "", T.DIM, 7, False, T.GLASS2, anchor="w")
        self.base_tip.pack(anchor="w")
        for w in (self.name, self.base, self.base_tip):                        # click the name: this base only <-> any of the kind
            w.bind("<Button-1>", lambda e: self._toggle_base())
        self.hint = tk.Frame(mid, bg=T.GLASS2)                 # the idle hint: 'Hover an item and press [Ctrl] + [D]'
        right = tk.Frame(row, bg=T.GLASS2)
        right.pack(side="right", anchor="n")
        self.price_big = Money(right, app.icons, bg=T.GLASS2, size=16)
        self.price_big.pack(anchor="e")
        self.price_alt = Money(right, app.icons, bg=T.GLASS2, size=10, bold=False)
        self.price_alt.pack(anchor="e")
        self.price_sub = _lbl(right, "", T.MUTED, 8, False, T.GLASS2)
        self.price_sub.pack(anchor="e")
        self.memory = _lbl(right, "", T.DIM, 7, False, T.GLASS2)    # earlier runs of this same search
        self.memory.pack(anchor="e")
        from .filtermenu import FilterChip
        self.filter_chip = FilterChip(right, app, bg=T.GLASS2)    # how your loot filter shows it; click to retier
        self.props = tk.Frame(inner, bg=T.GLASS2)
        self.props.pack(fill="x", padx=14, pady=(8, 0))
        self.flags = tk.Frame(inner, bg=T.GLASS2)
        self.flags.pack(fill="x", padx=14)
        self.unid_box = tk.Frame(inner, bg=T.GLASS2)            # unidentified unique: which one is it?
        self.unid_box.pack(fill="x", padx=14)
        self.vaal_box = tk.Frame(inner, bg=T.GLASS2)            # "Should I vaal it?" on uncorrupted uniques
        self.vaal_box.pack(fill="x", padx=14)
        self._vaal_price = None
        self.ninja_line = Money(inner, app.icons, bg=T.GLASS2, size=8, bold=False)
        self.ninja_line.pack(fill="x", padx=14, pady=(4, 0), anchor="w")
        # why the price is what it is (pricing.why) and stash-tab notes to copy (pricing.tags)
        self.why_line = _lbl(inner, "", T.DIM, 8, False, T.GLASS2, anchor="w", justify="left", wraplength=540)
        self.why_line.pack(fill="x", padx=14, pady=(2, 0))
        self.tag_row = tk.Frame(inner, bg=T.GLASS2)
        self.tag_row.pack(fill="x", padx=14, pady=(2, 12))
        self.msg = _lbl(inner, "", T.CORAL, 9, False, T.GLASS2, anchor="w", justify="left", wraplength=500)
        self._show_idle()

        # listings, what was searched and the price spread: beside the overlay in the market panel (so the item and
        # its filters fit on one screen), or above the filters when the panel is switched off
        side = self.side
        mp = side.inner if side is not None else body
        mpad = {"padx": 8} if side is not None else pad
        self._wrap = side.wraplength() if side is not None else 520
        lh = tk.Frame(mp, bg=T.GLASS)
        self.list_title = _lbl(lh, "LISTINGS", T.DIM, 8, True)
        self.list_title.pack(side="left")
        self.open_btn = Button(lh, "Open on trade site ↗", self.open_web, kind="glass", height=24, size=8,
                               color=T.CYAN)
        self.open_btn.pack(side="right")
        self.live_btn = Button(lh, "Live ↗", self.open_live, kind="glass", height=24, size=8, color=T.EMERALD)
        self.live_btn.pack(side="right", padx=(0, 6))
        self.results = tk.Frame(mp, bg=T.GLASS)
        # how fast this market moves (listing ages) and what went since your last run of the same search (pace.py)
        self.pace_line = _lbl(mp, "", T.MUTED, 8, False, anchor="w", justify="left", wraplength=self._wrap + 20)
        self.gone_line = _lbl(mp, "", T.MUTED, 8, False, anchor="w", justify="left", wraplength=self._wrap + 20)
        self.note = _lbl(mp, "", T.DIM, 8, False, anchor="w", justify="left", wraplength=self._wrap + 20)
        gwrap = card(mp)
        self.graph = TrendGraph(gwrap, app.anim, width=(side.W - 24) if side is not None else 560,
                                height=118 if (side is not None or app.cfg.get("listings_first", True)) else 150)
        self.graph.pack(fill="x", padx=2, pady=2)
        market = [(lh, dict(fill="x", pady=(4, 2), **mpad)),
                  (self.pace_line, dict(fill="x", padx=mpad["padx"] + 2)),
                  (self.gone_line, dict(fill="x", padx=mpad["padx"] + 2, pady=(0, 2))),
                  (self.results, dict(fill="x", **mpad)),
                  (self.note, dict(fill="x", padx=mpad["padx"] + 2, pady=(2, 6))),
                  (gwrap, dict(fill="x", pady=(4, 8), **mpad))]

        # options + chips --------------------------------------------------------------------------------
        self.opts = tk.Frame(body, bg=T.GLASS)
        # filters -------------------------------------------------------------------------------------------
        head = tk.Frame(body, bg=T.GLASS)
        _lbl(head, "FILTERS", T.DIM, 8, True).pack(side="left")
        # quick broadness: every roll exact, or 10 / 30% below the item's own - then search at once
        self.preset = None
        self.preset_chips = {}
        for key, label, pct in PRESETS:
            c = Chip(head, label, False, command=lambda _on, k=key, p=pct: self.apply_preset(k, p), height=22)
            c.pack(side="left", padx=(8 if not self.preset_chips else 3, 0))
            self.preset_chips[key] = c
        self.search_btn = Button(head, "Search", self._search_clicked, kind="gold", width=100, height=30)
        self.search_btn.pack(side="right")
        self.reset_btn = Button(head, "Reset", self.reset, kind="glass", height=28, size=8)
        self.reset_btn.pack(side="right", padx=8)
        self.filters = tk.Frame(body, bg=T.GLASS)
        main = [(self.opts, dict(fill="x", pady=(6, 0), **pad)), (head, dict(fill="x", pady=(10, 2), **pad)),
                (self.filters, dict(fill="x", pady=(0, 12), **pad))]
        if side is not None:
            for w, kw in market:                          # the panel shows and hides as a whole
                w.pack(**kw)
            self._lower = main
        elif app.cfg.get("listings_first", True):         # the price and who sells it first, filters below
            self._lower = market + main
        else:
            self._lower = main + market
        for w, kw in self._lower:
            w.pack(**kw)
        self._lower_on = True
        self._set_lower(self.state is not None)

    # -- helpers --------------------------------------------------------------------------------------
    @staticmethod
    def _clear(frame):
        kids = frame.winfo_children()
        for w in kids:
            w.destroy()
        if kids and isinstance(frame, tk.Frame):
            frame.configure(height=1)       # Tk keeps an emptied frame at its old size (a gap the last Vaal box left)

    def _discard(self, frame):
        """Take a frame's children off screen now and destroy them a moment later. On Windows every Tk widget is a
        native window (about 0.5 ms each to destroy): clearing the last item's filters and listings that way held up
        drawing the next item by ~150 ms. Taken-down children are marked `_discarded`."""
        kids = frame.winfo_children()
        if not kids:
            return
        for w in kids:
            try:
                mgr = w.winfo_manager()
                if mgr == "pack":
                    w.pack_forget()
                elif mgr == "grid":
                    w.grid_forget()
                elif mgr == "place":
                    w.place_forget()
            except tk.TclError:
                pass
            w._discarded = True
        trash = self.__dict__.setdefault("_trash", [])
        trash.extend(kids)
        if self.__dict__.get("_trash_job") is None:
            self._trash_job = self.after(1500, self._empty_trash)

    def _empty_trash(self):
        self._trash_job = None
        trash, self._trash = self.__dict__.get("_trash") or [], []
        for w in trash:
            try:
                w.destroy()
            except tk.TclError:
                pass

    def _engine(self):
        return self.app.engine

    # -- states ---------------------------------------------------------------------------------------------
    @staticmethod
    def _money_text(chaos, div):
        """'1.00 div' when it is worth about a divine or more, else '122c'."""
        if div and chaos >= div * 0.9:
            return f"{T.fmt_amount(chaos / div, True)} div"
        return f"{T.fmt_amount(chaos)}c"

    def _amounts(self, chaos, div):
        """(main parts, alt parts) for a chaos amount: divines when it is worth one or more, else chaos,
        each followed by the real currency icon."""
        eng = self._engine()
        ci, di = eng.currency_icon("chaos"), eng.currency_icon("divine")
        if div and chaos >= div * 0.9:
            return ([(T.fmt_amount(chaos / div, True), di)], [(f"\u2248 {T.fmt_amount(chaos)}", ci, T.MUTED, 10)])
        alt = [(f"\u2248 {T.fmt_amount(chaos / div, True)}", di, T.MUTED, 10)] if div else []
        return ([(T.fmt_amount(chaos), ci)], alt)

    def _update_preview(self, state):
        """Real artwork: the card art for divination cards, otherwise the item's own icon."""
        if state is not self.state:
            return
        ph = None
        icons = self.app.icons
        if state.get("art_url"):
            ph = icons.photo(state["art_url"], (T.px(86), T.px(118)), on_ready=lambda: self._update_preview(state))
        if ph is None and state.get("icon_url"):
            ph = icons.photo(state["icon_url"], T.px(58), on_ready=lambda: self._update_preview(state))
        if ph is not None:
            self._pv_ref = ph
            self.preview.configure(image=ph, text="", width=ph.width(), height=ph.height())
        else:
            col = T.rarity_color(state.get("rarity"), state.get("category"))
            ph = fx.cached_photo(("ph", T.px(58), col), lambda: gfx.placeholder_icon(T.px(58), col))
            self._pv_ref = ph
            if ph is not None:
                self.preview.configure(image=ph, text="", width=ph.width(), height=ph.height())
            else:
                self.preview.configure(image="", text="\u25c7", width=4, height=2)

    def _set_lower(self, on):
        """Graph / filters / listings only make sense once an item is loaded; the idle and error states show just the card."""
        if self.side is not None:
            if on and self.app.current_tab == "price":
                self.side.open()
            elif not on:
                self.side.collapse_quietly()
        if on == self._lower_on:
            return
        self._lower_on = on
        for w, opts in self._lower:
            if on:
                w.pack(**opts)
            else:
                w.pack_forget()

    def _hotkey(self):
        return (self.app.cfg.get("hotkeys") or {}).get("check", "ctrl+d")

    def refresh_hint(self):
        """The hotkey changed in Settings: rewrite the idle hint if it is showing."""
        if self.state is None and not self.msg.winfo_ismapped():
            self._show_idle()

    def _show_idle(self):
        """Nothing priced yet: a calm prompt with the hotkey drawn as key labels."""
        self.state = None
        self.msg.pack_forget()
        self.preview.pack_forget()
        if hasattr(self, "_lower"):
            self._set_lower(False)
        self.card.accent.configure(bg=T.EDGE)
        self.name.configure(text="Price Check", fg=T.GOLD, font=(T.DISPLAY, 17, "bold"))
        self.base.configure(text="Hover an item in the game and press")
        self.name.configure(cursor=""), self.base.configure(cursor=""), self.base_tip.configure(text="", cursor="")
        for w in self.hint.winfo_children():
            w.destroy()
        keycap_row(self.hint, self._hotkey(), bg=T.GLASS2, size=9).pack(anchor="w", pady=(6, 0))
        self.hint.pack(anchor="w")
        self.price_big.set([])
        self.price_alt.set([])
        self.price_sub.configure(text="")
        self.memory.configure(text="")
        if self.__dict__.get("pace_line") is not None:          # _show_idle runs before the market side is built
            self.pace_line.configure(text="")
            self.gone_line.configure(text="")
        self.ninja_line.set([])
        self._show_why(None, None, None)
        self._clear(self.props)
        self._clear(self.flags)
        self._pv_ref = None
        self.preview.configure(image="", text="", width=1, height=1)

    def show_error(self, msg):
        self.state = None
        self.hint.pack_forget()
        self.preview.pack_forget()
        self._set_lower(False)
        self.card.accent.configure(bg=T.CORAL)
        self._clear(self.props)
        self._clear(self.flags)
        self.name.configure(text="Could not read the item", fg=T.CORAL, font=(T.DISPLAY, 16, "bold"))
        self.name.configure(cursor=""), self.base.configure(cursor=""), self.base_tip.configure(text="", cursor="")
        self.base.configure(text="")
        self.price_big.set([])
        self.price_alt.set([])
        self.price_sub.configure(text="")
        self.memory.configure(text="")
        if self.__dict__.get("pace_line") is not None:          # _show_idle runs before the market side is built
            self.pace_line.configure(text="")
            self.gone_line.configure(text="")
        self.ninja_line.set([])
        self._show_why(None, None, None)
        self._pv_ref = None
        self.preview.configure(image="", text="", width=1, height=1)
        self.msg.configure(text=msg)
        self.msg.pack(fill="x", padx=14, pady=(0, 12))
        self.graph.clear("-")

    def show_item(self, state):
        self.state = state
        self.msg.pack_forget()
        self.hint.pack_forget()
        self._set_lower(True)
        self.preview.pack(side="left", padx=(0, 12), before=self._mid)
        col = T.rarity_color(state["rarity"], state["category"])
        self.card.accent.configure(bg=col)
        self.name.configure(text=state["display_name"] or "?", fg=col, font=(T.DISPLAY, 16, "bold"))
        self._base_hint(state)
        self.price_big.set([("...", None, T.GOLD)])
        self.price_alt.set([])
        self.price_sub.configure(text="")
        self.memory.configure(text="")
        if self.__dict__.get("pace_line") is not None:          # _show_idle runs before the market side is built
            self.pace_line.configure(text="")
            self.gone_line.configure(text="")
        self.ninja_line.set([])
        self._show_why(None, None, None)
        self._update_preview(state)
        self._show_filter_chip(state)
        self._clear(self.props)
        from ..items import PROP_COLORS
        for k, v in state["props"][:8]:
            f = tk.Frame(self.props, bg=T.GLASS2)
            f.pack(side="left", padx=(0, 12))
            _lbl(f, k + " ", T.DIM, 8, False, T.GLASS2).pack(side="left")
            _lbl(f, v, PROP_COLORS.get(k, T.TEXT), 8, True, T.GLASS2).pack(side="left")
        self._clear(self.flags)
        for flag in sorted(state["ctx"]["flags"]):
            c = T.FLAG_COLORS.get(flag, T.VIOLET)
            _lbl(self.flags, flag.upper(), c, 7, True, T.GLASS2).pack(side="left", padx=(0, 8), pady=(4, 0))
        from .. import dust
        d = dust.for_item(state.get("parsed") or {})
        if d:                                            # what Faustus gives for it (its own ilvl / quality / influence)
            _lbl(self.flags, f"◆ {d:,} DUST", T.GOLD_LO, 7, True, T.GLASS2).pack(side="right", pady=(4, 0))
        self._unid_tiles(state)
        self._vaal_price = None
        self._vaal_start(state)
        self.graph.clear("Loading price history...")
        self._build_options(state)
        self._mark_preset(None)                           # a new item starts from the smart defaults
        self._build_filters(state)
        self._discard(self.results)
        _lbl(self.results, "Searching...", T.MUTED, 9).pack(anchor="w", pady=6)
        self.note.configure(text="")
        self.scroll.to_top()
        if self.side is not None:
            self.side.to_top()

    # -- unidentified uniques ------------------------------------------------------------------------------------
    UNID_COLS = 4

    def show_unid(self, state):
        """An unidentified unique that several uniques can be: ask which one before any price is shown."""
        if state is not self.state:
            return
        self._unid_tiles(state)
        self.list_title.configure(text="LISTINGS")
        self.price_big.set([("?", None, T.DIM)])
        self.price_sub.configure(text="pick which unique it is")
        self.ninja_line.set([])
        self._show_why(None, None, None)
        self.graph.clear("Pick a unique to see its price")
        self._discard(self.results)
        _lbl(self.results, "Unidentified: the game only shows the base, so pick which unique it is above. It is then "
             "searched among other unidentified copies.", T.MUTED, 9, wraplength=520, justify="left"
             ).pack(anchor="w", pady=6)
        self.search_btn.configure(text="Search", state="disabled")

    def _unid_tiles(self, state):
        self._clear(self.unid_box)
        unid = state.get("unid") or {}
        cands = unid.get("candidates") or []
        if len(cands) < 2:
            return
        pick = unid.get("pick")
        head = (f"Unidentified · priced as {pick} · click another to switch" if pick
                else f"Unidentified {state['parsed'].get('base') or ''} · which unique is it?")
        _lbl(self.unid_box, head, T.GOLD if not pick else T.MUTED, 8, not pick, T.GLASS2, anchor="w"
             ).pack(anchor="w", pady=(6, 2))
        grid = tk.Frame(self.unid_box, bg=T.GLASS2)
        grid.pack(fill="x")
        div = self._engine().ninja.chaos_per_div() if self._engine() else None
        for i, c in enumerate(cands):
            self._unid_tile(grid, state, c, c["name"] == pick, div).grid(
                row=i // self.UNID_COLS, column=i % self.UNID_COLS, padx=(0, 6), pady=(0, 6), sticky="nsew")
        for col in range(self.UNID_COLS):
            grid.grid_columnconfigure(col, weight=1, uniform="unid")

    def _unid_tile(self, parent, state, cand, selected, div):
        edge = T.GOLD if selected else T.EDGE
        tile = tk.Frame(parent, bg=T.GLASS3 if selected else T.GLASS, highlightthickness=1,
                        highlightbackground=edge, highlightcolor=edge, cursor="hand2")
        bg = tile.cget("bg")
        icon = tk.Label(tile, bg=bg, bd=0)
        icon.pack(pady=(6, 2))

        def set_icon():
            ph = self.app.icons.photo(cand.get("icon"), T.px(40), on_ready=set_icon) if cand.get("icon") else None
            if ph is None:
                ph = fx.cached_photo(("ph", 40, T.RARITY["unique"]),
                                     lambda: gfx.placeholder_icon(T.px(40), T.RARITY["unique"]))
            icon.configure(image=ph)
            icon.image = ph
        set_icon()
        name = _lbl(tile, cand["name"], T.RARITY["unique"], 8, True, bg, wraplength=120, justify="center")
        name.pack(padx=4)
        if cand.get("chaos"):
            price = _lbl(tile, "≈ " + self._money_text(cand["chaos"], div), T.GOLD, 8, False, bg)
        else:
            price = _lbl(tile, "not on poe.ninja", T.DIM, 7, False, bg)
        price.pack(pady=(0, 6))

        def pick(_e=None):
            eng = self._engine()
            if not eng or selected:
                return
            threading.Thread(target=eng.pick_unid, args=(state, cand["name"]), daemon=True,
                             name="unid-pick").start()

        def hover(on):
            if not selected:
                for w in (tile, icon, name, price):
                    w.configure(bg=T.GLASS3 if on else T.GLASS)
        for w in (tile, icon, name, price):
            w.bind("<Button-1>", pick)
            w.bind("<Enter>", lambda _e: hover(True))
            w.bind("<Leave>", lambda _e: hover(False))
        return tile

    # -- should I vaal it? ----------------------------------------------------------------------------------------
    def _vaal_start(self, state):
        from .. import vaal
        self._clear(self.vaal_box)
        parsed = state.get("parsed") or {}
        if not vaal.can_vaal(parsed):
            return
        row = tk.Frame(self.vaal_box, bg=T.GLASS2)
        row.pack(fill="x", pady=(6, 0))
        Button(row, "Vaal it?", lambda: self._vaal_scan(state), kind="glass", height=24, size=8,
               color=T.CORAL).pack(side="left")
        _lbl(row, "expected value of a Vaal Orb, from one search of corrupted copies", T.DIM, 8, False,
             T.GLASS2).pack(side="left", padx=8)

    def _vaal_scan(self, state):
        from .. import vaal
        if state is not self.state:
            return
        if not self._vaal_price:
            self.app.status("Wait for the price first - the expected value is compared with it", "info")
            return
        self._clear(self.vaal_box)
        _lbl(self.vaal_box, "Searching corrupted copies...", T.MUTED, 8, False, T.GLASS2).pack(anchor="w", pady=(6, 0))
        parsed = state["parsed"]

        def done(res, rows):
            if state is not self.state:
                return
            if res is None:
                self._clear(self.vaal_box)
                _lbl(self.vaal_box, f"Corruption search failed: {rows}", T.CORAL, 8, False, T.GLASS2,
                     wraplength=500, justify="left").pack(anchor="w", pady=(6, 0))
                return
            self._vaal_show(state, rows)
        self._engine().scan_corruptions(parsed["name"], vaal.normal_implicits(parsed), done)

    def _vaal_show(self, state, rows):
        from .. import vaal
        if state is not self.state or not vaal.can_vaal(state.get("parsed") or {}):
            return
        from .. import corruptions
        parsed = state.get("parsed") or {}
        tab = corruptions.table(parsed.get("base"), parsed.get("item_level"), rows, self._vaal_price)
        iv = (tab["value"], f"game odds x prices, {tab['coverage'] * 100:.0f}% of the odds priced")             if tab["value"] is not None else None
        res = vaal.expected(self._vaal_price, rows, iv)
        self._clear(self.vaal_box)
        if not res:
            return
        fmt = lambda v: money_text(self.app, v) if v else "0c"
        _lbl(self.vaal_box, vaal.summary(res, fmt), T.EMERALD if res["gain"] >= 0 else T.CORAL, 9, True,
             T.GLASS2, anchor="w").pack(anchor="w", pady=(6, 0))
        parts = "  ·  ".join(f"{label} {fmt(v)}" for label, _c, v, _n in res["outcomes"])
        _lbl(self.vaal_box, parts, T.MUTED, 8, False, T.GLASS2, anchor="w", justify="left",
             wraplength=520).pack(anchor="w")
        _lbl(self.vaal_box, f"1/4 each: {vaal.ODDS_NOTE}; asking prices of {res['n']} corrupted copies"
             + ("; " + "; ".join(res["notes"]) if res["notes"] else ""), T.DIM, 7, False, T.GLASS2, anchor="w",
             justify="left", wraplength=520).pack(anchor="w")
        if tab["outcomes"]:
            self._corruptions(tab)

    def _corruptions(self, tab):
        """'Corruptions ▸': every implicit a Vaal Orb can add to this base - the game's odds and what copies with it
        sell for (corruptions.py)."""
        box = tk.Frame(self.vaal_box, bg=T.GLASS2)
        box.pack(fill="x", pady=(4, 0))
        best = ", ".join(f"{o['text'].split(' | ')[0]} ({money_text(self.app, o['median'])})" for o in tab["best"][:2])
        head = _lbl(box, f"Corruptions ▸  {len(tab['outcomes'])} possible implicits"
                         + (f"  ·  best sellers: {best}" if best else ""), T.GOLD, 8, True, T.GLASS2,
                    anchor="w", cursor="hand2", justify="left", wraplength=520)
        head.pack(anchor="w")
        body = tk.Frame(box, bg=T.GLASS2)

        def toggle(_e=None):
            if body.winfo_manager():
                body.pack_forget()
                head.configure(text=head.cget("text").replace("▾", "▸", 1))
                return
            if not body.winfo_children():
                self._corruption_rows(body, tab)
            body.pack(fill="x")
            head.configure(text=head.cget("text").replace("▸", "▾", 1))
        head.bind("<Button-1>", toggle)

    def _corruption_rows(self, body, tab):
        grid = tk.Frame(body, bg=T.GLASS2)
        grid.pack(fill="x", pady=(2, 0))
        for c, text in enumerate(("ODDS", "IMPLICIT", "LISTED", "MEDIAN")):
            _lbl(grid, text, T.DIM, 7, True, T.GLASS2, anchor="w").grid(row=0, column=c, sticky="w", padx=(0, 10))
        for i, o in enumerate(tab["outcomes"], 1):
            txt = o["text"] if len(o["text"]) <= 46 else o["text"][:45].rstrip() + "…"
            col = T.DIM if o["median"] is None else T.EMERALD if (o["vs"] or 0) >= 1 else T.CORAL
            cells = ((f"{o['chance'] * 100:.1f}%", T.MUTED, False), (txt, T.TEXT, False),
                     (str(o["n"]) if o["n"] else "-", T.MUTED, False))
            for c, (t, fg, bold) in enumerate(cells):
                _lbl(grid, t, fg, 8, bold, T.GLASS2, anchor="w").grid(row=i, column=c, sticky="w", padx=(0, 10))
            if o["median"] is not None:
                money_label(grid, self.app, o["median"], col).grid(row=i, column=3, sticky="w")
            else:
                _lbl(grid, "not listed", col, 8, False, T.GLASS2, anchor="w").grid(row=i, column=3, sticky="w")
        notes = ["odds = the game's spawn weights, given the Vaal Orb adds an implicit",
                 "green = sells above your price", "dearest copies and double corruptions: Items › Corruptions"]
        if not tab["ilvl_known"]:
            notes.append(f"item level unknown - item level {corruptions_default()} assumed")
        if tab["unmatched"]:
            notes.append(f"{len(tab['unmatched'])} listed implicit(s) not in the game data for this base")
        _lbl(body, ";  ".join(notes), T.DIM, 7, False, T.GLASS2, anchor="w", justify="left",
             wraplength=520).pack(anchor="w", pady=(2, 0))

    def _show_filter_chip(self, state):
        from .filtermenu import ctx_from_state
        if self.filter_chip.show_for(ctx_from_state(state)):
            self.filter_chip.pack(anchor="e", pady=(5, 0))
        else:
            self.filter_chip.pack_forget()

    def show_ninja(self, state):
        if state is not self.state:
            return
        self._update_preview(state)
        hit = state.get("ninja")
        if not hit:
            self.ninja_line.set([("poe.ninja: no entry for this item", None, T.MUTED, 8)])
            return
        stack = state["ctx"].get("stack")
        div = self._engine().ninja.chaos_per_div()
        main, alt = self._amounts(hit["chaos"], div)
        parts = [("poe.ninja  ", None, T.MUTED, 8)] + [(t, u, T.GOLD, 9) for t, u, *_ in main]
        if hit.get("change") is not None:
            arrow = "\u25b2" if hit["change"] >= 0 else "\u25bc"
            parts.append((f"{arrow} {abs(hit['change']):.1f}% / 7d   ", None, T.trend_color(hit["change"]), 8))
        if stack and stack > 1:
            m2, alt2 = self._amounts(hit["chaos"] * stack, div)
            parts.append((f"\u00d7{stack} \u2248 ", None, T.MUTED, 8))
            parts += [(t, u, T.GOLD, 9) for t, u, *_ in m2]
            parts += [(t, u, T.MUTED, 8) for t, u, *_ in alt2]
        self.ninja_line.set(parts)
        if hit.get("series"):
            self.graph.set_data(hit["series"], ("7 days ago", "now"), title=f"{hit['name']} \u00b7 poe.ninja",
                                kind="trend", fmt=T.fmt_chaos)

    def show_searching(self, state):
        if state is not self.state:
            return
        self.search_btn.configure(text="Searching...", state="disabled")

    def show_search_error(self, msg):
        self.search_btn.configure(text="Search", state="normal")
        if getattr(self, "_jump_to_results", False):
            self._jump_to_results = False
            self.scroll.to_top()
        self._discard(self.results)
        _lbl(self.results, msg, T.CORAL, 9, wraplength=self._wrap, justify="left").pack(anchor="w", pady=6)
        self.price_big.set([("-", None, T.DIM)])
        self._show_why(None, None, None)

    def show_results(self, state, res):
        if state is not self.state:
            return
        self.search_btn.configure(text="Search", state="normal")
        self._discard(self.results)
        listings = res["listings"]
        val = res.get("valuation")
        div = res.get("div_rate")
        stack = state["ctx"].get("stack") or 1
        if state.get("icon_url") is None and res.get("icon") and all("base" not in l for l in listings):
            state["icon_url"] = res["icon"]               # bulk offers: the item itself (never another base's art)
        self._update_preview(state)
        eng = self._engine()
        conf = res.get("confidence", "high")
        if val:
            unit = val["realistic"]
            shown = unit * stack if stack > 1 else unit             # a stack of 10 is priced as 10, in divines AND chaos
            main, alt = self._amounts(shown, div)
            self.price_big.set([("\u2248 ", None, T.GOLD, 16)] + [(t, u, T.GOLD, 16) for t, u, *_ in main])
            self.price_alt.set(alt)
            sub = ""
            if stack > 1:
                sub = f"\u00d7{stack} at {self._money_text(unit, div)} each  \u00b7  "
            if val.get("ninja_led"):                    # whisper offers far under poe.ninja (the why line says so)
                sub += f"poe.ninja's price  ·  whispers from {T.fmt_amount(val['floor'])}c  ·  {res['total']} listed"
            elif val.get("instant_led"):                # instant buyouts set the price (the why line says so)
                sub += f"instant from {T.fmt_amount(val['instant_floor'])}c  \u00b7  {res['total']} listed"
            else:
                sub += f"floor {T.fmt_amount(val['floor'])}c  \u00b7  {res['total']} listed"
            if val["dropped"] and not val.get("ninja_led"):
                sub += f"  \u00b7  {val['dropped']} outlier{'s' if val['dropped'] > 1 else ''} ignored"
            if conf == "low":
                sub += "  \u00b7  only a few matches - treat as a guess"
            self.price_sub.configure(text=sub, fg=T.AMBER if conf == "low" else T.MUTED)
        elif listings:
            l0 = listings[0]
            self.price_big.set([(f"{l0['amount']:g}", eng.currency_icon(l0["currency"]), T.GOLD, 16)])
            self.price_alt.set([])
            self.price_sub.configure(text=f"{res['total']} listed", fg=T.MUTED)
        else:
            self.price_big.set([("no matches", None, T.AMBER, 14)])
            self.price_alt.set([])
            self.price_sub.configure(text="no instant buyouts with these filters - turn off 'Instant buyout' to see "
                                          "whisper listings" if res.get("instant") else
                                     "nothing is listed with these filters", fg=T.MUTED)
        self._show_why(state, res, val)
        from .. import historydb
        self.memory.configure(text=historydb.recap_text(res.get("recap"), (val or {}).get("realistic"), res.get("total")))
        if val:
            self._vaal_price = val["realistic"]
            cached = self._engine().cached_corruptions((state.get("parsed") or {}).get("name"))
            if cached and cached[0] is not None:
                self._vaal_show(state, cached[1])
        if val and not (state.get("ninja") or {}).get("series") and len(val["values"]) >= 2:
            vals = val["values"]
            marker = min(vals.index(min(vals, key=lambda v: abs(v - val["realistic"]))) / (len(vals) - 1), 1)
            self.graph.set_data(vals, ("cheapest", f"#{len(vals)}"), title="Listing spread (cheapest \u2192 dearest)",
                                kind="spread", marker=marker)
        elif not val and not (state.get("ninja") or {}).get("series"):
            self.graph.clear("No price data")
        self.list_title.configure(text=f"LISTINGS  \u00b7  {res.get('stage', '')}")
        if not listings:
            _lbl(self.results, "Nothing is listed with these filters.", T.MUTED, 9).pack(anchor="w", pady=(6, 2))
            row = tk.Frame(self.results, bg=T.GLASS)
            row.pack(anchor="w", pady=(2, 6))
            Button(row, "Loosen rolls 20%", self._loosen, kind="glass", height=26, size=8).pack(side="left")
            Button(row, "Price the base only", self._base_only, kind="glass", height=26, size=8,
                   color=T.CYAN).pack(side="left", padx=6)
        wanted = searched_norms(state)
        shown = listings[:self._engine().cfg.get("listings_fetch", 10)]
        first = shown[:LISTINGS_SHOWN] if len(shown) > LISTINGS_SHOWN + 1 else shown
        for l in first:
            self._listing_row(l, wanted)
        if len(first) < len(shown):
            more = tk.Label(self.results, text=f"Show {len(shown) - len(first)} more  ▾", fg=T.GOLD, bg=T.GLASS,
                            font=(T.FONT, 8, "bold"), cursor="hand2")
            more.pack(anchor="w", padx=4, pady=(2, 0))

            def show_rest(_e=None, rest=shown[len(first):], more=more):
                more.destroy()
                for l in rest:
                    self._listing_row(l, wanted)
            more.bind("<Button-1>", show_rest)
        self.note.configure(text=self._scope_text(state, res))
        text, col, gone = pace_text(res, lambda c: self._money_text(c, div))
        self.pace_line.configure(text=text, fg=col)
        self.gone_line.configure(text=gone)

    def _scope_text(self, state, res):
        """What was actually searched - so a price can never be mistaken for another search's price."""
        stage = res.get("stage")
        if stage == "bulk exchange":
            from .. import trade
            div = res.get("div_rate")
            stack = (state.get("parsed") or {}).get("stack") or None
            text = trade.depth_text(res.get("depth"), lambda c: self._money_text(c, div),
                                    stack if stack and stack > 1 else None)
            return text
        n = res.get("n_filters", 0)
        mods = f"{n} filter{'s' if n != 1 else ''}" if n else "no modifier filters"
        p = state.get("parsed") or {}
        pick = (state.get("unid") or {}).get("pick")
        if pick:
            unid_on = any(c["key"] == "unidentified" and c["enabled"] for c in state.get("chips") or ())
            what = f"{'unidentified ' if unid_on else ''}{pick}"
        elif res.get("scope") == "category":
            what = f"any {'white' if res.get('rarity') == 'normal' else 'non-unique'} {p.get('item_class') or 'item'}"
        else:
            what = (f"{'white ' if res.get('rarity') == 'normal' else ''}base type "
                    f"{state['item'].get('type') or state['display_name']}")
        text = f"Searched: {what}  \u00b7  {mods}"
        if state.get("how") == "viscera tier":
            text += "  \u00b7  Lesser / Greater are one type on the site: the modifier's roll tells them apart"
        if res.get("instant"):
            text += "  \u00b7  instant buyouts only"
        if res.get("collapsed"):
            text += "  \u00b7  one listing per seller"
        if res.get("listed_within"):
            text += f"  \u00b7  listed within {LISTED_LABEL.get(res['listed_within'], res['listed_within'])}"
        if res.get("cached"):
            text += "  \u00b7  from the last minute"
        if state.get("learned"):
            n = state["learned"]
            text += f"  \u00b7  {n} filter{'s' if n != 1 else ''} ticked by your habits (bulb)"
        n = sum(1 for r in state.get("rows") or () if r.get("learned_min") and r.get("enabled"))
        if n:
            text += f"  \u00b7  {n} minimum{'s' if n != 1 else ''} set the way you usually loosen them (bulb)"
        if stage not in (None, "exact"):
            text = f"No exact matches - modifiers kept, but {stage}.   " + text
        return text

    def _loosen(self):
        st = self.state
        if not st:
            return
        for r in st["rows"]:
            if r["enabled"] and r["kind"] == "stat" and r.get("min"):
                r["min"] = int(r["min"] * 0.8) if r["min"] > 0 else r["min"]
        self._build_filters(st)
        self.search()

    def _base_only(self):
        st = self.state
        if not st:
            return
        for r in st["rows"]:
            r["enabled"] = False
        self._build_filters(st)
        self.search()

    def _listing_row(self, l, wanted=frozenset()):
        outer = tk.Frame(self.results, bg=T.GLASS)
        outer.pack(fill="x", pady=2)
        f = card(outer)
        f.pack(fill="x")
        dot = STATUS_COLOR.get(l.get("status") or "online", T.EMERALD)
        _lbl(f, "●", dot, 8, False, T.GLASS2).pack(side="left", padx=(10, 4), pady=6)
        icon = self._engine().currency_icon(l["currency"])
        m = Money(f, self.app.icons, bg=T.GLASS2, size=10)
        m.set([(f"{l['amount']:g}" + ("" if icon else f" {l['currency']}"), icon, T.GOLD, 10)])
        m.pack(side="left")
        if l.get("stock"):
            _lbl(f, f"stock {l['stock']}", T.DIM, 8, False, T.GLASS2).pack(side="left", padx=(0, 8))
        info = l.get("item")
        seller = _lbl(f, l.get("account", "")[:24] + ("  ▾" if info else ""), T.MUTED, 8, False, T.GLASS2)
        seller.pack(side="left", padx=(6, 0))
        if l.get("bait"):
            tag = tk.Label(f, text="bait?", fg=T.CORAL, bg=T.blend(T.CORAL, T.GLASS2, 0.85), font=(T.FONT, 7, "bold"),
                           padx=4)
            tag.pack(side="left", padx=(6, 0))
        if l.get("instant"):
            # instant buyout: no whisper - the trade site's "Travel to Hideout" buys it (opened on that listing)
            btn = tk.Label(f, text="⌂ buy ↗", fg=T.GOLD, bg=T.GLASS2, font=(T.FONT, 8, "bold"), cursor="hand2")
            btn.pack(side="right", padx=10)
            btn.bind("<Button-1>", lambda e, l=l, b=btn: self._buy(l, b))
        else:
            btn = tk.Label(f, text="⧉ whisper", fg=T.CYAN, bg=T.GLASS2, font=(T.FONT, 8), cursor="hand2")
            btn.pack(side="right", padx=10)
            btn.bind("<Button-1>", lambda e, l=l, b=btn: self._copy(l, b))
        _lbl(f, age_text(l.get("indexed", "")), T.DIM, 8, False, T.GLASS2).pack(side="right", padx=4)
        if l.get("bait"):
            _lbl(outer, l["bait"], T.CORAL, 7, False, anchor="w", justify="left",
                 wraplength=self._wrap - 10).pack(fill="x", padx=(16, 4))
        if not info:
            return outer
        detail = {"frame": None}

        def toggle(_e=None):
            if detail["frame"] is not None:
                if detail["frame"].winfo_exists():
                    detail["frame"].destroy()
                detail["frame"] = None
                seller.configure(text=l.get("account", "")[:24] + "  ▾", fg=T.MUTED)
                return
            try:
                detail["frame"] = self._listing_detail(outer, info, wanted)
            except Exception:
                log.exception("listing details failed")
                for w in outer.winfo_children()[1:]:          # never leave half a panel behind
                    w.destroy()
                return
            seller.configure(text=l.get("account", "")[:24] + "  ▴", fg=T.TEXT)
        outer.toggle_detail = toggle
        for w in {f, seller, m, *f.winfo_children()}:     # a set: each widget bound once, one click = one toggle
            if w is not btn:
                w.configure(cursor="hand2")
                w.bind("<Button-1>", toggle, add="+")
        return outer

    def _listing_detail(self, parent, info, wanted):
        """The listed item, as its tooltip would show it: name, base, properties, item level, sockets and every modifier
        with its tier and roll range. A mod that one of your ticked filters searched for gets a gold check, so you can
        see what else this copy has (or lacks) and why it costs what it costs."""
        d = tk.Frame(parent, bg=T.GLASS, highlightthickness=1, highlightbackground=T.EDGE)
        head = tk.Frame(d, bg=T.GLASS)
        head.pack(fill="x", padx=10, pady=(6, 2))
        col = T.rarity_color(info.get("rarity"))
        if info.get("name"):
            _lbl(head, info["name"], col, 9, True).pack(side="left")
        _lbl(head, info.get("type", ""), col if not info.get("name") else T.MUTED, 9, not info.get("name")).pack(
            side="left", padx=(6 if info.get("name") else 0, 0))
        facts = []
        if info.get("ilvl"):
            facts.append(f"iLvl {info['ilvl']}")
        if (info.get("links") or 0) >= 5:
            facts.append(f"{info['links']}L")
        elif info.get("sockets"):
            facts.append(info["sockets"])
        aff = info.get("affixes")
        if aff:
            facts.append(f"{aff['prefix']} prefix · {aff['suffix']} suffix")
        line = tk.Frame(d, bg=T.GLASS)
        line.pack(fill="x", padx=10)
        if facts:
            _lbl(line, "  ·  ".join(facts), T.DIM, 8).pack(side="left")
        for fl in info.get("flags") or ():
            _lbl(line, fl.title(), T.FLAG_COLORS.get(fl, T.MUTED), 8).pack(side="left", padx=(8, 0))
        if not info.get("identified", True):
            _lbl(line, "Unidentified", T.CORAL, 8).pack(side="left", padx=(8, 0))
        props = info.get("props") or ()
        if props:
            pl = tk.Frame(d, bg=T.GLASS)
            pl.pack(fill="x", padx=10, pady=(2, 0))
            for name, val in props:
                _lbl(pl, name, T.DIM, 8).pack(side="left")
                _lbl(pl, val, T.TEXT, 8, True).pack(side="left", padx=(3, 10))
        mods = info.get("mods") or ()
        if mods:
            tk.Frame(d, bg=T.EDGE, height=1).pack(fill="x", padx=10, pady=(4, 2))
        last_kind = None
        for mod in mods:
            if last_kind == "implicit" and mod["kind"] != "implicit":
                tk.Frame(d, bg=T.EDGE, height=1).pack(fill="x", padx=24, pady=2)
            last_kind = mod["kind"]
            row = tk.Frame(d, bg=T.GLASS)
            row.pack(fill="x", padx=10)
            hit = norm_stat(mod["text"]) in wanted
            _lbl(row, "✓" if hit else "", T.GOLD, 8, True, width=2).pack(side="left")
            n, side = tier_code(mod.get("tier"))
            cell = tk.Frame(row, bg=T.GLASS, width=38, height=16)     # fixed column: the mod texts line up
            cell.pack_propagate(False)
            cell.pack(side="left")
            if n:
                _lbl(cell, side, T.DIM, 7).pack(side="left")
                tier_pill(cell, n, T.GLASS).pack(side="left", padx=(2, 0))
            elif side:
                _lbl(cell, side, T.DIM, 7).pack(side="left")
            if mod.get("ranges"):
                _lbl(row, f"({mod['ranges']})", T.DIM, 8).pack(side="right")
            _lbl(row, mod["text"], T.MOD_COLORS.get(mod["kind"], T.TEXT), 8, False, anchor="w", justify="left",
                 wraplength=min(400, self._wrap - 90)).pack(side="left", fill="x")
        if info.get("note"):
            _lbl(d, info["note"], T.DIM, 8).pack(anchor="w", padx=10, pady=(2, 0))
        tk.Frame(d, bg=T.GLASS, height=4).pack()
        d.pack(fill="x", padx=(14, 4), pady=(0, 2))       # shown only once it is complete
        return d

    def _buy(self, l, btn, run=None):
        """Open this seller's listings of the searched item on the trade site (instant buyout only), where the site's
        own "Travel to Hideout" button buys it. One search request; the overlay itself never buys."""
        st = self.state or {}
        res = st.get("result") or {}
        if not res.get("body") or not l.get("account"):
            btn.configure(text="search again", fg=T.DIM)
            return
        from .. import livesearch
        body = livesearch.seller_query(res["body"], l["account"])
        league = st.get("league") or getattr(self._engine(), "league", None) or "Standard"
        btn.configure(text="opening…", fg=T.MUTED)

        def work():
            try:
                livesearch.open_live(league, body, live=False)
                self.app.post(lambda: btn.winfo_exists() and btn.configure(text="✓ opened", fg=T.EMERALD))
            except Exception as exc:
                self.app.post(self.app.status, f"Could not open the listing: {exc}", "error")
                self.app.post(lambda: btn.winfo_exists() and btn.configure(text="⌂ buy ↗", fg=T.GOLD))
        (run or (lambda f: __import__("threading").Thread(target=f, daemon=True, name="buy").start()))(work)

    def _show_why(self, state, res, val):
        """The 'why this price' sentence and the price notes to copy; empty while searching / without a price."""
        from .. import pricing
        if self.__dict__.get("tag_row") is None:          # _show_idle runs while the card is built
            return
        self._clear(self.tag_row)
        if not val:
            self.why_line.configure(text="")
            return
        div = res.get("div_rate")
        money = lambda c: self._money_text(c, div)
        self.why_line.configure(text="Why: " + pricing.why(val, res.get("total"), money))
        stack = (state.get("ctx") or {}).get("stack") or 1
        notes = pricing.tags(val, div, stack)
        if not notes:
            return
        _lbl(self.tag_row, "Price tag" + (f" for the stack of {stack}" if stack > 1 else "") + ":", T.DIM, 8, False,
             T.GLASS2).pack(side="left")
        for label, text in notes:
            b = tk.Label(self.tag_row, text=f"⧉ {label}  {text}", fg=T.CYAN, bg=T.GLASS2, cursor="hand2",
                         font=(T.FONT, 8))
            b.pack(side="left", padx=(10, 0))
            b.bind("<Button-1>", lambda _e, t=text, b=b, lab=label: self._copy_tag(t, b, lab))

    def _copy_tag(self, text, btn, label):
        """Copy a price note for the stash tab (one clipboard write, on your click)."""
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append(text)
        btn.configure(text=f"✓ copied {text}", fg=T.EMERALD)
        self.app.status("Price note copied: paste it into the item's note in your premium stash tab", "ok")
        self.after(1800, lambda: btn.winfo_exists() and btn.configure(text=f"⧉ {label}  {text}", fg=T.CYAN))

    def _copy(self, l, btn):
        text = trade.whisper_text(l)
        if not text:
            btn.configure(text="no whisper", fg=T.DIM)
            return
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append(text)
        btn.configure(text="\u2713 copied", fg=T.EMERALD)
        self.after(1600, lambda: btn.winfo_exists() and btn.configure(text="\u29c9 whisper", fg=T.CYAN))

    # -- options chips + filter rows -------------------------------------------------------------------------------
    def _build_options(self, state):
        self._clear(self.opts)
        _lbl(self.opts, "OPTIONS", T.DIM, 8, True).pack(side="left", padx=(0, 8))
        Chip(self.opts, "Instant buyout", state.get("instant", False), lambda on: self._set_instant(state, on),
             T.GOLD).pack(side="left", padx=2)
        if not state.get("instant"):
            Chip(self.opts, "Available only", state["online"], lambda on: self._set(state, "online", on),
                 T.EMERALD).pack(side="left", padx=2)
        if state.get("trade_category"):
            Chip(self.opts, "Exact base", state.get("exact_base", False),
                 lambda on: (self._set(state, "exact_base", on), self._base_hint(state)), T.CYAN).pack(side="left", padx=2)
        cyc = {None: "Corrupted: any", True: "Corrupted: yes", False: "Corrupted: no"}
        cb = Chip(self.opts, cyc[state["corrupted"]], state["corrupted"] is not None, None, T.CORAL)

        def cycle(_e=None):
            order = [None, True, False]
            state["corrupted"] = order[(order.index(state["corrupted"]) + 1) % 3]
            cb.configure(text=cyc[state["corrupted"]])
            cb.on = state["corrupted"] is not None
            cb._style()
            self._changed()
        cb.unbind("<Button-1>")
        cb.bind("<Button-1>", cycle)
        cb.pack(side="left", padx=2)
        for chip in state["chips"]:
            Chip(self.opts, chip["label"], chip["enabled"],
                 lambda on, c=chip: (c.__setitem__("enabled", on), self._changed()), T.VIOLET).pack(side="left", padx=2)

    def _set(self, state, key, val):
        state[key] = val
        self._changed()

    def _toggle_base(self):
        """The item's name is a switch: search this exact base, or any item of its kind (the Exact base chip)."""
        state = self.state
        if not state or not state.get("trade_category") or str(self.name.cget("cursor")) != "hand2":
            return                                             # idle / error card: the name is not this item's
        state["exact_base"] = not state.get("exact_base")
        self._base_hint(state)
        self._build_options(state)
        self._changed()

    def _base_hint(self, state):
        """The line under the name says what a click on the name does."""
        self.base.configure(text=state.get("base_line") or "")
        tip = ""
        if state.get("trade_category"):
            tip = ("✓ this base only  ·  click the name for any base" if state.get("exact_base")
                   else "click the name to search this base only")
        self.base_tip.configure(text=tip, fg=T.CYAN if state.get("exact_base") else T.DIM)
        cur = "hand2" if state.get("trade_category") else ""
        for w in (self.name, self.base, self.base_tip):
            w.configure(cursor=cur)

    def _set_instant(self, state, on):
        """Instant buyouts only (merchant tabs) or whisper listings too; kept for the next checks."""
        from ..config import save_config
        state["instant"] = on
        self.app.cfg["instant_only"] = on
        save_config(self.app.cfg)
        self._build_options(state)
        self._changed()

    def _build_filters(self, state):
        self._discard(self.filters)
        self._open_slider = None
        last = None
        if not state["rows"]:
            unid = state.get("unid") or {}
            text = ("No modifiers to filter - searched by name." if unid.get("pick") or state["item"].get("unique")
                    else "Pick which unique it is first." if unid else
                    "No modifiers recognised - searching by base only.")
            _lbl(self.filters, text, T.MUTED, 9).pack(anchor="w", pady=4)
        for row in state["rows"]:
            if row["section"] != last:
                last = row["section"]
                self._section(self.filters, last.upper())
            self._filter_row(row)
        self._unmatched_block(state)
        self._add_box(state)

    # -- rescue tools: suggestions for unreadable lines + type-to-add modifier search ----------------------
    def _chip_label(self, parent, text, color, command):
        return Button(parent, text, command, kind="glass", height=24, size=8, color=color)

    def _unmatched_block(self, state):
        info = state.get("unmatched_info") or []
        quiet = state.get("unsearchable") or []
        if quiet:
            _lbl(self.filters, "Not searchable on the trade site: " + "; ".join(q[:60] for q in quiet[:6]),
                 T.MUTED, 8, wraplength=520, justify="left").pack(anchor="w", pady=(10, 0))
        if not info:
            return
        section_label(self.filters, "Could not read \u2014 tap the right modifier", T.AMBER).pack(fill="x", pady=(12, 3))
        for u in list(info):
            box = tk.Frame(self.filters, bg=T.GLASS)
            box.pack(fill="x", pady=2)
            _lbl(box, f'"{u["text"][:70]}"', T.MUTED, 8, wraplength=520, justify="left").pack(anchor="w")
            row = tk.Frame(box, bg=T.GLASS)
            row.pack(anchor="w")
            val = u["nums"][0] if u["nums"] else None
            for sug in u["suggestions"]:
                preview = render_text({"text": sug["text"], "nums": [val] if val is not None else [],
                                       "value": val})
                self._chip_label(row, "+ " + preview[:48], T.CYAN,
                                 lambda sug=sug, val=val, u=u: self._add_stat(state, sug, val, u)).pack(
                    side="left", padx=(0, 4), pady=1)

    def _add_box(self, state):
        section_label(self.filters, "Add modifier \u2014 type e.g. 'lightning res 40'").pack(fill="x", pady=(12, 3))
        var = tk.StringVar()
        ent = make_entry(self.filters, var)
        ent.pack(fill="x", ipady=4)
        self.app.bind_entry(ent)
        res = tk.Frame(self.filters, bg=T.GLASS)
        res.pack(fill="x", pady=2)

        def update(*_):
            for w in res.winfo_children():
                w.destroy()
            q = var.get()
            eng = self._engine()
            if not eng or not eng.stat_idx or len(q.strip()) < 2:
                return
            nums = extract_numbers(q)
            val = nums[0] if nums else None
            for st in eng.stat_idx.search(q, 6):
                tag = "" if st["group"] == "Explicit" else f"[{st['group'][:3]}] "
                preview = render_text({"text": st["text"], "nums": [val] if val is not None else [],
                                       "value": val})
                self._chip_label(res, "+ " + tag + preview[:60], T.CYAN,
                                 lambda st=st, val=val: self._add_stat(state, st, val, None)).pack(
                    anchor="w", pady=1)
        var.trace_add("write", update)

    def _add_stat(self, state, stat, value, unmatched_entry):
        row = self._engine().make_row(state, stat, value)
        state["rows"].append(row)
        state["rows"].sort(key=lambda f: f["sort"])
        if unmatched_entry in (state.get("unmatched_info") or []):
            state["unmatched_info"].remove(unmatched_entry)
        self._build_filters(state)
        self._changed()

    @staticmethod
    def _section(parent, text):
        f = section_label(parent, text)
        f.pack(fill="x", pady=(12, 3))
        return f

    def _filter_row(self, row):
        wrap = tk.Frame(self.filters, bg=T.GLASS)
        wrap.pack(fill="x", pady=1)
        line = tk.Frame(wrap, bg=T.GLASS)
        line.pack(fill="x")
        var = tk.BooleanVar(value=row["enabled"])

        def toggled():
            row["enabled"] = var.get()
            if slider_row is not None:
                if row["enabled"]:
                    self._reveal_slider(slider_row)
                else:
                    self._hide_slider(slider_row)
            self._changed()
        Check(line, var, toggled).pack(side="left", padx=(0, 4))
        if row.get("learned"):
            # this tick (or untick), or this minimum, was learned from how you usually price this kind of item - never silent
            if not getattr(self, "_bulb", None):
                self._bulb = fx.to_photo(gfx.bulb_img(14))
            tk.Label(line, image=self._bulb, bg=T.GLASS, bd=0).pack(side="left", padx=(0, 4))
        if len(row.get("variants") or {}) > 1:
            badge = tk.Label(line, text=variant_badge(row), fg=T.VIOLET,
                             bg=T.blend(T.VIOLET, T.GLASS, 0.85), font=(T.FONT, 7, "bold"), padx=4, cursor="hand2")
            badge.pack(side="left", padx=(0, 5))
            badge.bind("<Button-1>", lambda e, r=row, b=badge: self._cycle_variant(r, b))
        color = T.CYAN if row["kind"] == "pseudo" else (T.GOLD if row["kind"] == "equip" else T.TEXT)
        txt = render_text(row) if row["kind"] != "equip" else row["text"]
        if row.get("approx"):
            txt += "  ~"
        if row.get("suspect"):
            color = T.AMBER
            txt += "  \u26a0"
        text_lbl = _lbl(line, txt, color, 9, False, anchor="w")
        text_lbl.pack(side="left", fill="x", expand=True)
        if row.get("roll_pct") is not None and (row["roll_pct"] or row.get("roll_src") == "tier"):
            rc = T.EMERALD if row["roll_pct"] >= 80 else (T.GOLD if row["roll_pct"] >= 50 else T.MUTED)
            _lbl(line, roll_label(row), rc, 8, True).pack(side="left", padx=4)
        if row.get("tier"):
            tier_pill(line, row["tier"], line.cget("bg")).pack(side="left", padx=(4, 0))
        tier = tier_label(row)
        if tier:
            tc = T.GOLD_LO if (row.get("tier") or 99) <= 2 else T.DIM
            _lbl(line, tier, tc, 8).pack(side="left", padx=4)
        if row.get("folded"):
            _lbl(line, "in total", T.DIM, 8).pack(side="left", padx=4)
        mn_var = tk.StringVar(value="" if row.get("min") is None else f"{row['min']:g}")
        mx_var = tk.StringVar(value="" if row.get("max") is None else f"{row['max']:g}")
        if row.get("note"):
            _lbl(wrap, row["note"], T.AMBER, 8, wraplength=500, justify="left").pack(anchor="w", padx=(26, 0))
        if row["kind"] == "pseudo" and len(row.get("sources") or ()) >= 2:
            _lbl(wrap, pseudo_sources_text(row), T.DIM, 8, wraplength=500, justify="left").pack(
                anchor="w", padx=(26, 0))
        slider_row = None
        dom = slider_domain(row["text"], row["value"]) if row.get("value") is not None else None
        slider = None

        def parse(v):
            try:
                return float(v.get().replace(",", "."))
            except ValueError:
                return None

        def entry_changed(*_):
            row["min"], row["max"] = parse(mn_var), parse(mx_var)
            if slider is not None:
                slider.set(row["min"], row["max"])
            self._changed()
        for var_, w in ((mn_var, 6), (mx_var, 6)):
            e = make_entry(line, var_, width=w, justify="center")
            e.configure(bg=T.GLASS2)
            e.pack(side="left", padx=(6, 0) if var_ is mn_var else (2, 6), ipady=2)
            self.app.bind_entry(e)
            var_.trace_add("write", entry_changed)
            e.bind("<Button-1>", lambda _e: slider_row is not None and self._reveal_slider(slider_row), add="+")
        if dom:
            slider_row = tk.Frame(wrap, bg=T.GLASS)

            def moved(mn, mx):
                row["min"], row["max"] = mn, mx
                mn_var.set("" if mn is None else f"{mn:g}")
                mx_var.set("" if mx is None else f"{mx:g}")
                self._changed(delay=True)
            slider = RangeSlider(slider_row, dom[0], dom[1], row.get("min"), row.get("max"), moved, width=520,
                                 color=T.CYAN if row["kind"] == "pseudo" else T.GOLD)
            slider.pack(fill="x", padx=(26, 6))
            if row["enabled"] and not self._compact():
                slider_row.pack(fill="x")
            text_lbl.configure(cursor="hand2")
            text_lbl.bind("<Button-1>", lambda _e: self._toggle_slider(slider_row))

    # -- one slider at a time ------------------------------------------------------------------------------------------
    # Every ticked row used to show its slider, which doubled its height and pushed the filters off screen. In compact
    # mode (the default) only the row you work on shows one: ticking it, clicking its text or its min box opens that
    # row's slider and closes the last one. The min / max boxes stay on every row.
    def _compact(self):
        return bool(self.app.cfg.get("compact_filters", True))

    def _reveal_slider(self, slider_row):
        if self._compact():
            old = self.__dict__.get("_open_slider")
            if old is not None and old is not slider_row:
                try:
                    old.pack_forget()
                except tk.TclError:
                    pass
            self._open_slider = slider_row
        slider_row.pack(fill="x")

    def _hide_slider(self, slider_row):
        slider_row.pack_forget()
        if self.__dict__.get("_open_slider") is slider_row:
            self._open_slider = None

    def _toggle_slider(self, slider_row):
        if self.__dict__.get("_open_slider") is slider_row or (not self._compact() and slider_row.winfo_ismapped()):
            self._hide_slider(slider_row)
        else:
            self._reveal_slider(slider_row)

    def _cycle_variant(self, row, badge):
        next_variant(row)
        badge.configure(text=variant_badge(row))
        self._changed()

    # -- actions ---------------------------------------------------------------------------------------------------------
    def _changed(self, delay=False):
        if not self.app.cfg.get("auto_search_on_change"):
            return
        if self._debounce:
            self.after_cancel(self._debounce)
        self._debounce = self.after(1300, self.search)

    def _search_clicked(self):
        """The Search button sits under the filters; with the listings on top, bring them into view for the answer."""
        # (beside the overlay the listings are always in view: nothing to jump to)
        self._jump_to_results = self.side is None and bool(self.app.cfg.get("listings_first", True))
        self.search()

    def on_show(self):
        if self.side is not None and self.state is not None and self._lower_on:
            self.side.open()

    def search(self):
        st = self.state
        if not st or not self._engine():
            return
        self.search_btn.configure(text="Searching...", state="disabled")
        threading.Thread(target=self._engine().search, args=(st,), daemon=True).start()

    def apply_preset(self, key, pct):
        st = self.state
        self._mark_preset(key if st else None)
        if not st:
            return
        preset_rows(st["rows"], pct)
        self._build_filters(st)
        self.search()

    def _mark_preset(self, key):
        self.preset = key
        for k, c in self.preset_chips.items():
            c.on = k == key
            c._style()

    def reset(self):
        st = self.state
        self._mark_preset(None)
        if not st:
            return
        for r in st["rows"]:
            r["min"], r["max"] = r.get("min_default"), None
        self._build_filters(st)

    def open_live(self):
        """This exact search as a live search (Live tab), with a maximum price under what it is worth now, so only
        the cheaper-than-usual new listings show up; opened in the browser."""
        st = self.state or {}
        res = st.get("result") or {}
        live = self.app.tabs.get("live")
        if not res.get("body") or live is None:
            self.app.status("Search first - then Live keeps that search", "info")
            return
        from .. import livesearch
        val = res.get("valuation") or {}
        mx = livesearch.suggest_max(val.get("realistic"), 0.85)
        live.add_from_price_check(st.get("display_name") or "Price check", res["body"],
                                  self._scope_text(st, res)[:120], mx)
        self.app.status("Live search opened in the browser - kept in Search > Saved", "info")

    def open_web(self):
        import webbrowser
        res = (self.state or {}).get("result")
        if res and res.get("url"):
            webbrowser.open(res["url"])
