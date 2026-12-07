"""Canvas-based widgets for the obsidian-and-gold overlay."""
from __future__ import annotations

import math
import time
import tkinter as tk

from . import fx, gfx
from . import theme as T
from .fx import Button, Check, Chip, RangeSlider, Switch  # noqa: F401  (re-exported)
from .graphmodel import GraphModel


# -- animation driver ----------------------------------------------------------------
class Animator:
    """One shared ~30 fps loop for every animated widget; idle while hidden."""

    def __init__(self, root, enabled=True, interval=33):
        self.root, self.enabled, self.interval = root, enabled, interval
        self.cbs = []
        self.graphs = []                 # every TrendGraph, so the header flash can reach them
        self._running = False

    def add(self, cb):
        if cb not in self.cbs:
            self.cbs.append(cb)
        if not self._running:
            self._running = True
            self.root.after(self.interval, self._tick)

    def remove(self, cb):
        if cb in self.cbs:
            self.cbs.remove(cb)

    def _tick(self):
        try:
            visible = self.root.winfo_viewable()
        except tk.TclError:
            return
        if visible and self.cbs:
            now = time.time()
            for cb in list(self.cbs):
                try:
                    cb(now)
                except tk.TclError:
                    self.remove(cb)
                except Exception:
                    pass
        self.root.after(self.interval if visible else 250, self._tick)


# -- animated price graph --------------------------------------------------------------------------------
class TrendGraph(tk.Canvas):
    """Draws a price curve left-to-right with a soft glow, leading dot and % badge.

    The curve is rendered anti-aliased (gfx.graph_img); only that image, the dot and the badge text
    change per frame. Green when the price climbed, coral when it dropped; `kind='spread'` (listing
    ladder for rares) is cyan because direction is meaningless there."""
    DURATION = 1.15

    def __init__(self, master, animator: Animator, width=540, height=150, **kw):
        height = T.px(height)                             # the labels grow with the UI scale
        super().__init__(master, width=width, height=height, bg=T.GLASS, highlightthickness=0, bd=0, **kw)
        self.anim = animator
        animator.graphs.append(self)
        self.W, self.H = width, height
        self._shine = None
        self.model = None
        self.title = ""
        self.labels = ("", "")
        self.fmt = T.fmt_chaos
        self.kind = "trend"
        self.marker = None
        self.color = T.MUTED
        self._t0 = 0.0
        self._progress = 1.0
        self._frame = 0
        self._hover = None
        self._photo = None
        self._dots = []
        self._tip = (0, 0)
        self.bind("<Configure>", self._on_resize)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))
        self._empty("Price an item to see its trend")

    # -- public ---------------------------------------------------------------------------------
    def set_data(self, values, labels=("7d ago", "now"), title="", kind="trend", fmt=None, marker=None, animate=True):
        self.title, self.labels, self.kind, self.marker = title, labels, kind, marker
        self.fmt = fmt or T.fmt_chaos
        vals = [v for v in (values or []) if v is not None]
        if len(vals) < 2:
            self.model = None
            self._empty("No price history for this item")
            return
        self._build(vals)
        self._t0 = time.time()
        self._progress = 0.0 if (animate and self.anim.enabled) else 1.0
        self.anim.add(self._tick)
        self._layout_static()
        self._render()

    def clear(self, msg="Price an item to see its trend"):
        self.model = None
        self._empty(msg)

    def shine(self, frac):
        """The overlay's glass flash is at `frac` of the width (None = it has passed): the line flashes
        and the water under it ripples with a slight rainbow tint."""
        self._shine = frac
        if self.model and self._progress >= 1.0 and self.anim.enabled:
            try:
                if shown(self):
                    self._render()
            except tk.TclError:
                pass

    # -- internals ---------------------------------------------------------------------------------
    def _build(self, vals):
        self._vals = vals
        self.model = GraphModel(vals, self.W, self.H)
        self.color = T.CYAN if self.kind == "spread" else (T.EMERALD if self.model.up else T.CORAL)
        seq = [fx.to_photo(gfx.dot_sprite(self.color, i / 5.0)) for i in range(6)]
        self._dots = seq + seq[-2:0:-1]                       # pulse 0 -> 1 -> 0

    def _on_resize(self, e):
        if abs(e.width - self.W) > 3 and e.width > 120:
            self.W = e.width
            if self.model:
                self._build(self._vals)
                self._layout_static()
                self._render()

    def _empty(self, msg):
        self.delete("all")
        self.create_text(self.W / 2, self.H / 2, text=msg, fill=T.DIM, font=(T.FONT, 9))

    def _layout_static(self):
        """Items that do not change per frame: image slot, axis labels, badge, dot slot."""
        m = self.model
        self.delete("all")
        self._img_item = self.create_image(0, 0, anchor="nw")
        self.create_text(m.x0 - 7, m.y0 + 2, text=self.fmt(max(m.values)), fill=T.MUTED, anchor="e", font=(T.FONT, 7))
        self.create_text(m.x0 - 7, m.y1 - 2, text=self.fmt(min(m.values)), fill=T.MUTED, anchor="e", font=(T.FONT, 7))
        self.create_text(m.x0, m.y1 + 11, text=self.labels[0], fill=T.DIM, anchor="w", font=(T.FONT, 7))
        self.create_text(m.x1, m.y1 + 11, text=self.labels[1], fill=T.DIM, anchor="e", font=(T.FONT, 7))
        if self.title:
            self.create_text(m.x0, 6, text=self.title, fill=T.MUTED, anchor="nw", font=(T.FONT, 8))
        bw = 86 if self.kind != "spread" else 108
        self._badge_photo = fx.to_photo(gfx.badge_img(bw, 20, self.color, T.GLASS))
        self._badge_pos = (self.W - 10 - bw / 2, 16)
        self.create_image(self._badge_pos[0], self._badge_pos[1], image=self._badge_photo, tags="badge")
        self._badge_txt = self.create_text(self._badge_pos[0], self._badge_pos[1], text="", fill=self.color,
                                           font=(T.FONT, 9, "bold"))
        self._dot_item = self.create_image(0, 0)
        self._ring = None

    def _tick(self, now):
        if not self.model or not shown(self):
            return
        if self._progress < 1.0:
            self._progress = min(1.0, (now - self._t0) / self.DURATION)
            self._render()
        else:
            self._frame += 1
            if self.anim.enabled and self._frame % 3 == 0 and self._dots:
                self._pulse(now)

    def _render(self):
        m = self.model
        if not m:
            return
        ease = T.ease_out_cubic(self._progress)
        pts, tip = m.upto(ease)
        grid = [m.y0 + (m.y1 - m.y0) * k / 3 for k in range(4)]
        sh = None
        if self._shine is not None and self._progress >= 1.0:
            env = max(0.0, math.sin(math.pi * min(max(self._shine, 0.0), 1.0))) ** 0.7
            sh = (self._shine, env)
        photo = fx.to_photo(gfx.graph_base_img(self.W, self.H, pts, m.y1, self.color, grid, T.GLASS, shine=sh,
                                               phase=time.time() * 7.0))
        if photo is not None:
            self._photo = photo
            self.itemconfigure(self._img_item, image=photo)
        self._tip = tip
        self.coords(self._dot_item, tip[0], tip[1])
        self._pulse(time.time())
        if self.kind == "spread":
            lo, hi = min(m.values), max(m.values)
            pct = ((hi / lo - 1) * 100 if lo else 0) * ease
            text = f"\u2195 {pct:.0f}% spread"
        else:
            pct = m.pct * ease
            arrow = "\u25b2" if m.up else "\u25bc"
            text = f"{arrow} {'+' if pct >= 0 else ''}{pct:.1f}%"
        self.itemconfigure(self._badge_txt, text=text)
        if self.kind == "spread" and self.marker is not None and self._progress >= 0.99 and self._ring is None:
            mx, my = m.points[int(self.marker * (m.n - 1))]
            self._ring = self.create_oval(mx - 5, my - 5, mx + 5, my + 5, outline=T.GOLD, width=2)
        for tag in ("badge", self._badge_txt, self._dot_item, "hover"):
            try:
                self.tag_raise(tag)
            except tk.TclError:
                pass

    def _pulse(self, now):
        if self._dots:
            i = int(now * 6) % len(self._dots)
            if self._dots[i] is not None:
                self.itemconfigure(self._dot_item, image=self._dots[i])

    # -- hover -------------------------------------------------------------------------------------
    def _on_motion(self, e):
        if self.model and self._progress >= 1.0:
            self._set_hover(e.x)

    def _set_hover(self, x):
        self._hover = x
        self.delete("hover")
        self._draw_hover()

    def _draw_hover(self):
        if self._hover is None or not self.model or self._progress < 1.0:
            return
        i, v, (px, py) = self.model.value_at(self._hover)
        m = self.model
        self.create_line(px, m.y0, px, m.y1, fill=T.blend(self.color, T.GLASS, 0.55), tags="hover")
        self.create_oval(px - 3.5, py - 3.5, px + 3.5, py + 3.5, fill="#ffffff", outline=self.color, width=2, tags="hover")
        label = self.fmt(v)
        w = 12 + 6.2 * len(label)
        bx = min(max(px - w / 2, m.x0), m.x1 - w)
        self.create_rectangle(bx, py - 30, bx + w, py - 10, fill=T.GLASS2, outline=T.EDGE, tags="hover")
        self.create_text(bx + w / 2, py - 20, text=label, fill=T.TEXT, font=(T.FONT, 8, "bold"), tags="hover")


