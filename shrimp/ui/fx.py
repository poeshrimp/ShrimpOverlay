"""Tk controls that display the renders from gfx.py and ease between their states.

Every control only animates while something is changing (hover, press, toggle, drag) and goes back to
sleep afterwards, so an idle overlay costs nothing. Frames are cached by quantised state.
"""
from __future__ import annotations

import base64
import io
import time
import tkinter as tk

from . import gfx
from . import theme as T

try:
    import tkinter.font as tkfont
except Exception:                                   # headless stub
    tkfont = None

DARK_TEXT = T.blend(T.GOLD_LO, "#000000", 0.82)        # text on an accent-filled button
_fonts = {}
_photo_cache = {}


def text_width(text: str, size: int = 9, bold: bool = False, family: str | None = None) -> int:
    try:
        key = (size, bold, family)
        f = _fonts.get(key)
        if f is None:
            f = _fonts[key] = tkfont.Font(family=family or T.FONT, size=size, weight="bold" if bold else "normal")
        return int(f.measure(text))
    except Exception:
        return int(len(text) * size * 0.64)


_elided = {}


def elide(text: str, max_px: int, size: int = 9, bold: bool = False, family: str | None = None) -> str:
    """text cut with an ellipsis so it fits max_px (cached; table cells redraw often)."""
    text = str(text)
    key = (text, int(max_px), size, bold, family)
    hit = _elided.get(key)
    if hit is not None:
        return hit
    out = text
    if max_px > 0 and text_width(text, size, bold, family) > max_px:
        lo, hi = 0, len(text)
        while lo < hi:                                   # longest prefix that fits together with the ellipsis
            mid = (lo + hi + 1) // 2
            if text_width(text[:mid].rstrip() + "…", size, bold, family) <= max_px:
                lo = mid
            else:
                hi = mid - 1
        out = text[:lo].rstrip() + "…"
    if len(_elided) > 5000:
        _elided.clear()
    _elided[key] = out
    return out


def to_photo(img):
    """PIL RGBA -> Tk PhotoImage (ImageTk when available, PNG data otherwise)."""
    try:
        from PIL import ImageTk
        return ImageTk.PhotoImage(img)
    except Exception:
        pass
    try:
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return tk.PhotoImage(data=base64.b64encode(buf.getvalue()))
    except Exception:
        return None


def cached_photo(key, make):
    ph = _photo_cache.get(key)
    if ph is None:
        if len(_photo_cache) > 400:
            _photo_cache.clear()
        ph = _photo_cache[key] = to_photo(make())
    return ph


class Fluid:
    """Eases `f` toward `target` (hover / on-off progress) without overshoot."""

    def __init__(self):
        self.f = self.target = 0.0

    def step(self) -> bool:
        d = self.target - self.f
        if abs(d) < 0.01:
            self.f = self.target
            return False
        self.f += d * 0.38
        return True


class _Animated(tk.Canvas):
    """Canvas with a self-stopping 30 fps loop."""

    def _start(self):
        if not getattr(self, "_running", False):
            self._running = True
            self.after(33, self._loop)

    def _loop(self):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        if self._tick():
            self.after(33, self._loop)
        else:
            self._running = False


