"""Quick price: a small bubble beside the cursor instead of the whole window, for fast checks while mapping.

The quick hotkey runs the same price check as the window (same filters, same search, history and learning); the
window just stays hidden and this bubble shows the item's name, its price and how many are listed - poe.ninja's
figure while the trade search runs. It goes away when the cursor moves away from it and the item (the window's own
rules, ui/leave.py), after a while, or with the hide key. Clicking it opens the full window with that check."""
from __future__ import annotations

import time
import tkinter as tk

from .. import winutil
from . import leave
from . import theme as T
from .widgets import Money, card

LIFETIME = 9.0          # seconds a finished bubble stays when the cursor stays put
OFFSET = (22, 18)       # from the cursor: beside the item, not on it


def _lbl(parent, text="", fg=T.TEXT, size=9, bold=False, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=parent.cget("bg"), font=(T.FONT, size, "bold" if bold else "normal"),
                    **kw)


def in_divines(chaos, div) -> bool:
    """The price reads in divines from about one divine up (as the window does)."""
    return bool(div) and chaos >= div * 0.9


def bubble_text(state, res=None, error=None, div=0.0):
    """-> (title, colour, price parts or None, sub line) for what the bubble should say now. `div` = chaos per
    divine (0 = unknown): the floor is written in the same unit as the price. Pure: unit-tested."""
    if error:
        return "Could not price it", T.CORAL, None, error.splitlines()[0][:90]
    if state is None:
        return "Pricing...", T.MUTED, None, "copying the item"
    name = state.get("display_name") or "?"
    col = T.rarity_color(state.get("rarity"), (state.get("item") or {}).get("category"))
    unid = state.get("unid") or {}
    if unid and not unid.get("pick"):
        n = len(unid.get("candidates") or ())
        return name, col, None, f"unidentified - {n} possible uniques, click to pick"
    if res is None:
        nj = state.get("ninja")
        if nj and nj.get("chaos"):
            return name, col, ("ninja", nj["chaos"]), "searching trade..."
        return name, col, None, "searching trade..."
    val = res.get("valuation")
    total = res.get("total", 0)
    if not val:
        return name, col, None, f"{total} listed - no usable price" if total else "nothing listed"
    if val.get("ninja_led"):            # whisper offers far under poe.ninja: price-fixing, poe.ninja's price shown
        why = "the game's Currency Exchange" if val.get("bulk") else f"{total} whisper offers far under it"
        return name, col, ("ninja", val["realistic"]), f"poe.ninja's price  ·  {why}"
    bits = [f"{total} listed"] + (["instant buyouts"] if res.get("instant") else [])
    if val.get("floor") and abs(val["floor"] - val["realistic"]) > 0.05 * val["realistic"]:
        if in_divines(val["realistic"], div):
            bits.append(f"floor {T.fmt_amount(val['floor'] / div, True)} div")
        else:
            bits.append(f"floor {T.fmt_amount(val['floor'])}c")
    conf = res.get("confidence")
    if conf and conf != "high":
        bits.append(f"{conf} confidence")
    return name, col, ("trade", val["realistic"]), "  ·  ".join(bits)