# -- sparkline (static) -----------------------------------------------------------------------
def shown(w):
    """Is `w` on screen? Like winfo_ismapped, but a tab lying under the current one (tabs stay laid out, see
    App.show_tab) counts as hidden, so it neither refreshes nor animates."""
    try:
        if not w.winfo_ismapped():
            return False
    except tk.TclError:
        return False
    while w is not None:
        if w.__dict__.get("_hidden_tab"):
            return False
        w = getattr(w, "master", None)
    return True


class IconLabel(tk.Label):
    """A game icon (CDN url) in a label: a neutral tile until the picture is on disk / decoded, then the picture."""

    def __init__(self, parent, icons, url, size=20, bg=None, **kw):
        super().__init__(parent, bg=bg or parent.cget("bg"), bd=0, highlightthickness=0, **kw)
        self.icons, self.url, self.size = icons, url, T.px(size)
        self._ph = None
        self._set(None)
        self.refresh()

    def _set(self, ph):
        if ph is None:
            ph = fx.cached_photo(("ph", self.size, T.MUTED), lambda: gfx.placeholder_icon(self.size, T.MUTED))
        self._ph = ph
        if ph is not None:
            self.configure(image=ph)
        else:
            self.configure(width=self.size, height=self.size)

    def refresh(self):
        ph = self.icons.photo(self.url, self.size, on_ready=self._ready, lazy=True) if self.icons else None
        if ph is not None:
            self._set(ph)

    def _ready(self):
        try:
            if self.winfo_exists():
                self.refresh()
        except tk.TclError:
            pass


def game_icon(parent, app, url, size=20, **kw):
    """IconLabel for `url`, or None when there is no url (no made-up picture: the caller shows nothing)."""
    if not url:
        return None
    return IconLabel(parent, getattr(app, "icons", None), url, size, **kw)


def icon_chip(parent, app, text, url, on=False, command=None, color=T.GOLD, size=16, height=24, reserve=False):
    """A Chip with a game icon left of the text when there is a url (a plain Chip otherwise; reserve=True keeps the
    room so chip_icon can put the picture in later, e.g. once the trade site's item data is in)."""
    c = Chip(parent, text, on, command, color, height, icon=size if (url or reserve) else 0)
    chip_icon(c, app, url, size)
    return c


def chip_icon(c, app, url, size=16):
    """Load `url` into a chip made with room for an icon (now if cached, else when it arrives)."""
    icons = getattr(app, "icons", None)
    if not (url and icons and c.__dict__.get("_isz")):
        return
    px = T.px(size)

    def ready():
        try:
            if c.winfo_exists():
                c.set_icon(icons.photo(url, px, lazy=False))
        except tk.TclError:
            pass
    c.set_icon(icons.photo(url, px, on_ready=ready, lazy=True))


def draw_sparkline(cv, x, y, w, h, series, color=None):
    """Tiny line chart inside a canvas rectangle."""
    if not series or len(series) < 2:
        return
    lo, hi = min(series), max(series)
    span = (hi - lo) or 1.0
    pts = []
    for i, v in enumerate(series):
        pts += [x + w * i / (len(series) - 1), y + h - (v - lo) / span * h]
    c = color or (T.EMERALD if series[-1] >= series[0] else T.CORAL)
    cv.create_line(*pts, fill=T.blend(c, T.GLASS, 0.7), width=4, capstyle="round", joinstyle="round")
    cv.create_line(*pts, fill=c, width=1.6, capstyle="round", joinstyle="round")
    cv.create_oval(pts[-2] - 2.2, pts[-1] - 2.2, pts[-2] + 2.2, pts[-1] + 2.2, fill=c, outline="")