# -- buttons -----------------------------------------------------------------------------------------------------
class Button(_Animated):
    """kind 'gold': the primary action. kind 'glass': a quiet outlined button; hover warms its border toward `color`."""

    def __init__(self, master, text="", command=None, kind="glass", width=None, height=30, size=9, color=None):
        self.kind, self.command, self._text, self._fs = kind, command, text, size
        self.color = gfx.rgb(color or T.GOLD)
        self._accent = color
        self.state = "normal"
        self.h = T.px(height)                               # sizes follow the UI scale (the text already does)
        self.w = T.px(width) if width else (text_width(text, self._fs, True) + T.px(32))
        super().__init__(master, width=self.w, height=self.h, bg=master.cget("bg"), highlightthickness=0, bd=0,
                         cursor="hand2")
        self.fl = Fluid()
        self._hover = self._pressed = False
        self._sheen = None                                  # position of the little light sweep on hover (0..1)
        self._photo = None
        self._img = self.create_image(0, 0, anchor="nw")
        self._txt = self.create_text(self.w / 2, self.h / 2, text=text, font=(T.FONT, self._fs, "bold"))
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self._render()

    # tk-style option access used by the tabs ------------------------------------------------------------------------
    def configure(self, cnf=None, **kw):
        if "text" in kw:
            self._text = kw.pop("text")
            self.w = max(self.w, text_width(self._text, self._fs, True) + T.px(32))
            super().configure(width=self.w)
            self.coords(self._txt, self.w / 2, self.h / 2)
        if "state" in kw:
            self.state = kw.pop("state")
            super().configure(cursor="hand2" if self.state == "normal" else "arrow")
        if "command" in kw:
            self.command = kw.pop("command")
        kw.pop("fg", None)
        kw.pop("activebackground", None)
        if kw or cnf:
            super().configure(cnf, **kw) if cnf else super().configure(**kw)
        self._render()
    config = configure

    def cget(self, key):
        if key == "text":
            return self._text
        if key == "state":
            return self.state
        return super().cget(key)

    # interaction ----------------------------------------------------------------------------------------------------------
    def _enter(self, _e):
        if self.state != "normal":
            return
        self._hover = True
        self.fl.target = 1.0
        self._sheen = 0.0                                   # a quick flash of light across the button
        self._start()

    def _leave(self, _e):
        self._hover = self._pressed = False
        self.fl.target = 0.0
        self._start()

    def _press(self, _e):
        if self.state != "normal":
            return
        self._pressed = True
        self._render()

    def _release(self, e):
        was = self._pressed
        self._pressed = False
        self._render()
        if was and self.state == "normal" and 0 <= e.x <= self.w and 0 <= e.y <= self.h and self.command:
            self.command()

    def _tick(self):
        active = self.fl.step()
        if self._sheen is not None:
            self._sheen += 0.14
            if self._sheen > 1.0:
                self._sheen = None
            else:
                active = True
        self._render()
        return active

    def _render(self):
        hv = round(max(0.0, min(1.0, self.fl.f)) * 8) / 8
        disabled = self.state != "normal"
        sh = None if self._sheen is None else round(self._sheen * 8) / 8
        key = ("btn", self.kind, self.w, self.h, self.color, hv, self._pressed, disabled, sh)
        ph = cached_photo(key, lambda: gfx.button_img(self.w, self.h, self.kind, hover=hv, pressed=self._pressed,
                                                      color=self.color, disabled=disabled, sheen=sh))
        if ph is not None:
            self._photo = ph
            self.itemconfigure(self._img, image=ph)
        if disabled:
            fg = T.DIM
        elif self.kind == "gold":
            fg = DARK_TEXT
        else:
            fg = T.blend(T.TEXT, self._accent, 0.75 * hv) if self._accent else T.blend(T.TEXT, T.GOLD_HI, 0.5 * hv)
        self.itemconfigure(self._txt, text=self._text, fill=fg)
        self.coords(self._txt, self.w / 2, self.h / 2 + (1 if self._pressed else 0))


