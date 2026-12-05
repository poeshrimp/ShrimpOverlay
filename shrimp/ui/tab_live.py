"""Live tab: build a live search (maps, mercenary warrants, jewels) or keep one from a price check, then open it on
the trade site in live mode in your browser. The model is shrimp/livesearch.py; this file is only the controls."""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk

from .. import livesearch as LS
from ..config import log
from . import theme as T
from .fx import Button, Chip
from .widgets import ScrollFrame, card, make_entry, section_label

VIEWS = (("maps", "Maps"), ("warrants", "Warrants"), ("jewels", "Jewels"), ("saved", "Saved"))


def _lbl(parent, text="", fg=T.TEXT, size=9, bold=False, bg=None, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=bg or parent.cget("bg"),
                    font=(T.FONT, size, "bold" if bold else "normal"), **kw)


class LiveTab(tk.Frame):
    def __init__(self, app, parent, store=None):
        super().__init__(parent, bg=T.GLASS)
        self.app = app
        self.store = store if store is not None else LS.Store()
        self.view = "maps"
        bar = tk.Frame(self, bg=T.GLASS)
        bar.pack(fill="x", padx=12, pady=(10, 4))
        self.chips = {}
        for key, label in VIEWS:
            c = Chip(bar, label, key == self.view, lambda on, k=key: self.set_view(k), T.GOLD)
            c.pack(side="left", padx=(0, 4))
            self.chips[key] = c
        self.scroll = ScrollFrame(self)
        self.scroll.pack(fill="both", expand=True)
        self.on_wheel = self.scroll.on_wheel
        self.body = self.scroll.body
        foot = tk.Frame(self, bg=T.GLASS)
        foot.pack(fill="x", padx=12, pady=(2, 8))
        self.msg = _lbl(foot, "", T.MUTED, 8, anchor="w", justify="left", wraplength=560)
        self.msg.pack(fill="x")
        _lbl(foot, "Live searches run on the trade site in your browser (log in there; it keeps about "
                   f"{LS.LIVE_LIMIT} going at once). Shrimp builds and keeps them - it never buys or whispers.",
             T.DIM, 8, anchor="w", justify="left", wraplength=560).pack(fill="x")
        self._vars = {}
        self.set_view(self.view)

    # -- views ----------------------------------------------------------------------------------------------------
    def set_view(self, key):
        self.view = key
        for k, c in self.chips.items():
            if c.on != (k == key):
                c.on = k == key
                c._style()
        for w in self.body.winfo_children():
            w.destroy()
        {"maps": self._maps, "warrants": self._warrants, "jewels": self._jewels, "saved": self._saved}[key]()
        self.scroll.to_top()

    def _card(self, title):
        section_label(self.body, title).pack(fill="x", padx=12, pady=(10, 4))
        f = card(self.body)
        f.pack(fill="x", padx=10)
        inner = tk.Frame(f, bg=T.GLASS2)
        inner.pack(fill="x", padx=12, pady=8)
        return inner

    def _entry(self, parent, key, label, width=5, unit="", value=""):
        _lbl(parent, label, T.MUTED, 8).pack(side="left")
        v = self._vars.get(key) or tk.StringVar(value=value)
        self._vars[key] = v
        e = make_entry(parent, v, width=width, justify="center")
        e.pack(side="left", padx=(4, 1), ipady=2)
        self.app.bind_entry(e)
        if unit:
            _lbl(parent, unit, T.DIM, 8).pack(side="left")
        tk.Frame(parent, bg=parent.cget("bg"), width=10).pack(side="left")
        return v

    def _combo(self, parent, key, values, value, width=14):
        v = self._vars.get(key) or tk.StringVar(value=value)
        self._vars[key] = v
        cb = ttk.Combobox(parent, state="readonly", width=width, values=values, textvariable=v)
        cb.pack(side="left", padx=(4, 10))
        return v

    def _price_row(self, parent, suggest=None):
        row = tk.Frame(parent, bg=parent.cget("bg"))
        row.pack(fill="x", pady=(8, 0))
        self._entry(row, "price", "Max price", 7)
        self._combo(row, "currency", [lbl for _, lbl in LS.CURRENCIES], LS.CURRENCIES[0][1], 16)
        self._combo(row, "status", [lbl for _, lbl in LS.STATUSES], LS.STATUSES[0][1], 13)
        if suggest:
            _lbl(parent, suggest, T.DIM, 8, anchor="w").pack(fill="x", pady=(4, 0))
        return row

    def _actions(self, parent, build, kind, what):
        row = tk.Frame(parent, bg=parent.cget("bg"))
        row.pack(fill="x", pady=(10, 0))
        name = self._entry(row, f"name_{kind}", "Name", 18)
        Button(row, "Open live search ↗", lambda: self.open_new(build, kind, what(), name.get()), kind="gold",
               height=28, size=9).pack(side="right")
        Button(row, "Save", lambda: self.save_new(build, kind, what(), name.get()), kind="glass", height=28,
               size=9).pack(side="right", padx=6)

    def _currency(self):
        lbl = (self._vars.get("currency") or tk.StringVar(value="")).get()
        return next((k for k, l in LS.CURRENCIES if l == lbl), "equiv")

    def _status(self):
        lbl = (self._vars.get("status") or tk.StringVar(value="")).get()
        return next((k for k, l in LS.STATUSES if l == lbl), "online")

    def _get(self, key):
        v = self._vars.get(key)
        return v.get().strip() if v is not None else ""

    # maps ---------------------------------------------------------------------------------------------------------
    def _maps(self):
        c = self._card("Maps - tier, properties, atlas drops")
        row = tk.Frame(c, bg=T.GLASS2)
        row.pack(fill="x")
        self._entry(row, "tier_min", "Tier", 3, value="16")
        self._entry(row, "tier_max", "to", 3, value="17")
        self._combo(row, "blighted", ["any", "blighted", "uber blighted", "not blighted"], "any", 12)
        self._combo(row, "corrupted", ["corrupted or not", "corrupted", "not corrupted"], "corrupted or not", 15)
        self._combo(row, "special", [lbl for _, lbl in LS.SPECIALS], LS.SPECIALS[0][1], 17)
        row = tk.Frame(c, bg=T.GLASS2)
        row.pack(fill="x", pady=(6, 0))
        for key, label in LS.MAP_PROPS:
            self._entry(row, key, label.replace("Item ", "") + " ≥", 4, "%")
        known = self._known_stats()
        shown = [(sid, label) for sid, label in LS.MAP_DROPS if known is None or sid in known]
        for i, (sid, label) in enumerate(shown):
            if i % 2 == 0:                              # two to a row: four do not fit the window's width
                row = tk.Frame(c, bg=T.GLASS2)
                row.pack(fill="x", pady=(6, 0))
            self._entry(row, sid, label + " ≥", 4, "%")
        row = tk.Frame(c, bg=T.GLASS2)                  # a Delirium Orb's share is random (5-50% each): a range
        row.pack(fill="x", pady=(6, 0))
        self._entry(row, "deli_min", "Delirious ≥", 4, "%")
        self._entry(row, "deli_max", "≤", 4, "%")
        self._rewards = LS.reward_types(self._entries())
        if self._rewards:
            _lbl(row, "Reward type", T.MUTED, 8).pack(side="left")
            self._combo(row, "reward", ["any"] + [lbl for _, lbl in self._rewards], "any", 16)
        rx = self._card("Modifiers from the Map regex tab")
        want, avoid, want_all, props, missing = self._regex_parts()
        self._vars.setdefault("use_regex", tk.BooleanVar(value=bool(want or avoid)))
        line = tk.Frame(rx, bg=T.GLASS2)
        line.pack(fill="x")
        Chip(line, "Use them", self._vars["use_regex"].get(), lambda on: self._vars["use_regex"].set(on),
             T.EMERALD).pack(side="left")
        txt = (f"{len(want)} wanted ({'all' if want_all else 'any'}), {len(avoid)} avoided"
               if (want or avoid) else "nothing marked in the Map regex tab yet")
        if props:
            txt += "  ·  " + ", ".join(f"{k.replace('map_', '').replace('packsize', 'pack')} ≥ {v}%"
                                       for k, v in props.items())
        _lbl(line, txt, T.MUTED, 8).pack(side="left", padx=8)
        if missing:
            _lbl(rx, f"{len(missing)} not on the trade site, left out: " + "; ".join(missing[:3]), T.AMBER, 8,
                 anchor="w", justify="left", wraplength=520).pack(fill="x", pady=(4, 0))
        p = self._card("Price")
        self._price_row(p, "tip: a max under the usual price catches bulk sellers' cheap ones")
        self._actions(p, self._map_body, "maps", self._map_what)

    def _entries(self):
        eng = self.app.engine
        idx = getattr(eng, "stat_idx", None) if eng else None
        return idx.entries if idx else []

    def _known_stats(self):
        eng = self.app.engine
        idx = getattr(eng, "stat_idx", None) if eng else None
        if not idx:
            return None
        return {e["id"] for e in idx.entries}

    def _regex_parts(self):
        rt = self.app.tabs.get("regex") if hasattr(self.app, "tabs") else None
        sel = getattr(rt, "sel", None) if rt is not None else None
        eng = self.app.engine
        idx = getattr(eng, "stat_idx", None) if eng else None
        if sel is None or idx is None:
            return [], [], True, {}, []
        return LS.from_regex(sel, idx.entries)

    def _map_body(self):
        blight = {"blighted": "blighted", "uber blighted": "uber", "not blighted": "no"}.get(self._get("blighted"), "")
        corr = {"corrupted": True, "not corrupted": False}.get(self._get("corrupted"))
        props = {k: self._get(k) for k, _ in LS.MAP_PROPS}
        drops = {sid: self._get(sid) for sid, _ in LS.MAP_DROPS}
        want = avoid = ()
        want_all = True
        if self._vars.get("use_regex") is not None and self._vars["use_regex"].get():
            want, avoid, want_all, rprops, _ = self._regex_parts()
            for k, v in rprops.items():
                if not props.get(k):                      # a minimum typed here wins over the Regex tab's
                    props[k] = v
        reward = next((sid for sid, lbl in getattr(self, "_rewards", ()) if lbl == self._get("reward")), None)
        special = next((k for k, lbl in LS.SPECIALS if lbl == self._get("special")), "")
        b = LS.map_query((self._get("tier_min"), self._get("tier_max")), props, drops, want, avoid, want_all,
                         blight, corr, self._status(), (self._get("deli_min"), self._get("deli_max")), reward,
                         special)
        return LS.with_price(b, self._get("price"), self._currency())

    def _map_what(self):
        t = (self._get("tier_min"), self._get("tier_max"))
        tier = f"T{t[0]}" + (f"-{t[1]}" if t[1] and t[1] != t[0] else "") if t[0] else "maps"
        bits = [tier] + [f"{lbl.split()[-1].lower()} {self._get(k)}%+" for k, lbl in LS.MAP_PROPS if self._get(k)]
        bits += [f"{lbl.lower()} {self._get(s)}%+" for s, lbl in LS.MAP_DROPS if self._get(s)]
        lo, hi = self._get("deli_min"), self._get("deli_max")
        if lo or hi:
            bits.append(f"delirious {lo or 0}-{hi}%" if hi else f"delirious {lo}%+")
        if self._get("reward") not in ("", "any"):
            bits.append(self._get("reward").lower())
        if self._get("special") not in ("", LS.SPECIALS[0][1]):
            bits.append(self._get("special"))
        return ", ".join(bits)

    # warrants -----------------------------------------------------------------------------------------------------
    def _warrant_entries(self):
        eng = self.app.engine
        idx = getattr(eng, "item_idx", None) if eng else None
        items = getattr(idx, "db", None) or []
        out = [e for e in items if isinstance(e, dict) and e.get("disc") == "mercenary_warrant"]
        return sorted(out, key=lambda e: e.get("text", ""))

    def _warrants(self):
        c = self._card("Mercenary warrants")
        ents = self._warrant_entries()
        row = tk.Frame(c, bg=T.GLASS2)
        row.pack(fill="x")
        if not ents:
            _lbl(row, "The trade site's item list is still loading - try again in a moment.", T.MUTED, 8).pack(
                side="left")
            return
        names = [e["text"].replace("Mercenary Warrant (", "").rstrip(")") for e in ents]
        _lbl(row, "Mercenary", T.MUTED, 8).pack(side="left")
        self._combo(row, "warrant", names, self._get("warrant") or names[0], 32)
        self._warrant_map = dict(zip(names, ents))
        p = self._card("Price")
        self._price_row(p)
        self._actions(p, self._warrant_body, "warrants", lambda: "Warrant: " + self._get("warrant"))

    def _warrant_body(self):
        e = self._warrant_map.get(self._get("warrant"))
        if not e:
            raise ValueError("pick a mercenary first")
        return LS.with_price(LS.warrant_query(e, self._status()), self._get("price"), self._currency())

    # jewels -------------------------------------------------------------------------------------------------------
    def _jewels(self):
        c = self._card("Jewels")
        row = tk.Frame(c, bg=T.GLASS2)
        row.pack(fill="x")
        _lbl(row, "Kind", T.MUTED, 8).pack(side="left")
        self._combo(row, "jkind", [lbl for _, lbl in LS.JEWEL_KINDS], LS.JEWEL_KINDS[0][1], 14)
        self._combo(row, "jrarity", ["any rarity", "rare", "magic", "unique"], "any rarity", 11)
        self._jmods = getattr(self, "_jmods", [])
        m = self._card("Modifiers - type to add, e.g. 'life 7' or 'crit multi'")
        q = tk.StringVar()
        ent = make_entry(m, q)
        ent.pack(fill="x", ipady=4)
        self.app.bind_entry(ent)
        hits = tk.Frame(m, bg=T.GLASS2)
        hits.pack(fill="x", pady=2)
        picked = tk.Frame(m, bg=T.GLASS2)
        picked.pack(fill="x", pady=(4, 0))

        def redraw_picked():
            for w in picked.winfo_children():
                w.destroy()
            for i, (st, var) in enumerate(self._jmods):
                r = tk.Frame(picked, bg=T.GLASS2)
                r.pack(fill="x", pady=1)
                _lbl(r, st["text"].replace("\n", " ")[:60], T.TEXT, 8).pack(side="left")
                x = _lbl(r, "✕", T.CORAL, 9, True, cursor="hand2")
                x.pack(side="right")
                x.bind("<Button-1>", lambda e, i=i: (self._jmods.pop(i), redraw_picked()))
                e = make_entry(r, var, width=5, justify="center")
                e.pack(side="right", padx=6, ipady=1)
                self.app.bind_entry(e)
                _lbl(r, "min", T.DIM, 8).pack(side="right")

        def update(*_):
            for w in hits.winfo_children():
                w.destroy()
            eng = self.app.engine
            idx = getattr(eng, "stat_idx", None) if eng else None
            text = q.get()
            if not idx or len(text.strip()) < 2:
                return
            import re
            num = re.search(r"\d+(\.\d+)?", text)
            for st in idx.search(text, 6):
                tag = "" if st["group"] == "Explicit" else f"[{st['group'][:3]}] "
                h = _lbl(hits, "+ " + tag + st["text"].replace("\n", " ")[:64], T.CYAN, 8, cursor="hand2")
                h.pack(anchor="w", pady=1)
                h.bind("<Button-1>", lambda e, st=st: (self._jmods.append(
                    (st, tk.StringVar(value=num.group(0) if num else ""))), q.set(""), redraw_picked()))
        q.trace_add("write", update)
        redraw_picked()
        p = self._card("Price")
        self._price_row(p)
        self._actions(p, self._jewel_body, "jewels", self._jewel_what)

    def _jewel_body(self):
        kind = next((k for k, l in LS.JEWEL_KINDS if l == self._get("jkind")), "jewel")
        rar = self._get("jrarity")
        mins = {st["id"]: var.get() for st, var in self._jmods}
        b = LS.jewel_query(kind, mins, "" if rar == "any rarity" else rar, self._status())
        return LS.with_price(b, self._get("price"), self._currency())

    def _jewel_what(self):
        n = len(self._jmods)
        return f"{self._get('jkind')}, {n} modifier{'s' if n != 1 else ''}"

    # saved --------------------------------------------------------------------------------------------------------
    def _saved(self):
        c = self._card(f"Saved live searches ({len(self.store.items)})")
        if not self.store.items:
            _lbl(c, "Nothing saved yet. Build one in Maps / Warrants / Jewels, or press \"Live\" on a price check.",
                 T.MUTED, 8, anchor="w", justify="left", wraplength=520).pack(fill="x")
            return
        for e in self.store.items:
            r = tk.Frame(c, bg=T.GLASS2)
            r.pack(fill="x", pady=2)
            _lbl(r, e["name"], T.TEXT, 9, True).pack(side="left")
            _lbl(r, e["kind"], T.DIM, 7).pack(side="left", padx=6)
            x = _lbl(r, "✕", T.CORAL, 9, True, cursor="hand2")
            x.pack(side="right", padx=(6, 0))
            x.bind("<Button-1>", lambda ev, eid=e["id"]: (self.store.remove(eid), self.set_view("saved")))
            Button(r, "Open ↗", lambda eid=e["id"]: self.open_saved(eid), kind="glass", height=24, size=8,
                   color=T.CYAN).pack(side="right")
            _lbl(c, LS.summary(e), T.MUTED, 8, anchor="w").pack(fill="x", padx=(2, 0))

    # -- actions --------------------------------------------------------------------------------------------------
    def _league(self):
        eng = self.app.engine
        return getattr(eng, "league", None) or "Standard"

    def save_new(self, build, kind, what, name):
        try:
            body = build()
        except Exception as exc:
            self.say(str(exc), T.CORAL)
            return None
        e = self.store.add(kind, name or what or kind.title(), body, what, self._league())
        self.say(f"Saved \"{e['name']}\" - it is in Saved.", T.EMERALD)
        return e

    def open_new(self, build, kind, what, name):
        e = self.save_new(build, kind, what, name)
        if e:
            self.open_saved(e["id"])

    def add_from_price_check(self, name, body, what, max_chaos):
        """The Price tab's "Live" button: keep that exact search with a maximum price, and open it."""
        b = LS.with_price(LS.from_price_check(body), max_chaos, "equiv")
        e = self.store.add("item", name, b, what, self._league())
        self.open_saved(e["id"])
        return e

    def open_saved(self, eid, run=None):
        e = self.store.get(eid)
        if not e:
            return
        league = e.get("league") or self._league()
        self.say(f"Opening \"{e['name']}\" on the trade site...", T.MUTED)

        def work():
            try:
                url = LS.open_live(league, e["body"])
                self.store.touch(eid)
                self.app.post(self.say, f"Opened \"{e['name']}\" live in your browser.", T.EMERALD)
                log.info("live search opened: %s", url)
            except Exception as exc:
                self.app.post(self.say, f"Could not open it: {exc}", T.CORAL)
        (run or (lambda f: threading.Thread(target=f, daemon=True, name="live").start()))(work)

    def say(self, text, color=T.MUTED):
        self.msg.configure(text=text, fg=color)