# -- small building blocks used by every tab ---------------------------------------------------------------------
def make_entry(parent, textvariable=None, width=14, justify="left", size=9, **kw):
    """The one text-box style: flat, hairline border that turns gold when focused."""
    return tk.Entry(parent, textvariable=textvariable, width=width, justify=justify, bg=T.GLASS, fg=T.TEXT,
                    insertbackground=T.GOLD, relief="flat", highlightthickness=1, highlightbackground=T.EDGE,
                    highlightcolor=T.GOLD, selectbackground=T.GOLD_LO, selectforeground=T.TEXT, bd=0,
                    font=(T.FONT, size), **kw)


class _CardFace:
    """The rounded glass face behind a card's children: a Label holding gfx.card_img, kept at the bottom of the
    stacking order and redrawn only when the card's size or accent changes (never while idle)."""

    def __init__(self, outer, fill, accent):
        self.outer, self.fill, self.accent_color = outer, fill, accent
        self.label = tk.Label(outer, bd=0, highlightthickness=0, bg=fill)
        px, py = int(outer.cget("padx")), int(outer.cget("pady"))     # place() measures from inside the padding
        self.label.place(x=-px, y=-py, relwidth=1, relheight=1, width=2 * px, height=2 * py)
        self.label.lower()
        self._key = None
        self._img = None
        self._job = None
        outer.bind("<Configure>", self._schedule, add="+")

    def _schedule(self, _e=None):
        if self._job is None:
            self._job = self.outer.after_idle(self.draw)

    def draw(self):
        self._job = None
        try:
            w, h = self.outer.winfo_width(), self.outer.winfo_height()
            bg = self.outer.master.cget("bg")
        except tk.TclError:
            return
        key = (w, h, self.accent_color, bg)
        if w < 8 or h < 8 or key == self._key:
            return
        self._key = key
        self._img = card_photo(w, h, self.fill, bg, self.accent_color)
        if self._img is not None:
            self.label.configure(image=self._img)


_card_photos = {}


def card_photo(w, h, fill, bg, accent):
    """One Tk image per card size and colours, shared by every card that has them (a Tk image can be shown by any
    number of labels). Each face also holds its own reference, so dropping one here never blanks a card."""
    key = (w, h, fill, bg, accent)
    ph = _card_photos.get(key)
    if ph is None:
        from .fx import to_photo
        ph = to_photo(gfx.card_img(w, h, fill, bg, accent=accent))
        if len(_card_photos) >= 96:
            _card_photos.pop(next(iter(_card_photos)))
        _card_photos[key] = ph
    return ph


class _Accent:
    """card.accent.configure(bg=colour) recolours the rarity strip (kept compatible with the old Frame strip)."""

    def __init__(self, face):
        self.face = face

    def configure(self, bg=None, **_kw):
        if bg and bg != self.face.accent_color:
            self.face.accent_color = bg
            self.face._key = None
            self.face._schedule()
    config = configure


def card(parent, bg=None, accent=None, pady=0):
    """Rounded glass panel. `accent` adds a slim coloured strip on the left (item rarity), recolour it with
    card.accent.configure(bg=...). Children get a few pixels of inset so they never cover the round corners."""
    fill = T.GLASS2 if bg is None else bg
    outer = tk.Frame(parent, bg=fill, padx=8 if accent else 4, pady=4)    # the inset keeps corners / strip visible
    outer.face = _CardFace(outer, fill, accent)
    if accent:
        outer.accent = _Accent(outer.face)
    return outer


def section_label(parent, text, color=None, bg=None):
    """Small caps heading with a hairline running out to the right."""
    bg = bg or parent.cget("bg")
    f = tk.Frame(parent, bg=bg)
    tk.Label(f, text=text.upper(), fg=color or T.DIM, bg=bg, font=(T.FONT, 7, "bold")).pack(side="left")
    tk.Frame(f, bg=T.EDGE, height=1).pack(side="left", fill="x", expand=True, padx=(8, 0), pady=1)
    return f


def keycap_row(parent, spec, bg=None, size=8):
    """A hotkey written as little key labels: 'ctrl+d' -> [Ctrl] [D]."""
    bg = bg or parent.cget("bg")
    f = tk.Frame(parent, bg=bg)
    caps = T.keycaps(spec)
    for i, cap in enumerate(caps):
        tk.Label(f, text=cap, fg=T.TEXT, bg=T.GLASS3, font=(T.FONT, size, "bold"), padx=7, pady=2,
                 highlightbackground=T.EDGE, highlightthickness=1).pack(side="left")
        if i < len(caps) - 1:
            tk.Label(f, text="+", fg=T.DIM, bg=bg, font=(T.FONT, size)).pack(side="left", padx=3)
    return f


# -- window header ----------------------------------------------------------------------------------------------
def draw_logo(cv, cy):
    """The shrimp icon in a title bar's left corner (a gold diamond if the picture is missing)."""
    n = T.px(24)
    ph = fx.cached_photo(("logo", n), lambda: gfx.logo_img(n))
    if ph is not None:
        cv._logo_photo = ph
        cv.create_image(T.px(9), cy, image=ph, anchor="w", tags="logo")
    else:
        cv.create_text(T.px(17), cy, text="◆", fill=T.GOLD, font=(T.FONT, 12), anchor="w", tags="logo")