# -- chips (toggle pills) ---------------------------------------------------------------------------------------------------
class Chip(_Animated):
    """Pill toggle. Off = outlined, on = tinted with the chip's colour."""

    def __init__(self, master, text, on=False, command=None, color=T.GOLD, height=24, icon=0):
        self._text = text
        self.on, self.command = on, command
        self.color = gfx.rgb(color)
        self._color_hex = color
        self.h = T.px(height)
        self._isz = T.px(icon) if icon else 0           # room for a game icon left of the text (set_icon)
        self._icon_ph = None
        self.w = self._width()
        super().__init__(master, width=self.w, height=self.h, bg=master.cget("bg"), highlightthickness=0, bd=0,
                         cursor="hand2")
        self.fl = Fluid()
        self.fl.f = self.fl.target = 1.0 if on else 0.0
        self._hv = 0.0
        self._hover = False
        self._sheen = None
        self._photo = None
        self._img = self.create_image(0, 0, anchor="nw")
        self._txt = self.create_text(self.w / 2, self.h / 2, text=text, font=(T.FONT, 8, "bold"))
        self._ico = self.create_image(T.px(9), self.h / 2, anchor="w") if self._isz else None
        self.bind("<Button-1>", self._toggle)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self._render()

    def configure(self, cnf=None, **kw):
        if "text" in kw:
            self._text = kw.pop("text")
            self.w = self._width()
            super().configure(width=self.w)
        for k in ("fg", "bg", "highlightbackground", "highlightthickness"):
            kw.pop(k, None)
        if kw:
            super().configure(**kw)
        self._render()
    config = configure

    def cget(self, key):
        return self._text if key == "text" else super().cget(key)

    def _width(self):
        return text_width(self._text, 8, True) + T.px(26) + (self._isz + T.px(4) if self._isz else 0)

    def set_icon(self, ph):
        """Show a picture (PhotoImage of about the `icon` size) left of the text."""
        if self._ico is not None and ph is not None:
            self._icon_ph = ph
            self.itemconfigure(self._ico, image=ph)

    def _toggle(self, _e):
        self.on = not self.on
        self._style()
        if self.command:
            self.command(self.on)

    def _style(self):
        self.fl.target = 1.0 if self.on else 0.0
        self._start()

    def _enter(self, _e):
        self._hover = True
        self._sheen = 0.0
        self._start()

    def _leave(self, _e):
        self._hover = False
        self._start()

    def _tick(self):
        active = self.fl.step()
        if self._sheen is not None:
            self._sheen += 0.16
            if self._sheen > 1.0:
                self._sheen = None
            else:
                active = True
        want = 1.0 if self._hover else 0.0
        if abs(want - self._hv) > 0.02:
            self._hv += (want - self._hv) * 0.4
            active = True
        else:
            self._hv = want
        self._render()
        return active

    def _render(self):
        f = round(max(0.0, min(1.0, self.fl.f)) * 8) / 8
        hv = round(self._hv * 4) / 4
        sh = None if self._sheen is None else round(self._sheen * 8) / 8
        key = ("chip", self.w, self.h, self.color, f, hv, sh)
        ph = cached_photo(key, lambda: gfx.chip_img(self.w, self.h, self.color, on=f, hover=hv, sheen=sh))
        if ph is not None:
            self._photo = ph
            self.itemconfigure(self._img, image=ph)
        off = T.blend(T.MUTED, T.TEXT, 0.4 * hv)
        self.itemconfigure(self._txt, text=self._text, fill=T.blend(off, self._color_hex, f))
        self.coords(self._txt, self.w / 2 + ((self._isz + T.px(4)) / 2 if self._isz else 0), self.h / 2)


# -- check box ------------------------------------------------------------------------------------------------------------------
class Check(_Animated):
    def __init__(self, master, variable, command=None, size=18):
        size = T.px(size)
        self.var, self.command, self._csz = variable, command, size
        super().__init__(master, width=size + 4, height=size + 4, bg=master.cget("bg"), highlightthickness=0, bd=0,
                         cursor="hand2")
        self.fl = Fluid()
        self.fl.f = self.fl.target = 1.0 if self.var.get() else 0.0
        self._photo = None
        self._img = self.create_image(2, 2, anchor="nw")
        self.bind("<Button-1>", self._click)
        self._render()

    def _click(self, _e):
        self.var.set(not self.var.get())
        self.fl.target = 1.0 if self.var.get() else 0.0
        self._start()
        if self.command:
            self.command()

    def _tick(self):
        active = self.fl.step()
        self._render()
        return active

    def _render(self):
        lv = round(max(0.0, min(1.0, self.fl.f)) * 8) / 8
        ph = cached_photo(("chk", self._csz, lv), lambda: gfx.check_img(self._csz, lv))
        if ph is not None:
            self._photo = ph
            self.itemconfigure(self._img, image=ph)


