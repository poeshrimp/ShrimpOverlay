"""The loot-filter chip and its tier menu: how an item looks in your filter, and moving it to another tier / hiding it
(shrimp.filteredit does the writing). Used by the price check and the Div card explorer."""
from __future__ import annotations

import tkinter as tk

from . import theme as T


def _hex(c):
    return "#%02x%02x%02x" % tuple(c[:3]) if c else T.GLASS2


def tier_name(tier):
    t = (tier or "").replace("shrimp_hidden", "hidden")
    return t.upper() if len(t) <= 4 else t


def ctx_from_state(state):
    """What the filter knows about a price-checked item."""
    p = state.get("parsed") or {}
    item = state.get("item") or {}
    rarity = (p.get("rarity") or "").title()
    if rarity == "Divination Card":
        rarity = ""
    ctx = {"class": p.get("item_class") or "", "base": item.get("type") or p.get("base") or "", "rarity": rarity,
           "ilvl": p.get("item_level"), "quality": p.get("quality") or 0, "stack": p.get("stack") or 1,
           "links": p.get("links") or 0, "sockets": p.get("socket_count") or 0,
           "corrupted": bool(state.get("corrupted")), "identified": not p.get("unidentified"),
           "map_tier": p.get("map_tier"), "gem_level": p.get("gem_level")}
    return {k: v for k, v in ctx.items() if v is not None and v != ""}


def card_ctx(name):
    return {"class": "Divination Cards", "base": name}


def open_menu(app, widget, ctx, on_done=None, x=None, y=None):
    """Pop up the tier menu for ctx under `widget` (or at x, y on screen)."""
    eng = app.engine
    info = eng.filter_options(ctx) if eng else None
    m = tk.Menu(widget, tearoff=0, bg=T.GLASS2, fg=T.TEXT, activebackground=T.blend(T.GLASS2, T.GOLD, 0.3),
                activeforeground=T.TEXT, bd=0, font=(T.FONT, 9))
    if info is None:
        m.add_command(label="Your own loot filter is not loaded - the overlay shows NeverSink's copy, which "
                            "cannot be edited.", state="disabled")
        m.add_command(label="Load your filter in the game once (Options > Game > Item Filter).", state="disabled")
    else:
        cur = info["tier"]
        title = f"{ctx.get('base')}  ·  in your filter: {tier_name(cur) or 'no tier'}" \
                + ("  (hidden)" if info["hidden"] else "")
        m.add_command(label=title, state="disabled")
        m.add_separator()

        def run(action, tier=None):
            eng.filter_edit(ctx, action, tier, info, done=on_done)
        for o in info["options"]:
            st = o["style"]
            mark = "● " if o["tier"] == cur else "   "
            m.add_command(label=f"{mark}Move to {tier_name(o['tier'])}" + ("" if o["show"] else "  (hidden tier)"),
                          background=_hex(st.get("bg")), foreground=_hex(st.get("text")),
                          activebackground=_hex(st.get("text")), activeforeground=_hex(st.get("bg")),
                          command=lambda t=o["tier"]: run("tier", t))
        if info["options"]:
            m.add_separator()
        if info["current"] is not None:
            if info["hidden"]:
                m.add_command(label="Show it", command=lambda: run("show", cur))
            else:
                m.add_command(label="Hide it", command=lambda: run("hide"))
        if info.get("edit"):
            m.add_command(label="Undo my change (back to the filter's own tier)", command=lambda: run("reset"))
        if info["current"] is None:
            m.add_command(label="No block of your filter decides this item's look.", state="disabled")
    if x is None:
        x, y = widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height()
    try:
        m.tk_popup(int(x), int(y))
    finally:
        m.grab_release()
    return m


class FilterChip(tk.Label):
    """A small label drawn the way your filter draws the item; click for the tier menu."""

    def __init__(self, master, app, bg=None):
        super().__init__(master, text="", bg=bg or master.cget("bg"), fg=T.DIM, font=(T.FONT, 8, "bold"), padx=6,
                         pady=1, cursor="hand2", bd=0, highlightthickness=1, highlightbackground=T.EDGE)
        self.app, self.ctx = app, None
        self._bg = bg or master.cget("bg")
        self.bind("<Button-1>", lambda e: self.ctx and open_menu(self.app, self, self.ctx, self._after))

    def show_for(self, ctx):
        """Style the chip from the loaded filter for ctx; hidden when no filter styles the item."""
        self.ctx = ctx
        eng = self.app.engine
        lf = getattr(eng, "lootfilter", None) if eng else None
        if not lf or not ctx.get("base"):
            self.configure(text="")
            return False
        from .. import lootfilter
        st = lootfilter.style_for(lf[0], ctx.get("class"), ctx["base"],
                                  **{k: v for k, v in ctx.items() if k not in ("class", "base")})
        if not st:
            self.configure(text="filter ▾", bg=self._bg, fg=T.DIM, highlightbackground=T.EDGE)
            return True
        label = ("HIDDEN" if st["hidden"] else "FILTER") + (f" {tier_name(st['tier'])}" if st["tier"] else "")
        self.configure(text=label + " ▾", bg=_hex(st["bg"]), fg=_hex(st["text"]),
                       highlightbackground=_hex(st.get("border") or st["text"]))
        return True

    def _after(self, res):
        if res.get("ok") and self.ctx:                   # the filter reloads in the background
            for ms in (500, 1500, 3500):
                self.after(ms, lambda: self.ctx and self.show_for(self.ctx))