class GlassHeader(tk.Canvas):
    """Title bar: warm gradient with a gold hairline, a very soft reflection that drifts across now and then,
    status dot and window buttons. `on_shine(frac)` fires while the reflection sweeps so graphs can react."""
    H = 46
    CYCLE, SWEEP = 9.0, 1.8
    SHINE_W = 90

    def __init__(self, master, animator: Animator, title, subtitle, on_hide, on_close, on_shine=None):
        self.H = T.px(type(self).H)                       # the bar and its buttons follow the UI scale
        if hasattr(type(self), "BTN"):
            self.BTN, self.GAP = T.px(type(self).BTN), T.px(type(self).GAP)
        super().__init__(master, height=self.H, bg=T.GLASS, highlightthickness=0, bd=0)
        self.anim, self.title, self.subtitle = animator, title, subtitle
        self.on_hide, self.on_close, self.on_shine = on_hide, on_close, on_shine
        self.status, self.status_color, self.league = "", T.MUTED, ""
        self._t0 = time.time()
        self._built_w = 0
        self._shine_on = False
        self._bg_photo = self._shine_photo = None
        self.bind("<Configure>", lambda e: self._layout())
        self.bind("<Button-1>", self._click)
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._hover(None))
        self.anim.add(self._tick)

    def set_status(self, text, color=None):
        self.status, self.status_color = text, color or T.MUTED
        if self._built_w:
            self.itemconfigure("status_text", text=self.status[:30], state="normal" if self.status else "hidden")
            self.itemconfigure("status_dot", fill=self.status_color, state="normal" if self.status else "hidden")

    def set_league(self, league):
        self.league = league
        if self._built_w:
            self.itemconfigure("sub", text=self.subtitle + (f"  \u00b7  {league}" if league else ""))

    def _zone(self, x, y):
        w = self.winfo_width()
        if y < 8 or y > self.H - 8:
            return None
        if w - 34 <= x <= w - 8:
            return "close"
        if w - 64 <= x < w - 36:
            return "hide"
        return None

    def _click(self, e):
        z = self._zone(e.x, e.y)
        if z == "close":
            self.on_close()
        elif z == "hide":
            self.on_hide()

    def _motion(self, e):
        self._hover(self._zone(e.x, e.y))

    def _hover(self, zone):
        if not self._built_w:
            return
        self.itemconfigure("hv_close", state="normal" if zone == "close" else "hidden")
        self.itemconfigure("hv_hide", state="normal" if zone == "hide" else "hidden")

    def _tick(self, now):
        if not self._built_w:
            return
        ph = ((now - self._t0) % self.CYCLE) / self.SWEEP
        if ph >= 1:
            if self._shine_on:
                self._shine_on = False
                self.itemconfigure("shine", state="hidden")
                if self.on_shine:
                    self.on_shine(None)                       # the reflection has finished
            return
        frac = T.ease_in_out(ph)
        w = self._built_w
        cx = -self.SHINE_W + (w + self.SHINE_W) * frac
        self.coords("shine", cx, 0)
        if not self._shine_on:
            self._shine_on = True
            self.itemconfigure("shine", state="normal")
        if self.on_shine:
            self.on_shine(min(max((cx + self.SHINE_W / 2) / w, 0.0), 1.0))

    def _layout(self):
        w = max(self.winfo_width(), 200)
        if w == self._built_w:
            return
        self._built_w = w
        self.delete("all")
        h = self.H
        self._bg_photo = fx.to_photo(gfx.header_img(w, h))
        if self._bg_photo is not None:
            self.create_image(0, 0, anchor="nw", image=self._bg_photo)
        if self._shine_photo is None:
            self._shine_photo = fx.to_photo(gfx.shine_img(self.SHINE_W, h))
        self.create_image(-200, 0, anchor="nw", image=self._shine_photo, tags="shine", state="hidden")
        draw_logo(self, self.H / 2)
        self.create_text(T.px(36), self.H / 2 - T.px(8), text=self.title, fill=T.TEXT, font=(T.DISPLAY, 13, "bold"), anchor="w")
        self.create_text(T.px(36), self.H / 2 + T.px(10), text=self.subtitle + (f"  \u00b7  {self.league}" if self.league else ""),
                         fill=T.MUTED, font=(T.FONT, 8), anchor="w", tags="sub")
        self.create_oval(w - 224, 17, w - 216, 25, fill=self.status_color, outline="", tags="status_dot",
                         state="normal" if self.status else "hidden")
        self.create_text(w - 210, 21, text=self.status[:30], fill=T.MUTED, font=(T.FONT, 8), anchor="w",
                         tags="status_text", state="normal" if self.status else "hidden")
        self.create_rectangle(w - 64, 9, w - 36, 35, fill=T.GLASS3, outline="", tags="hv_hide", state="hidden")
        self.create_rectangle(w - 34, 9, w - 8, 35, fill=T.blend(T.GLASS2, T.CORAL, 0.35), outline="",
                              tags="hv_close", state="hidden")
        for x, glyph, col in ((w - 50, "\u2014", T.MUTED), (w - 21, "\u2715", T.MUTED)):
            self.create_text(x, 22, text=glyph, fill=col, font=(T.FONT, 10))