# -- switch (settings toggles) -------------------------------------------------------------------------------------------------
class Switch(_Animated):
    """Pill switch. `command(on)` runs after it flips; `on` can be read and set."""

    def __init__(self, master, on=False, command=None, color=T.GOLD, width=38, height=20):
        self.on, self.command = bool(on), command
        self.color = gfx.rgb(color)
        self.w, self.h = width, height = T.px(width), T.px(height)
        super().__init__(master, width=width, height=height, bg=master.cget("bg"), highlightthickness=0, bd=0,
                         cursor="hand2")
        self.fl = Fluid()
        self.fl.f = self.fl.target = 1.0 if self.on else 0.0
        self._hover = False
        self._photo = None
        self._img = self.create_image(0, 0, anchor="nw")
        self.bind("<Button-1>", self._click)
        self.bind("<Enter>", lambda e: (setattr(self, "_hover", True), self._render()))
        self.bind("<Leave>", lambda e: (setattr(self, "_hover", False), self._render()))
        self._render()

    def set(self, on):
        self.on = bool(on)
        self.fl.target = 1.0 if self.on else 0.0
        self._start()

    def _click(self, _e):
        self.set(not self.on)
        if self.command:
            self.command(self.on)

    def _tick(self):
        active = self.fl.step()
        self._render()
        return active

    def _render(self):
        lv = round(max(0.0, min(1.0, self.fl.f)) * 10) / 10
        hv = 1.0 if self._hover else 0.0
        ph = cached_photo(("sw", self.w, self.h, self.color, lv, hv),
                          lambda: gfx.switch_img(self.w, self.h, lv, self.color, hv))
        if ph is not None:
            self._photo = ph
            self.itemconfigure(self._img, image=ph)


# -- range slider ----------------------------------------------------------------------------------------------------------------------
class RangeSlider(_Animated):
    """Two thumbs (min / max) on a thin track. Max at the far right = no maximum."""
    PAD = 12

    def __init__(self, master, lo, hi, mn, mx, on_change, width=300, color=T.GOLD):
        super().__init__(master, width=width, height=T.px(22), bg=master.cget("bg"), highlightthickness=0, bd=0,
                         cursor="hand2")
        self.lo, self.hi, self.on_change = lo, hi, on_change
        self.mn, self.mx = mn, mx
        self.color = gfx.rgb(color)
        self._drag = None
        self._last_render = 0.0
        self._photo = None
        self._img = self.create_image(0, 0, anchor="nw")
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._move)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Configure>", lambda e: self.redraw())
        self.redraw()

    def _width(self):
        return max(self.winfo_width(), 80)

    def _x(self, v):
        w = self._width() - 2 * self.PAD
        return self.PAD + w * (v - self.lo) / ((self.hi - self.lo) or 1)

    def _v(self, x):
        w = self._width() - 2 * self.PAD
        return self.lo + (self.hi - self.lo) * min(max((x - self.PAD) / w, 0), 1)

    def set(self, mn, mx):
        self.mn, self.mx = mn, mx
        self.redraw()

    def _press(self, e):
        a = self._x(self.mn if self.mn is not None else self.lo)
        b = self._x(self.mx if self.mx is not None else self.hi)
        self._drag = "mn" if abs(e.x - a) <= abs(e.x - b) else "mx"
        self._move(e)

    def _release(self, _e):
        self._drag = None

    def _move(self, e):
        if not self._drag:
            return
        v = self._v(e.x)
        step = 0.1 if (self.hi - self.lo) <= 10 else 1
        v = round(v / step) * step
        if self._drag == "mn":
            self.mn = min(v, self.mx if self.mx is not None else self.hi)
            if self.mn <= self.lo:
                self.mn = None
        else:
            self.mx = max(v, self.mn if self.mn is not None else self.lo)
            if self.mx >= self.hi:
                self.mx = None
        now = time.time()
        if now - self._last_render > 0.014:                                      # keep dragging smooth
            self._last_render = now
            self.redraw()
        self.on_change(self.mn, self.mx)

    def redraw(self):
        w = self._width()
        xa = self._x(self.mn if self.mn is not None else self.lo)
        xb = self._x(self.mx if self.mx is not None else self.hi)
        try:
            img = gfx.slider_img(w, T.px(22), xa, xb, self.mn is not None, self.mx is not None, self.color)
        except Exception:
            return
        ph = to_photo(img)
        if ph is not None:
            self._photo = ph
            self.itemconfigure(self._img, image=ph)