class QuickBubble:
    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=T.GLASS)
        self.face = card(self.win, accent=T.EDGE)
        self.face.pack(fill="both", expand=True, padx=1, pady=1)
        box = tk.Frame(self.face, bg=T.GLASS2)
        box.pack(fill="both", expand=True, padx=(14, 12), pady=8)
        self.title = _lbl(box, "", T.TEXT, 11, True, anchor="w")
        self.title.configure(font=(T.DISPLAY, 11, "bold"))
        self.title.pack(anchor="w")
        self.price = Money(box, app.icons, bg=T.GLASS2, size=14)
        self.price.pack(anchor="w")
        self.sub = _lbl(box, "", T.MUTED, 8, anchor="w", justify="left", wraplength=280)
        self.sub.pack(anchor="w")
        self.hint = _lbl(box, "click for the full window", T.DIM, 7, anchor="w")
        self.hint.pack(anchor="w")
        for w in (self.win, self.face, box, self.title, self.price, self.sub, self.hint):
            w.bind("<Button-1>", lambda e: self.open_full(), add="+")
            w.configure(cursor="hand2")
        self.visible = False
        self.state = None
        self.anchor = None
        self._done_at = None
        self._entered = False
        self._job = None
        self.win.update_idletasks()
        winutil.set_noactivate(self.win, True)

    # -- what it says ---------------------------------------------------------------------------------------
    def start(self, cursor):
        """The quick key was pressed: a bubble at the cursor that fills in as the check runs."""
        self.state, self.anchor, self._done_at, self._entered = None, cursor, None, False
        self._render(bubble_text(None))
        self._place(cursor)
        if not self.visible:
            self.win.deiconify()
            self.win.attributes("-topmost", True)
            self.visible = True
        if self._job is None:
            self._job = self.win.after(100, self._poll)

    def update(self, state, res=None, error=None):
        if not self.visible:
            return
        if state is not None:
            self.state = state
        eng = self.app.engine
        div = eng.ninja.chaos_per_div() if eng and eng.ninja else 0
        self._render(bubble_text(state if state is not None else self.state, res, error, div or 0))
        if res is not None or error or (state and (state.get("unid") or {}) and not state["unid"].get("pick")):
            self._done_at = time.time()
        self._place(self.anchor)

    def _render(self, what):
        title, col, price, sub = what
        self.title.configure(text=title[:42] + ("…" if len(title) > 42 else ""), fg=col)
        if price is None:
            self.price.set([("—", None, T.DIM)])
        else:
            kind, chaos = price
            eng = self.app.engine
            div = eng.ninja.chaos_per_div() if eng and eng.ninja else 0
            ci = eng.currency_icon("chaos") if eng else None
            di = eng.currency_icon("divine") if eng else None
            colr = T.GOLD if kind == "trade" else T.MUTED
            prefix = "≈ " if kind == "trade" else "ninja "
            if in_divines(chaos, div):
                parts = [(prefix + T.fmt_amount(chaos / div, True), di, colr)]
            else:
                parts = [(prefix + T.fmt_amount(chaos), ci, colr)]
            self.price.set(parts)
        self.sub.configure(text=sub)

    # -- where / when -----------------------------------------------------------------------------------------
    def _place(self, cursor):
        if not cursor:
            return
        self.win.update_idletasks()
        w, h = max(self.win.winfo_reqwidth(), 180), self.win.winfo_reqheight()
        mon = winutil.monitor_rect(*cursor) or self.app.monitor_rect()
        x, y = cursor[0] + OFFSET[0], cursor[1] + OFFSET[1]
        if x + w > mon["left"] + mon["width"] - 8:
            x = cursor[0] - OFFSET[0] - w                 # no room on the right: the other side of the cursor
        y = min(y, mon["top"] + mon["height"] - h - 8)
        self.win.geometry(f"{w}x{h}+{int(x)}+{int(y)}")

    def rect(self):
        return self.win.winfo_x(), self.win.winfo_y(), self.win.winfo_width(), self.win.winfo_height()

    def _poll(self):
        self._job = None
        if not self.visible:
            return
        try:
            close, self._entered = leave.decide(winutil.cursor_pos(), [self.rect()], self.anchor,
                                                float(self.app.cfg.get("leave_margin", 70)), self._entered)
            if self._done_at and time.time() - self._done_at > LIFETIME and not self._entered:
                close = True
            if winutil.ctrl_held():
                close = False                             # like the window: holding Ctrl keeps it
        except (tk.TclError, Exception):
            close = False
        if close:
            self.hide()
            return
        self._job = self.win.after(100, self._poll)

    def hide(self):
        self.visible = False
        if self._job is not None:
            try:
                self.win.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        self.win.withdraw()

    def open_full(self):
        """Click: the whole window with this check (it is already in the Price tab)."""
        cursor = self.anchor
        self.hide()
        if self.state is not None:
            self.state["quick"] = False                   # from now on the window shows this check
        self.app.wake(cursor, winutil.monitor_rect(*cursor) if cursor else None, False)
        self.app.show_tab("price")
        if self.app.market is not None and self.app._price().state is not None:
            self.app.market.open()
