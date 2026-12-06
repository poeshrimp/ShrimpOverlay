"""Map regex tab: click map modifiers to mark them "never run" (red) or "want" (green), set minimum Atlas Drops /
rarity / pack size, copy the string into the stash or map device search box. Presets are kept in the config.
The model (tokens, building, saving) is shrimp/mapregex.py; this file is only the controls."""
from __future__ import annotations

import tkinter as tk

from .. import clipboard, gameicons, mapregex
from ..config import save_config
from . import fx, gfx
from . import theme as T
from .fx import Button, Chip
from .widgets import ScrollFrame, card, chip_icon, icon_chip, make_entry, section_label

MARK = {"": ("·", T.DIM), "avoid": ("✕", T.CORAL), "want": ("✓", T.EMERALD)}
TINT = {"": None, "avoid": T.CORAL, "want": T.EMERALD}


def _lbl(parent, text="", fg=T.TEXT, size=9, bold=False, bg=None, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=bg or parent.cget("bg"),
                    font=(T.FONT, size, "bold" if bold else "normal"), **kw)


class _Row(tk.Frame):
    """One modifier line. Click: neutral -> avoid -> want -> neutral; right-click: back to neutral."""

    def __init__(self, master, fam, on_click):
        super().__init__(master, bg=T.GLASS, cursor="hand2")
        self.fam, self.state, self.hover = fam, "", False
        self.mark = _lbl(self, "", width=2, size=10, bold=True)
        self.mark.pack(side="left", padx=(6, 2))
        self.text = _lbl(self, fam["text"], anchor="w", justify="left")
        self.text.pack(side="left", fill="x", expand=True, pady=3)
        tag = "T17" if fam.get("t17") else fam.get("kind", "").upper().replace("/", " · ")
        # rare-only suffixes show in their own colour in the game too
        col = T.CYAN if fam.get("t17") else T.GOLD if fam.get("kind") == "rare only" else T.DIM
        self.tag = _lbl(self, tag, col, 7, True)
        self.tag.pack(side="right", padx=8)
        for w in (self, self.mark, self.text, self.tag):
            w.bind("<Button-1>", lambda e: on_click(self, None))
            w.bind("<Button-3>", lambda e: on_click(self, ""))
            w.bind("<Enter>", lambda e: self._hover(True))
            w.bind("<Leave>", lambda e: self._hover(False))
        self.paint()

    def _hover(self, on):
        self.hover = on
        self.paint()

    def paint(self):
        sym, col = MARK[self.state]
        tint = TINT[self.state]
        bg = T.blend(T.GLASS2, tint, 0.22) if tint else (T.GLASS2 if self.hover else T.GLASS)
        self.configure(bg=bg)
        self.mark.configure(text=sym, fg=col, bg=bg)
        self.text.configure(bg=bg, fg=T.TEXT if self.state or self.hover else T.blend(T.TEXT, T.MUTED, 0.4))
        self.tag.configure(bg=bg)


class _TierToggle(tk.Frame):
    """One map tier in the map-stash style row: the tier's map icon (its number is in the art; the number as text
    until the icon is in), a golden glass frame when picked. Shift-click picks the range from the last click."""

    SIZE = 26

    def __init__(self, master, tier, url, icons, on_click):
        super().__init__(master, bg=T.GLASS, cursor="hand2", padx=2, pady=2)
        self.tier, self.on, self.icons, self.url = tier, False, icons, url
        self.size = T.px(self.SIZE)
        # a neutral tile with the number on it until the map icon is in (image mode keeps the size in pixels)
        self._ph = fx.cached_photo(("ph", self.size, T.MUTED), lambda: gfx.placeholder_icon(self.size, T.MUTED))
        self.lbl = tk.Label(self, text=str(tier), fg=T.MUTED, font=(T.FONT, 8, "bold"), bd=0, cursor="hand2",
                            compound="center", **({"image": self._ph} if self._ph is not None else {}))
        self.lbl.pack()
        for w in (self, self.lbl):
            w.bind("<Button-1>", lambda e: on_click(self, bool(e.state & 0x0001)))
        self.load()
        self.paint()

    def load(self):
        ph = self.icons.photo(self.url, self.size, on_ready=self._ready, lazy=True) if (self.icons and self.url)             else None
        if ph is not None:
            self._ph = ph
            self.lbl.configure(image=ph, text="")

    def _ready(self):
        try:
            if self.winfo_exists():
                self.load()
        except tk.TclError:
            pass

    def paint(self):
        bg = T.blend(T.GLASS2, T.GOLD, 0.55) if self.on else T.GLASS
        self.configure(bg=bg)
        self.lbl.configure(bg=T.blend(T.GLASS2, T.GOLD, 0.25) if self.on else T.GLASS2,
                           fg=T.GOLD if self.on else T.MUTED)