# -- title bar with the tab buttons (one row, drawn as golden glass) ------------------------------------------
class NavHeader(GlassHeader):
    """Brand on the left, one square glass icon button per tab on the right (the selected one is lit golden glass), then
    hide / close. The selected tab's name sits in small gold caps left of the buttons; hovering a button shows its name
    there instead. Also plays the tab bar's role: `select(key)`, `current`."""
    H = 50
    BTN, GAP, EDGE_PAD = 30, 6, 10
    TAB_ICONS = {"price": "price", "economy": "economy", "trends": "trends", "items": "items", "cards": "cards", "regex": "regex", "history": "history",
                 "live": "search", "atlas": "map", "settings": "settings"}

    def __init__(self, master, animator, title, subtitle, tabs, on_select, on_hide, on_close, on_shine=None,
                 glide=True):
        self.tabs, self.on_select, self.fx = list(tabs), on_select, glide
        self.current = self.tabs[0][0]
        self._hover_zone = None
        self._sheen = None
        self._sheen_run = False
        self._photos = {}
        super().__init__(master, animator, title, subtitle, on_hide, on_close, on_shine)
        self.bind("<Leave>", lambda e: self._set_hover(None))

    # -- geometry -------------------------------------------------------------------------------------------------
    def _centers(self):
        """zone -> x centre of its button, right to left: close, hide, then the tabs."""
        w = max(self.winfo_width(), 300)
        out, x = {}, w - self.EDGE_PAD - self.BTN / 2
        for z in ("close", "hide"):
            out[z] = x
            x -= self.BTN - 4
        x -= 14                                               # a little air between window buttons and tabs
        for key, _ in reversed(self.tabs):
            out["tab:" + key] = x
            x -= self.BTN + self.GAP
        return out

    def _zone(self, x, y):
        cy = self.H / 2
        if abs(y - cy) > self.BTN / 2 + 2:
            return None
        for z, cx in self._centers().items():
            half = (self.BTN - 6) / 2 if z in ("close", "hide") else self.BTN / 2
            if abs(x - cx) <= half + 1:
                return z
        return None

    # -- drawing --------------------------------------------------------------------------------------------------
    def _photo(self, key, make):
        ph = self._photos.get(key)
        if ph is None:
            ph = fx.cached_photo(key, make)
            self._photos[key] = ph
        return ph

    def _button_photo(self, zone):
        if zone in ("close", "hide"):
            state, glyph = "ghost", zone
        else:
            key = zone[4:]
            state, glyph = ("active" if key == self.current else "idle"), self.TAB_ICONS.get(key, "price")
        hov = 1.0 if zone == self._hover_zone and state != "active" else 0.0
        sheen = self._sheen if hov and state == "idle" else None
        sheen = None if sheen is None else round(sheen * 6) / 6
        if zone == "close" and hov:
            col = T.blend(T.TEXT, T.CORAL, 0.6)
        elif state == "active":
            col = T.BG
        else:
            col = T.TEXT if hov else T.MUTED

        def make():
            from PIL import Image
            b = gfx.nav_button_img(self.BTN, state, hov) if sheen is None else self._sheen_button(sheen)
            n = T.px(16)                                  # the glyph grows with its button
            ic = gfx.nav_icon(glyph, n, col)
            o = (b.width - n) // 2
            b = b.copy()
            b.alpha_composite(ic, (o, o))
            return b
        return self._photo(("navbtn", zone if zone in ("close", "hide") else glyph, state, hov, sheen, col), make)

    def _sheen_button(self, sheen):
        from PIL import Image
        img = Image.new("RGBA", (self.BTN + 2 * gfx.GLOW_PAD,) * 2, (0, 0, 0, 0))
        b = gfx.button_img(self.BTN, self.BTN, "glass", hover=1.0, radius=self.BTN / 3.2, sheen=sheen)
        img.paste(b, (gfx.GLOW_PAD, gfx.GLOW_PAD), b)
        return img

    def _label_text(self):
        z = self._hover_zone
        if z and z.startswith("tab:"):
            key = z[4:]
            return dict(self.tabs).get(key, "").upper(), (T.GOLD_HI if key == self.current else T.TEXT)
        return dict(self.tabs).get(self.current, "").upper(), T.GOLD

    def _draw_buttons(self):
        if not self._built_w:
            return
        self.delete("navbtn")
        cy = self.H / 2
        for z, cx in self._centers().items():
            ph = self._button_photo(z)
            if ph is not None:
                self.create_image(cx, cy, image=ph, tags=("navbtn", "nb:" + z))
        text, col = self._label_text()
        first = min(cx for z, cx in self._centers().items() if z.startswith("tab:"))
        right = first - self.BTN / 2 - 10
        title_end = T.px(36) + fx.text_width(self.title, 13, True, T.DISPLAY)
        if right - fx.text_width(text, 10, True, T.DISPLAY) > title_end + 10:   # a narrow window: the lit button says it
            self.create_text(right, cy, text=text, fill=col, font=(T.DISPLAY, 10, "bold"), anchor="e", tags="navbtn")

    def _layout(self):
        w = max(self.winfo_width(), 200)
        if w == self._built_w:
            return
        self._built_w = w
        self.delete("all")
        h = self.H
        self._bg_photo = fx.to_photo(gfx.header_img(w, h))
        if self._bg_photo is not None:
            self.create_image(0, 0, anchor="nw", image=self._bg_photo)
        if self._shine_photo is None:
            self._shine_photo = fx.to_photo(gfx.shine_img(self.SHINE_W, h))
        self.create_image(-200, 0, anchor="nw", image=self._shine_photo, tags="shine", state="hidden")
        draw_logo(self, h / 2)
        self.create_text(T.px(36), h / 2 - T.px(8), text=self.title, fill=T.TEXT, font=(T.DISPLAY, 13, "bold"),
                         anchor="w")
        self.create_text(T.px(36), h / 2 + T.px(10), text=self._sub_text(), fill=T.MUTED, font=(T.FONT, 8), anchor="w", tags="sub")
        self._draw_buttons()

    def _sub_text(self):
        return self.subtitle + (f"  \u00b7  {self.league}" if self.league else "")

    def set_status(self, text, color=None):          # the footer shows status; the header stays calm
        self.status, self.status_color = text, color or T.MUTED

    def set_league(self, league):
        self.league = league
        if self._built_w:
            self.itemconfigure("sub", text=self._sub_text())

    # -- interaction ----------------------------------------------------------------------------------------------
    def _click(self, e):
        z = self._zone(e.x, e.y)
        if z == "close":
            self.on_close()
        elif z == "hide":
            self.on_hide()
        elif z and z.startswith("tab:"):
            self.select(z[4:])

    def _motion(self, e):
        self._set_hover(self._zone(e.x, e.y))

    def _hover(self, zone):                           # GlassHeader's <Leave> hook
        self._set_hover(zone)

    def _set_hover(self, zone):
        if zone == getattr(self, "_hover_zone", None):
            return
        self._hover_zone = zone
        self.configure(cursor="hand2" if zone else "")
        self._sheen = None
        if zone and zone.startswith("tab:") and zone[4:] != self.current and self.fx and self.anim.enabled:
            self._sheen = 0.0                         # a quick light sweep over the glass under the cursor
            if not self._sheen_run:
                self._sheen_run = True
                self.after(30, self._sheen_step)
        self._draw_buttons()

    def _sheen_step(self):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        if self._sheen is None:
            self._sheen_run = False
            return
        self._sheen += 0.17
        if self._sheen > 1.0:
            self._sheen = None
            self._sheen_run = False
        self._draw_buttons()
        if self._sheen_run:
            self.after(30, self._sheen_step)

    def select(self, key, notify=True):
        self.current = key
        self._draw_buttons()
        if notify:
            self.on_select(key)

    def cursor_moved(self, *a, **k):
        pass

    def shine_passed(self, *a, **k):
        pass


