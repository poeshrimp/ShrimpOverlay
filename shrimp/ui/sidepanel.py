"""A panel that slides out beside the overlay: a second borderless window glued to the overlay's left edge (right
edge when there is no room on that screen). It grows out of the overlay's edge and shrinks back into it, so it
looks the same whichever of the two windows is in front. Used by the card fly-out and the price check's listings."""
from __future__ import annotations

import tkinter as tk

from .. import winutil
from . import theme as T


class SidePanel:
    W = 316
    PREFER = "left"                                       # the side it opens on when both fit

    def __init__(self, app):
        self.app = app
        self.W = T.px(type(self).W)                       # follows the UI scale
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
        self._job = None
        self._build()
        self.win.update_idletasks()
        winutil.set_noactivate(self.win, True)
        if T.GLASS_ON:
            from .app import glass_tint
            winutil.enable_glass(self.win, glass_tint(app.cfg))

    def _build(self):
        """Fill self.body (subclasses)."""

    def _side_changed(self, side):
        """The panel moved to the other side of the overlay (subclasses: flip an arrow ...)."""

    # -- show / hide ---------------------------------------------------------------------------------------
    @property
    def is_open(self):
        return self.progress > 0 or self.target > 0

    def open(self):
        self._slide(1.0)

    def collapse_quietly(self):
        self._slide(0.0)

    def hide_now(self, keep=False):
        """Gone at once (the overlay hid). keep=True remembers that it was out, so `reopen` brings it back."""
        if self._job:
            self.win.after_cancel(self._job)
            self._job = None
        self.progress = 0.0
        if not keep:
            self.target = 0.0
        self.win.withdraw()

    def reopen(self):
        """The overlay is shown again: slide back out if it was out when the overlay hid."""
        if self.target > 0 and self.progress <= 0:
            self._slide(1.0)

    def rect(self):
        """Screen rectangle while it is out (for the overlay's close-when-the-cursor-leaves rule), else None."""
        if self.progress <= 0:
            return None
        f = self.win
        return f.winfo_x(), f.winfo_y(), f.winfo_width(), f.winfo_height()

    # -- geometry / animation --------------------------------------------------------------------------------
    def _main(self):
        r = self.app.root
        return r.winfo_x(), r.winfo_y(), r.winfo_width(), r.winfo_height()

    def sync(self):
        if self.progress > 0:
            self._place(self.progress)

    def _place(self, p):
        mx, my, mw, mh = self._main()
        mon = winutil.monitor_rect(mx, my) or self.app.monitor_rect()
        if self.PREFER == "right":
            side = "right" if mx + mw + self.W <= mon["left"] + mon["width"] else "left"
        else:
            side = "left" if mx - self.W >= mon["left"] else "right"
        if side != self.side:
            self.side = side
        x, vis, off = self.frame_for(p, mx, mw, self.side)
        self.win.geometry(f"{vis}x{mh}+{x}+{my}")
        self.body.place_configure(x=off + 1, y=1, width=self.W - 2, height=mh - 2, relwidth=0, relheight=0)
        self._side_changed(self.side)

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
            if not self.app.visible:
                return                                         # opens with the overlay (App.wake)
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