class RegexTab(tk.Frame):
    def __init__(self, app, parent, fams=None):
        super().__init__(parent, bg=T.GLASS)
        self.app = app
        self.fams = fams if fams is not None else mapregex.families()
        self.sel = mapregex.Selection(self.fams).from_cfg(app.cfg.get("regex_current"))
        self.only_marked = False
        self.hide_t17 = bool(app.cfg.get("regex_hide_t17", False))

        out = card(self)
        out.pack(fill="x", padx=10, pady=(10, 4))
        section_label(out, "Paste into the map stash or map device search").pack(fill="x", padx=8, pady=(6, 4))
        self.out_var = tk.StringVar()
        self.out = make_entry(out, self.out_var, width=60, size=10, state="readonly", readonlybackground=T.GLASS)
        self.out.configure(font=(T.MONO, 10))
        self.out.pack(fill="x", padx=8, ipady=5)
        bar = tk.Frame(out, bg=out.cget("bg"))
        bar.pack(fill="x", padx=8, pady=(6, 6))
        self.length = _lbl(bar, "", T.MUTED, 8, True)
        self.length.pack(side="left")
        self.problem = _lbl(bar, "", T.CORAL, 8)
        self.problem.pack(side="left", padx=8)
        Button(bar, "Clear", self.clear, kind="glass", height=26, size=8, width=64).pack(side="right")
        self.copy_btn = Button(bar, "Copy", self.copy, kind="gold", height=26, size=8, width=80)
        self.copy_btn.pack(side="right", padx=(0, 6))

        self._maps_row()

        opts = tk.Frame(self, bg=T.GLASS)
        opts.pack(fill="x", padx=12, pady=(4, 2))
        self.min_vars = {}
        for key, label, _frag in mapregex.PROPERTIES:
            _lbl(opts, {"pack": "Pack size", "quantity": "Atlas drops"}.get(key, label.split()[-1]) + " ≥", T.MUTED, 8).pack(side="left")
            v = tk.StringVar(value=str(self.sel.mins.get(key, "")))
            e = make_entry(opts, v, width=4, justify="center")
            e.pack(side="left", padx=(4, 1), ipady=2)
            app.bind_entry(e)
            _lbl(opts, "%", T.DIM, 8).pack(side="left", padx=(0, 10))
            v.trace_add("write", lambda *a, k=key, var=v: self._min_changed(k, var))
            self.min_vars[key] = v
        opts = tk.Frame(self, bg=T.GLASS)
        opts.pack(fill="x", padx=12, pady=(2, 2))
        for key, label in mapregex.DELIRIOUS:                 # a Delirium Orb's share is random: give a range
            _lbl(opts, label, T.MUTED, 8).pack(side="left")
            v = tk.StringVar(value=str(self.sel.mins.get(key, "")))
            e = make_entry(opts, v, width=4, justify="center")
            e.pack(side="left", padx=(4, 1), ipady=2)
            app.bind_entry(e)
            _lbl(opts, "%", T.DIM, 8).pack(side="left", padx=(0, 6))
            v.trace_add("write", lambda *a, k=key, var=v: self._min_changed(k, var))
            self.min_vars[key] = v
        self.all_chip = Chip(opts, "Need every green", self.sel.want_all, self._want_all, T.EMERALD)
        self.all_chip.pack(side="right")

        pre = tk.Frame(self, bg=T.GLASS)
        pre.pack(fill="x", padx=12, pady=(4, 2))
        _lbl(pre, "Presets", T.MUTED, 8).pack(side="left")
        self.preset_box = tk.Frame(pre, bg=T.GLASS)
        self.preset_box.pack(side="left", fill="x", expand=True, padx=6)
        Button(pre, "Save", self.save_preset, kind="glass", height=24, size=8, width=52).pack(side="right")
        self.name_var = tk.StringVar()
        ne = make_entry(pre, self.name_var, width=12)
        ne.pack(side="right", padx=4, ipady=2)
        app.bind_entry(ne)

        find = tk.Frame(self, bg=T.GLASS)
        find.pack(fill="x", padx=12, pady=(6, 2))
        _lbl(find, "Find", T.MUTED, 8).pack(side="left", padx=(0, 6))
        self.query = tk.StringVar()
        fe = make_entry(find, self.query, width=22)
        fe.configure(bg=T.GLASS2)
        fe.pack(side="left", ipady=3)
        app.bind_entry(fe)
        self.query.trace_add("write", lambda *a: self._filter())
        self.count = _lbl(find, "", T.DIM, 8)
        self.count.pack(side="left", padx=8)
        Chip(find, "Hide T17", self.hide_t17, self._toggle_t17, T.CYAN).pack(side="right")
        Chip(find, "Marked only", False, self._toggle_marked, T.GOLD).pack(side="right", padx=4)

        self.scroll = ScrollFrame(self)
        self.scroll.pack(fill="both", expand=True, padx=10, pady=(4, 2))
        self.on_wheel = self.scroll.on_wheel
        self.rows = {}
        for fam in sorted(self.fams.values(), key=lambda f: (f.get("t17", False), f["text"].lower())):
            r = _Row(self.scroll.body, fam, self._clicked)
            r.state = self.sel.marks.get(fam["id"], "")
            r.paint()
            self.rows[fam["id"]] = r
        _lbl(self, "Left-click: red = never run it, green = want it. Right-click clears. Tokens are checked against every "
                   "other map modifier and map implicit, so they only hit their own line. Tier icons: shift-click "
                   "picks a range; none picked = every map.",
             T.DIM, 7, anchor="w", justify="left", wraplength=580).pack(fill="x", padx=12, pady=(2, 6))
        self._presets()
        self._filter()
        self._update()

    # -- map stash style tier / special-map icons ---------------------------------------------------------------
    def _maps_row(self):
        eng = getattr(self.app, "engine", None)
        static = getattr(eng, "static", None) if eng else None
        icons = getattr(self.app, "icons", None)
        row = tk.Frame(self, bg=T.GLASS)
        row.pack(fill="x", padx=12, pady=(6, 0))
        _lbl(row, "Tier", T.MUTED, 8, width=6, anchor="w").pack(side="left")
        self.tier_btns = {}
        self._last_tier = None
        for t in mapregex.TIERS:
            b = _TierToggle(row, t, gameicons.map_tier(static, t), icons, self._tier_clicked)
            b.on = t in self.sel.tiers
            b.paint()
            b.pack(side="left", padx=(0, 1))
            self.tier_btns[t] = b
        row = tk.Frame(self, bg=T.GLASS)
        row.pack(fill="x", padx=12, pady=(3, 0))
        _lbl(row, "Special", T.MUTED, 8, width=6, anchor="w").pack(side="left")
        self.special_chips = {}
        for k, label, _name in gameicons.SPECIAL_MAPS:
            url = gameicons.special(static, k, getattr(eng, "ninja", None) if eng else None)
            c = icon_chip(row, self.app, label, url, k in self.sel.specials,
                          lambda on, k=k: self._special(k, on), T.GOLD, size=18, height=26, reserve=True)
            c._icon_url = url
            c.pack(side="left", padx=(0, 4))
            self.special_chips[k] = c

    def on_show(self):
        """Icons the trade site's static data was not loaded for yet when the tab was built."""
        eng = getattr(self.app, "engine", None)
        static = getattr(eng, "static", None) if eng else None
        ninja = getattr(eng, "ninja", None) if eng else None
        for k, c in self.__dict__.get("special_chips", {}).items():
            if not c.__dict__.get("_icon_url"):
                c._icon_url = gameicons.special(static, k, ninja)
                chip_icon(c, self.app, c._icon_url, 18)
        if not static:
            return
        for t, b in self.__dict__.get("tier_btns", {}).items():
            if not b.url:
                b.url = gameicons.map_tier(static, t)
                b.load()

    data_updated = on_show                                # poe.ninja / item data arrived: fill in icons

    def _tier_clicked(self, btn, shift=False):
        t = btn.tier
        if shift and self._last_tier is not None:
            lo, hi = sorted((self._last_tier, t))
            want = self._last_tier in self.sel.tiers
            for x in range(lo, hi + 1):
                (self.sel.tiers.add if want else self.sel.tiers.discard)(x)
        else:
            self.sel.toggle_tier(t)
        self._last_tier = t
        self._sync_maps()
        self._update()

    def _special(self, k, on):
        (self.sel.specials.add if on else self.sel.specials.discard)(k)
        self._update()

    def _sync_maps(self):
        for t, b in self.__dict__.get("tier_btns", {}).items():
            if b.on != (t in self.sel.tiers):
                b.on = t in self.sel.tiers
                b.paint()
        for k, c in self.__dict__.get("special_chips", {}).items():
            if c.on != (k in self.sel.specials):
                c.on = k in self.sel.specials
                c._style()

    # -- selection -------------------------------------------------------------------------------------------------
    def _clicked(self, row, force):
        fid = row.fam["id"]
        if force == "":
            self.sel.marks.pop(fid, None)
        else:
            self.sel.cycle(fid)
        row.state = self.sel.marks.get(fid, "")
        row.paint()
        if self.only_marked:
            self._filter()
        self._update()

    def _min_changed(self, key, var):
        self.sel.set_min(key, var.get())
        self._update()

    def _want_all(self, on):
        self.sel.want_all = bool(on)
        self._update()

    def clear(self):
        self.sel.clear()
        for v in self.min_vars.values():
            v.set("")
        self._sync_maps()
        self._sync_rows()

    def _sync_rows(self):
        for fid, r in self.rows.items():
            r.state = self.sel.marks.get(fid, "")
            r.paint()
        self._filter()
        self._update()

    def _update(self):
        rx, problems = self.sel.regex()
        self.out_var.set(rx)
        n = len(rx)
        self.length.configure(text=f"{n} / {mapregex.MAX_LEN}", fg=T.CORAL if n > mapregex.MAX_LEN else T.MUTED)
        self.problem.configure(text=problems[0] if problems else "")
        self.app.cfg["regex_current"] = self.sel.to_cfg()

    def copy(self):
        rx = self.out_var.get()
        if not rx:
            return
        if not clipboard.set_text(rx):
            try:
                self.clipboard_clear()
                self.clipboard_append(rx)
            except tk.TclError:
                return
        self.app.status("Regex copied - paste it into the search box (Ctrl+F in the stash)", "ok")

    # -- list ------------------------------------------------------------------------------------------------------
    def _toggle_marked(self, on):
        self.only_marked = bool(on)
        self._filter()

    def _toggle_t17(self, on):
        self.hide_t17 = bool(on)
        self.app.cfg["regex_hide_t17"] = self.hide_t17
        self._filter()

    def visible_ids(self):
        shown = {f["id"] for f in mapregex.search(self.fams, self.query.get())}
        return [fid for fid, r in self.rows.items() if fid in shown
                and not (self.hide_t17 and r.fam.get("t17") and not r.state)
                and not (self.only_marked and not r.state)]

    def _filter(self):
        vis = self.visible_ids()
        for r in self.rows.values():
            r.pack_forget()
        for fid in vis:
            self.rows[fid].pack(fill="x", pady=1)
        self.count.configure(text=f"{len(vis)} of {len(self.rows)} modifiers")
        self.scroll.to_top()

    # -- presets ---------------------------------------------------------------------------------------------------
    def presets(self):
        p = self.app.cfg.get("regex_presets")
        if not isinstance(p, dict):
            p = self.app.cfg["regex_presets"] = {}
        return p

    def _presets(self):
        for w in self.preset_box.winfo_children():
            w.destroy()
        names = sorted(self.presets(), key=str.lower)
        if not names:
            _lbl(self.preset_box, "none yet - name the current picks and press Save", T.DIM, 8).pack(side="left")
        for name in names:
            c = Chip(self.preset_box, name, False, None, T.GOLD)
            c.unbind("<Button-1>")
            c.bind("<Button-1>", lambda e, n=name: self.load_preset(n))
            c.bind("<Button-3>", lambda e, n=name: self.delete_preset(n))
            c.pack(side="left", padx=(0, 4))

    def save_preset(self, name=None):
        name = (name or self.name_var.get()).strip()[:24]
        if not name:
            self.app.status("Type a name for the preset first", "info")
            return
        self.presets()[name] = self.sel.to_cfg()
        self.name_var.set("")
        save_config(self.app.cfg)
        self._presets()

    def load_preset(self, name):
        d = self.presets().get(name)
        if d is None:
            return
        self.sel.from_cfg(d)
        for key, v in self.min_vars.items():
            v.set(str(self.sel.mins.get(key, "")))
        self.all_chip.on = self.sel.want_all
        self.all_chip._style()
        self._sync_maps()
        self._sync_rows()
        self.app.status(f"Preset “{name}” loaded", "ok")

    def delete_preset(self, name):
        self.presets().pop(name, None)
        save_config(self.app.cfg)
        self._presets()