# -- tab bar: a pill of glowing golden glass glides to the selected tab -----------------------------------------------------
class TabBar(tk.Canvas):
    H = 44
    PILL_H = 28                                           # glass pill height; the rest of the bar is its glow

    def __init__(self, master, animator: Animator, tabs, on_select, glide=True):
        super().__init__(master, height=self.H, bg=T.GLASS, highlightthickness=0, bd=0)
        self.tabs, self.on_select, self.anim, self.fx = tabs, on_select, animator, glide
        self.current = tabs[0][0]
        self._hover = None
        self._W = 0
        self._label_ids = []
        self._ind_x = self._ind_w = None          # left / right edge of the pill right now
        self._run = False
        self._flash = None                        # hover flash position on the hovered tab's soft pill
        self._flash_run = False
        self._pill_ph = self._hov_ph = None
        self.bind("<Configure>", lambda e: self._layout())
        self.bind("<Button-1>", self._click)
        self.bind("<Motion>", lambda e: self._set_hover(self._index_at(e.x) if e.y < self.H - 2 else None))
        self.bind("<Leave>", lambda e: self._set_hover(None))

    # -- geometry ---------------------------------------------------------------------------
    def _slots(self):
        w = max(self.winfo_width(), 300)
        n = len(self.tabs)
        return [(i * w / n, (i + 1) * w / n) for i in range(n)]

    def _span(self, i):
        label = self.tabs[i][1]
        a, b = self._slots()[i]
        half = fx.text_width(label, 11, True) / 2 + 17
        mid = (a + b) / 2
        return mid - half, mid + half

    def _target(self):
        for i, (k, _) in enumerate(self.tabs):
            if k == self.current:
                return self._span(i)
        return 0, 0

    def _layout(self):
        w = max(self.winfo_width(), 300)
        if w == self._W:
            return
        self._W = w
        self.delete("all")
        self.create_line(0, self.H - 1, w, self.H - 1, fill=T.EDGE)
        self._hov = self.create_image(0, self.H / 2 - 1, anchor="center", state="hidden")
        self._ind = self.create_image(0, self.H / 2 - 1, anchor="center")
        self._label_ids = []
        for (key, label), (a, b) in zip(self.tabs, self._slots()):
            self._label_ids.append(self.create_text((a + b) / 2, self.H / 2 - 1, text=label, fill=T.MUTED,
                                                    font=(T.DISPLAY, 11, "bold")))
        self._ind_x, self._ind_w = self._target()
        self._place_pill()
        self._style_labels()

    def _pill_photo(self, width, strength=1.0, sheen=None):
        wq = max(int(round(width / 2.0)) * 2, 24)
        sq = round(strength * 8) / 8
        shq = None if sheen is None else round(sheen * 8) / 8
        return fx.cached_photo(("pill", wq, self.PILL_H, sq, shq),
                               lambda: gfx.glass_glow_img(wq, self.PILL_H, strength=sq, sheen=shq))

    def _place_pill(self):
        if self._ind_x is None:
            return
        ph = self._pill_photo(self._ind_w - self._ind_x)
        if ph is not None:
            self._pill_ph = ph
            self.itemconfigure(self._ind, image=ph)
        self.coords(self._ind, (self._ind_x + self._ind_w) / 2, self.H / 2 - 1)

    def _style_labels(self):
        for i, (key, _) in enumerate(self.tabs):
            if i >= len(self._label_ids):
                break
            sel = key == self.current
            col = T.blend(T.GOLD_HI, "#ffffff", 0.25) if sel else (T.TEXT if i == self._hover else T.MUTED)
            self.itemconfigure(self._label_ids[i], fill=col)

    # -- interaction ------------------------------------------------------------------------------
    def select(self, key, notify=True):
        self.current = key
        if self._W and self._hover is not None and self.tabs[self._hover][0] == key:
            self.itemconfigure(self._hov, state="hidden")          # the pill itself is the highlight now
        self._style_labels()
        if self._W:
            if not (self.fx and self.anim.enabled):
                self._ind_x, self._ind_w = self._target()
                self._place_pill()
            else:
                self._glide()
        if notify:
            self.on_select(key)

    def _glide(self):
        if self._run:
            return
        self._run = True
        self.after(16, self._glide_step)

    def _glide_step(self):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        tx0, tx1 = self._target()
        self._ind_x += (tx0 - self._ind_x) * 0.30
        self._ind_w += (tx1 - self._ind_w) * 0.30
        if abs(tx0 - self._ind_x) < 0.5 and abs(tx1 - self._ind_w) < 0.5:
            self._ind_x, self._ind_w = tx0, tx1
            self._run = False
        self._place_pill()
        if self._run:
            self.after(16, self._glide_step)

    def _index_at(self, x):
        for i, (a, b) in enumerate(self._slots()):
            if a <= x < b:
                return i
        return None

    def _click(self, e):
        i = self._index_at(e.x)
        if i is not None:
            self.select(self.tabs[i][0])

    def _set_hover(self, i):
        if i == self._hover:
            return
        self._hover = i
        self._style_labels()
        if not self._W:
            return
        if i is None or self.tabs[i][0] == self.current:
            self.itemconfigure(self._hov, state="hidden")
            return
        a, b = self._span(i)
        self.coords(self._hov, (a + b) / 2, self.H / 2 - 1)
        self.itemconfigure(self._hov, state="normal")
        self._flash = 0.0                                   # a quick light sweep over the soft glass under the cursor
        self._draw_flash(b - a)
        if self.fx and self.anim.enabled and not self._flash_run:
            self._flash_run = True
            self.after(30, lambda: self._flash_step(b - a))

    def _draw_flash(self, width):
        ph = self._pill_photo(width, 0.26, self._flash)
        if ph is not None:
            self._hov_ph = ph
            self.itemconfigure(self._hov, image=ph)

    def _flash_step(self, width):
        try:
            if not self.winfo_exists() or self._hover is None:
                self._flash_run = False
                return
        except tk.TclError:
            return
        self._flash = (self._flash or 0.0) + 0.16
        if self._flash > 1.0:
            self._flash = None
            self._flash_run = False
            self._draw_flash(width)
            return
        self._draw_flash(width)
        self.after(30, lambda: self._flash_step(width))

    # the app forwards cursor / header-reflection events; the bar does not need them
    def cursor_moved(self, *a, **k):
        pass

    def shine_passed(self, *a, **k):
        pass


