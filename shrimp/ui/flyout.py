"""Card fly-out: a panel that slides out to the left of the overlay showing the real card artwork,
price (chaos + divine with their icons), reward and where the card can be found.

It is a second borderless window glued to the overlay's left edge (right edge if there is no room).
The arrow collapses it back into the overlay; hovering a card previews it, selecting one pins it."""
from __future__ import annotations

import tkinter as tk
import webbrowser

from .. import scry, winutil
from . import theme as T
from .fx import Button
from .widgets import Money, section_label


def _lbl(parent, text="", fg=T.TEXT, size=9, bold=False, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=parent.cget("bg"), font=(T.FONT, size, "bold" if bold else "normal"),
                    **kw)


class Flyout:
    W = 316
    ART = (268, 360)

    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        if not T.GLASS_ON:
            try:
                self.win.attributes("-alpha", float(app.cfg.get("window_alpha", 0.96)))
            except tk.TclError:
                pass
        self.win.configure(bg=T.EDGE)
        self.body = tk.Frame(self.win, bg=T.GLASS)
        self.body.place(x=1, y=1, relwidth=1.0, relheight=1.0, width=-2, height=-2)
        self.progress = 0.0
        self.target = 0.0
        self.side = "left"
        self.collapsed = False
        self.card = None
        self._job = None
        self._refs = []
        self._build()
        self.win.update_idletasks()
        winutil.set_noactivate(self.win, True)
        if T.GLASS_ON:
            from .app import glass_tint
            winutil.enable_glass(self.win, glass_tint(app.cfg))

    # -- content ----------------------------------------------------------------------------------
    def _build(self):
        top = tk.Frame(self.body, bg=T.GLASS)
        top.pack(fill="x", padx=12, pady=(12, 4))
        self.title = _lbl(top, "", T.rarity_color("card"), 14, True, anchor="w", justify="left", wraplength=230)
        self.title.configure(font=(T.DISPLAY, 15, "bold"))
        self.title.pack(side="left", fill="x", expand=True)
        self.arrow = Button(top, "\u203a", self.collapse, kind="glass", width=30, height=28, size=12)
        self.arrow.pack(side="right")
        art = tk.Frame(self.body, bg=T.GLASS2, highlightbackground=T.EDGE, highlightthickness=1)
        art.pack(padx=12, pady=6)
        self.art = tk.Label(art, bg=T.GLASS2, bd=0, width=self.ART[0] // 7, height=self.ART[1] // 16,
                            text="loading artwork...", fg=T.DIM, font=(T.FONT, 8))
        self.art.pack(padx=4, pady=4)
        self.price = Money(self.body, self.app.icons, bg=T.GLASS, size=12)
        self.price.pack(anchor="w", padx=14, pady=(4, 0))
        self.meta = _lbl(self.body, "", T.MUTED, 8, anchor="w", justify="left")
        self.meta.pack(fill="x", padx=14)
        self.reward = _lbl(self.body, "", T.GOLD, 9, anchor="w", justify="left", wraplength=280)
        self.reward.pack(fill="x", padx=14, pady=(8, 0))
        section_label(self.body, "Where to find it").pack(fill="x", padx=14, pady=(12, 3))
        self.sources = _lbl(self.body, "", T.TEXT, 9, anchor="w", justify="left", wraplength=284)
        self.sources.pack(fill="x", padx=14)
        self.link = Button(self.body, "poewiki \u2197", self._open_wiki, kind="glass", height=26, size=8,
                           color=T.CYAN)
        self.link.pack(anchor="w", padx=14, pady=(10, 12))

    def _fill(self, info):
        self.card = info
        self.title.configure(text=info["name"])
        art = self.app.icons.photo(info.get("art_url"), self.ART, on_ready=self._art_ready) or \
            self.app.icons.photo(info.get("icon"), self.ART, on_ready=self._art_ready)
        failed = getattr(self.app.icons, "failed", lambda u: False)
        if art is None and failed(info.get("art_url")):
            art = self.app.icons.photo(self.app.engine.card_icon(), (140, 190), on_ready=self._art_ready)
        self._refs = [art] if art else []
        if art:
            self.art.configure(image=art, text="", width=art.width(), height=art.height())
        else:
            self.art.configure(image="", text="loading artwork...", width=self.ART[0] // 7,
                               height=self.ART[1] // 16)
        parts = []
        if info.get("chaos") is not None:
            from .theme import fmt_amount
            parts.append((fmt_amount(info["chaos"]), self.app.engine.currency_icon("chaos")))
            if info.get("divine") is not None:
                parts.append((f"\u2248 {fmt_amount(info['divine'], True)}", self.app.engine.currency_icon("divine"),
                              T.MUTED, 10))
        else:
            parts.append(("no price", None, T.DIM))
        self.price.set(parts)
        bits = []
        if info.get("stack"):
            bits.append(f"stack of {info['stack']}")
        if info.get("listings"):
            bits.append(f"{info['listings']:,.0f} listed")
        ch = info.get("change")
        if ch is not None:
            arrow = "\u25b2" if ch >= 0 else "\u25bc"
            bits.append(f"{arrow} {abs(ch):.1f}% / 7d")
        self.meta.configure(text="   \u00b7   ".join(bits))
        self.reward.configure(text=info.get("reward") or "")
        lines = []
        if info.get("areas"):
            lines.append("Areas / maps:  " + ", ".join(info["areas"][:14]) + ("\u2026" if len(info["areas"]) > 14 else ""))
        if info.get("monsters"):
            lines.append("Monsters:  " + ", ".join(info["monsters"][:8]))
        if info.get("min_level"):
            lo, hi = info["min_level"], info.get("max_level")
            lines.append(f"Drop level:  {lo}" + (f" \u2013 {hi}" if hi else "+"))
        if info.get("text"):
            lines.append(info["text"][:260])
        if not lines:
            lines.append("No specific source is recorded, so it can drop from any monster or area it is not "
                         "excluded from (the wiki page has the details).")
        self.sources.configure(text="\n\n".join(lines))

    def _art_ready(self):
        if self.card:
            self._fill(self.card)

    def _open_wiki(self):
        if self.card:
            webbrowser.open(scry.wiki_url(self.card["name"]))

    # -- show / hide -------------------------------------------------------------------------------------
    def show_card(self, name, pin=False):
        if self.collapsed and not pin:
            return
        if pin:
            self.collapsed = False
            self.arrow.configure(text="\u203a")
        self._fill(self.app.engine.card_info(name))
        self._slide(1.0)

    def refresh(self):
        """Sources / prices arrived after the card was shown."""
        if self.card and self.progress > 0:
            self._fill(self.app.engine.card_info(self.card["name"]))

    def collapse(self):
        self.collapsed = True
        self._slide(0.0)

    def toggle(self):
        if self.progress > 0.5 or self.target > 0.5:
            self.collapse()
        else:
            self.collapsed = False
            if self.card:
                self._slide(1.0)

    def collapse_quietly(self):
        """Leaving the cards tabs: slide the panel away without marking it as user-collapsed."""
        self._slide(0.0)

    def hide_now(self):
        if self._job:
            self.win.after_cancel(self._job)
            self._job = None
        self.progress = self.target = 0.0
        self.win.withdraw()

    # -- geometry / animation ---------------------------------------------------------------------------------
    def _main(self):
        r = self.app.root
        return r.winfo_x(), r.winfo_y(), r.winfo_width(), r.winfo_height()

    def sync(self):
        if self.progress > 0:
            self._place(self.progress)

    def _place(self, p):
        mx, my, mw, mh = self._main()
        mon = winutil.monitor_rect(mx, my) or self.app.monitor_rect()
        self.side = "left" if mx - self.W >= mon["left"] else "right"
        x, vis, off = self.frame_for(p, mx, mw, self.side)
        # the window only ever covers the strip beside the overlay: it grows out of the overlay's edge and shrinks back
        # into it, so it looks the same whichever of the two windows is in front
        self.win.geometry(f"{vis}x{mh}+{x}+{my}")
        self.body.place_configure(x=off + 1, y=1, width=self.W - 2, height=mh - 2, relwidth=0, relheight=0)
        if self.side == "left":
            self.arrow.configure(text="\u203a")
        else:
            self.arrow.configure(text="\u2039")

    def frame_for(self, p, mx, mw, side):
        """-> (window x, visible width, body offset) for slide progress p (0 hidden .. 1 open)."""
        e = 1 - (1 - p) ** 3                                   # ease-out
        vis = max(1, int(round(self.W * e)))
        if side == "left":
            return mx - vis, vis, vis - self.W                 # the panel's right-hand part shows first
        return mx + mw, vis, 0

    def _slide(self, target):
        self.target = target
        if target > 0 and self.progress <= 0:
            self._place(0.0)
            self.win.deiconify()
            self.win.attributes("-topmost", True)
            self.app.root.lift()                               # the overlay stays in front; the panel slides from behind it
        if not self._job:
            self._step()

    def _step(self):
        self._job = None
        d = self.target - self.progress
        if abs(d) < 0.02 or not self.app.anim.enabled:
            self.progress = self.target
        else:
            self.progress += d * 0.30 if abs(d) > 0.3 else d * 0.45
        if self.progress > 0:
            self._place(self.progress)
        if self.progress <= 0.0 and self.target <= 0.0:
            self.win.withdraw()
            return
        if self.progress != self.target:
            self._job = self.win.after(16, self._step)