# -- virtual table ------------------------------------------------------------------------------------------
class RowTable(tk.Canvas):
    """Scrollable table drawn on one canvas (fast for hundreds of rows).

    columns: [{key, title, w, kind: text|num|pct|spark|grade|item|money, anchor, color_key}]
    Row keys the table understands besides the column keys: `icon` / `icon_fallback` (url), `icon_tint` (colour of
    the neutral placeholder tile) and `_id` (keeps the selection across refreshes)."""
    HEAD = 26

    def __init__(self, master, columns, row_h=30, on_select=None, on_double=None, height=280, icons=None,
                 on_hover=None):
        super().__init__(master, height=height, bg=T.GLASS, highlightthickness=0, bd=0)
        self.cols, self.row_h = columns, row_h
        self.rows, self.sel, self.hover = [], None, None
        self.offset = 0
        self.on_select, self.on_double = on_select, on_double
        self.icons, self.on_hover = icons, on_hover
        self._refs = []
        self._hover_job = None
        self._redraw_job = None
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", self._click)
        self.bind("<Double-Button-1>", self._double)
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))

    def set_rows(self, rows, keep_selection=False):
        sel_key = self.rows[self.sel].get("_id") if (keep_selection and self.sel is not None
                                                      and self.sel < len(self.rows)) else None
        self.rows = rows
        self.sel = None
        if sel_key is not None:
            for i, r in enumerate(rows):
                if r.get("_id") == sel_key:
                    self.sel = i
        self.offset = min(self.offset, self._max_offset())
        self.redraw()

    def _max_offset(self):
        view = max(self.winfo_height() - self.HEAD, 50)
        return max(0, len(self.rows) * self.row_h - view)

    def on_wheel(self, delta):
        self.offset = min(max(0, self.offset - delta * 0.6), self._max_offset())
        self.redraw()

    def _row_at(self, y):
        if y < self.HEAD:
            return None
        i = int((y - self.HEAD + self.offset) // self.row_h)
        return i if 0 <= i < len(self.rows) else None

    def _click(self, e):
        i = self._row_at(e.y)
        if i is not None:
            self.sel = i
            self.redraw()
            if self.on_select:
                self.on_select(i, self.rows[i])

    def _double(self, e):
        i = self._row_at(e.y)
        if i is not None and self.on_double:
            self.on_double(i, self.rows[i])

    def _motion(self, e):
        self._set_hover(self._row_at(e.y))

    def _set_hover(self, i):
        if i != self.hover:
            self.hover = i
            self.redraw()
            if self.on_hover:
                if self._hover_job:
                    self.after_cancel(self._hover_job)
                    self._hover_job = None
                if i is not None and i < len(self.rows):
                    row = self.rows[i]
                    self._hover_job = self.after(260, lambda: self.on_hover(i, row))

    def _icon_ready(self):
        if not self._redraw_job:
            self._redraw_job = self.after(60, self._deferred_redraw)

    def _deferred_redraw(self):
        self._redraw_job = None
        self.redraw()

    def _icon(self, url, size):
        if not url or not self.icons:
            return None
        return self.icons.photo(url, size, on_ready=self._icon_ready, lazy=True)

    def _failed(self, url):
        f = getattr(self.icons, "failed", None)
        return bool(url and f and f(url))

    def _row_icon(self, r, size):
        """The row's picture: its own icon; the fallback (e.g. the divination-card inventory icon) when it has none
        or it cannot be downloaded; a neutral tile otherwise."""
        url, fb = r.get("icon"), r.get("icon_fallback")
        ph = self._icon(url, size)
        if ph is None and fb and (not url or self._failed(url)):
            ph = self._icon(fb, size)
            if ph is None and self._failed(fb):
                ph = fx.cached_photo(("cardglyph", size), lambda: gfx.card_glyph(max(8, int(size * 0.72)), size))
        if ph is None and not url and not fb:
            tint = r.get("icon_tint") or T.MUTED
            ph = fx.cached_photo(("ph", size, tint), lambda: gfx.placeholder_icon(size, tint))
        return ph

    def select(self, i, notify=True):
        if 0 <= i < len(self.rows):
            self.sel = i
            top = i * self.row_h
            view = max(self.winfo_height() - self.HEAD, 50)
            if top < self.offset or top + self.row_h > self.offset + view:
                self.offset = min(max(0, top - self.row_h), self._max_offset())
            self.redraw()
            if notify and self.on_select:
                self.on_select(i, self.rows[i])

    def redraw(self):
        self.delete("all")
        self._refs = []
        W, Hh = max(self.winfo_width(), 200), max(self.winfo_height(), 80)
        total_w = sum(c["w"] for c in self.cols)
        scale = (W - 14) / total_w if total_w else 1
        xs, x = [], 4
        for c in self.cols:
            xs.append(x)
            x += c["w"] * scale
        first = int(self.offset // self.row_h)
        last = min(len(self.rows), first + int((Hh - self.HEAD) // self.row_h) + 2)
        sep = T.blend(T.GLASS, T.EDGE, 0.55)
        for i in range(first, last):
            r = self.rows[i]
            y = self.HEAD + i * self.row_h - self.offset
            if y + self.row_h < self.HEAD or y > Hh:
                continue
            if i == self.sel or i == self.hover:
                strength = 1.0 if i == self.sel else 0.32
                band = fx.cached_photo(("row", W, self.row_h, strength),
                                       lambda st=strength: gfx.glass_row_img(W, self.row_h, st))
                if band is not None:
                    self._refs.append(band)
                    self.create_image(0, y, anchor="nw", image=band)
                elif i == self.sel:
                    self.create_rectangle(0, y, W, y + self.row_h, fill=T.blend(T.GLASS, T.GOLD, 0.14), outline="")
                    self.create_rectangle(0, y + 3, 2, y + self.row_h - 3, fill=T.GOLD, outline="")
            self.create_line(8, y + self.row_h - 1, W - 8, y + self.row_h - 1, fill=sep)
            for c, cx in zip(self.cols, xs):
                self._cell(c, r, cx, y, c["w"] * scale)
        # header (sticky)
        self.create_rectangle(0, 0, W, self.HEAD, fill=T.GLASS, outline="")
        self.create_line(0, self.HEAD - 1, W, self.HEAD - 1, fill=T.EDGE)
        for c, cx in zip(self.cols, xs):
            right = c.get("anchor") == "e" or c.get("kind") in ("num", "money", "pct")
            self.create_text(cx + (c["w"] * scale - 8 if right else 4), self.HEAD / 2, text=c["title"],
                             fill=T.DIM, anchor="e" if right else "w", font=(T.FONT, 7, "bold"))
        mo = self._max_offset()
        if mo > 0:                                                                  # scroll thumb
            view = Hh - self.HEAD
            th = max(24, view * view / (view + mo))
            ty = self.HEAD + (view - th) * (self.offset / mo)
            self.create_rectangle(W - 4, ty, W - 1, ty + th, fill=T.blend(T.EDGE, T.MUTED, 0.4), outline="")

    def _cell(self, c, r, x, y, w):
        kind, val = c.get("kind", "text"), r.get(c["key"])
        cy = y + self.row_h / 2
        color = r.get(c.get("color_key", ""), T.TEXT) if c.get("color_key") else T.TEXT
        if kind in ("text", "num"):
            if val is None:
                return
            right = kind == "num" or c.get("anchor") == "e"
            if kind == "num" and not c.get("color_key"):
                color = T.GOLD
            elif kind == "text" and not c.get("color_key"):
                color = T.MUTED if c.get("muted") else T.TEXT
            self.create_text(x + (w - 8 if right else 4), cy, text=fx.elide(val, w - 12, 9, kind == "num"), fill=color,
                             anchor="e" if right else "w", font=(T.FONT, 9, "bold" if kind == "num" else "normal"))
        elif kind == "item":
            size = self.row_h - 8
            ph = self._row_icon(r, size)
            if ph is not None:
                self._refs.append(ph)
                self.create_image(x + 6 + size / 2, cy, image=ph)
            else:
                self.create_rectangle(x + 6, cy - size / 2 + 2, x + 6 + size - 4, cy + size / 2 - 2,
                                      fill=T.GLASS2, outline=T.EDGE)
            self.create_text(x + size + 16, cy, text=fx.elide(val or "", w - size - 22), fill=color, anchor="w",
                             font=(T.FONT, 9))
        elif kind == "money":
            if not val:
                self.create_text(x + w - 8, cy, text="-", fill=T.DIM, anchor="e", font=(T.FONT, 8))
                return
            text, url = val
            ph = self._icon(url, 16)
            ix = x + w - 8
            if ph is not None:
                self._refs.append(ph)
                self.create_image(ix - 8, cy, image=ph)
                ix -= 20
            self.create_text(ix, cy, text=text, fill=T.GOLD, anchor="e", font=(T.FONT, 9, "bold"))
        elif kind == "pct":
            if val is None:
                self.create_text(x + w - 8, cy, text="-", fill=T.DIM, anchor="e", font=(T.FONT, 8))
                return
            col = T.trend_color(val)
            arrow = "\u25b2" if val >= 0 else "\u25bc"
            self.create_text(x + w - 8, cy, text=f"{arrow} {abs(val):.1f}%",
                             fill=col, anchor="e", font=(T.FONT, 8, "bold"))
        elif kind == "spark":
            draw_sparkline(self, x + 4, y + 7, w - 12, self.row_h - 14, val)
        elif kind == "grade":
            col = r.get(c.get("color_key", ""), T.MUTED)
            self.create_oval(x + w / 2 - 10, cy - 10, x + w / 2 + 10, cy + 10,
                             fill=T.blend(col, T.GLASS, 0.82), outline=T.blend(col, T.GLASS, 0.25))
            self.create_text(x + w / 2, cy, text=val or "-", fill=col, font=(T.FONT, 9, "bold"))


class ScrollFrame(tk.Frame):
    """Vertical scroll container with a slim scroll thumb; children go in `.body`."""

    def __init__(self, master, bg=T.GLASS):
        super().__init__(master, bg=bg)
        self.cv = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.bar = tk.Canvas(self, bg=bg, width=6, highlightthickness=0, bd=0)
        self.bar.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.cv, bg=bg)
        self._win = self.cv.create_window(0, 0, window=self.body, anchor="nw")
        self._bg = bg
        self.body.bind("<Configure>", lambda e: (self.cv.configure(scrollregion=self.cv.bbox("all")), self._thumb()))
        self.cv.bind("<Configure>", lambda e: (self.cv.itemconfigure(self._win, width=e.width), self._thumb()))
        self.bar.bind("<Button-1>", self._bar_drag)
        self.bar.bind("<B1-Motion>", self._bar_drag)

    def _thumb(self):
        try:
            lo, hi = self.cv.yview()
        except tk.TclError:
            return
        self.bar.delete("all")
        if hi - lo >= 0.999:
            return
        h = max(self.bar.winfo_height(), 1)
        self.bar.create_rectangle(1, h * lo + 2, 5, max(h * hi - 2, h * lo + 20), fill=T.blend(T.EDGE, T.MUTED, 0.35),
                                  outline="")

    def _bar_drag(self, e):
        h = max(self.bar.winfo_height(), 1)
        lo, hi = self.cv.yview()
        self.cv.yview_moveto(min(max(e.y / h - (hi - lo) / 2, 0.0), 1.0))
        self._thumb()

    def on_wheel(self, delta):
        bbox = self.cv.bbox("all")
        if bbox and (bbox[3] - bbox[1]) > self.cv.winfo_height():
            self.cv.yview_scroll(int(-delta / 40), "units")
            self._thumb()

    def to_top(self):
        self.cv.yview_moveto(0)
        self._thumb()


DIV_FROM = 0.9                                         # shown in divines from about one divine up (as the price check)


def _div_rate(app):
    eng = getattr(app, "engine", None)
    try:
        return eng.ninja.chaos_per_div() if eng else None
    except Exception:
        return None


def _cur_icon(app, cid):
    eng = getattr(app, "engine", None)
    try:
        return eng.currency_icon(cid) if eng and hasattr(eng, "currency_icon") else None
    except Exception:
        return None


def money(app, chaos):
    """(text, icon url) for an amount in chaos: divines from about a divine up, else chaos - the real currency icon
    goes next to the number (RowTable "money" cells, Money). Without an icon the text carries 'c' / ' div'."""
    if chaos is None:
        return None
    rate = _div_rate(app)
    if rate and chaos >= rate * DIV_FROM:
        url, txt = _cur_icon(app, "divine"), T.fmt_amount(chaos / rate, True)
        return (txt, url) if url else (txt + " div", None)
    url, txt = _cur_icon(app, "chaos"), T.fmt_amount(chaos)
    return (txt, url) if url else (txt + "c", None)


def money_text(app, chaos):
    """The same amount for running text: '1.50 div' / '120c'."""
    if chaos is None:
        return "-"
    rate = _div_rate(app)
    if rate and chaos >= rate * DIV_FROM:
        return f"{T.fmt_amount(chaos / rate, True)} div"
    return f"{T.fmt_amount(chaos)}c"


def money_label(parent, app, chaos, color=None, size=8, bold=True):
    """A Money widget showing one amount (grid cells); '-' in dim text when there is none."""
    m = Money(parent, getattr(app, "icons", None), size=size, bold=bold)
    v = money(app, chaos)
    m.set([(v[0], v[1], color or T.GOLD)] if v else [("-", None, T.DIM)])
    return m


class Money(tk.Frame):
    """'162,000 [chaos icon]  \u2248 810 [divine icon]' - amounts followed by the real currency icons."""

    def __init__(self, master, icons, bg=None, size=10, bold=True):
        super().__init__(master, bg=bg or master.cget("bg"))
        self.icons, self.size, self.bold = icons, size, bold
        self._parts = []
        self._refs = []
        self._job = None

    def set(self, parts):
        """parts: [(text, icon_url | None, colour | None, size | None)]"""
        self._parts = parts
        self._render()

    def _render(self):
        self._job = None
        for w in self.winfo_children():
            w.destroy()
        self._refs = []
        bg = self.cget("bg")
        for part in self._parts:
            text, url = part[0], part[1]
            col = part[2] if len(part) > 2 and part[2] else T.GOLD
            sz = part[3] if len(part) > 3 and part[3] else self.size
            tk.Label(self, text=text, fg=col, bg=bg, font=(T.FONT, sz, "bold" if self.bold else "normal")).pack(
                side="left")
            if url and self.icons:
                ph = self.icons.photo(url, int(sz * 1.9), on_ready=self._later)
                if ph is not None:
                    self._refs.append(ph)
                    tk.Label(self, image=ph, bg=bg, bd=0).pack(side="left", padx=(3, 8))
                else:
                    tk.Label(self, text=" ", bg=bg).pack(side="left", padx=(2, 8))
            else:
                tk.Label(self, text=" ", bg=bg).pack(side="left", padx=2)

    def _later(self):
        if not self._job:
            self._job = self.after(60, self._render)
