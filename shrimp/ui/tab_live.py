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
        Button(row, "Live search ↗", lambda: self.open_new(build, kind, what(), name.get()), kind="gold",
               height=28, size=9).pack(side="right")
        Button(row, "Search ↗", lambda: self.open_once(build), kind="glass", height=28, size=9,
               color=T.CYAN).pack(side="right", padx=6)
        Button(row, "Save", lambda: self.save_new(build, kind, what(), name.get()), kind="glass", height=28,
               size=9).pack(side="right")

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
            self._entry(row, key, {"Atlas Drops": "Atlas drops"}.get(label, label.replace("Item ", "")) + " ≥", 4, "%")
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
        rx = self._card("From the Map regex tab")
        want, avoid, want_all, props, missing = self._regex_parts()
        mp = self._regex_maps()
        has_maps = bool(mp and (mp["tier"] or mp["blighted"] or mp["special"] or mp["notes"]))
        self._vars.setdefault("use_regex", tk.BooleanVar(value=bool(want or avoid or has_maps)))
        line = tk.Frame(rx, bg=T.GLASS2)
        line.pack(fill="x")
        Chip(line, "Use them", self._vars["use_regex"].get(), lambda on: self._vars["use_regex"].set(on),
             T.EMERALD).pack(side="left")
        txt = (f"{len(want)} wanted ({'all' if want_all else 'any'}), {len(avoid)} avoided"
               if (want or avoid) else "no modifiers marked" if has_maps else "nothing marked in the Map regex tab yet")
        if mp and mp["tier"]:
            lo, hi = mp["tier"]
            txt += f"  ·  T{lo}" + (f"-{hi}" if hi != lo else "") + " (instead of the tier boxes)"
        if mp and (mp["blighted"] or mp["special"]):
            txt += "  ·  " + {"blighted": "Blighted", "uber": "Blight-ravaged"}.get(mp["blighted"], "")                 + ("Nightmare" if mp["special"] else "")
        if props:
            txt += "  ·  " + ", ".join(f"{k.replace('map_', '').replace('packsize', 'pack')} ≥ {v}%"
                                       for k, v in props.items())
        _lbl(line, txt, T.MUTED, 8).pack(side="left", padx=8)
        if missing:
            _lbl(rx, f"{len(missing)} not on the trade site, left out: " + "; ".join(missing[:3]), T.AMBER, 8,
                 anchor="w", justify="left", wraplength=520).pack(fill="x", pady=(4, 0))
        if mp and mp["notes"]:
            _lbl(rx, "; ".join(mp["notes"]), T.AMBER, 8, anchor="w", justify="left", wraplength=520).pack(
                fill="x", pady=(4, 0))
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

    def _regex_maps(self):
        rt = self.app.tabs.get("regex") if hasattr(self.app, "tabs") else None
        sel = getattr(rt, "sel", None) if rt is not None else None
        return LS.maps_from_regex(sel) if sel is not None else None

    def _use_regex(self):
        return self._vars.get("use_regex") is not None and self._vars["use_regex"].get()

    def _map_body(self):
        blight = {"blighted": "blighted", "uber blighted": "uber", "not blighted": "no"}.get(self._get("blighted"), "")
        corr = {"corrupted": True, "not corrupted": False}.get(self._get("corrupted"))
        props = {k: self._get(k) for k, _ in LS.MAP_PROPS}
        drops = {sid: self._get(sid) for sid, _ in LS.MAP_DROPS}
        want = avoid = ()
        want_all = True
        tier = (self._get("tier_min"), self._get("tier_max"))
        special = next((k for k, lbl in LS.SPECIALS if lbl == self._get("special")), "")
        if self._use_regex():
            want, avoid, want_all, rprops, _ = self._regex_parts()
            for k, v in rprops.items():
                if not props.get(k):                      # a minimum typed here wins over the Regex tab's
                    props[k] = v
            mp = self._regex_maps() or {}
            tier = mp.get("tier") or tier                 # the tier icons picked there, when any
            blight = mp.get("blighted") or blight
            special = mp.get("special") or special
        reward = next((sid for sid, lbl in self.__dict__.get("_rewards", ()) if lbl == self._get("reward")), None)
        b = LS.map_query(tier, props, drops, want, avoid, want_all,
                         blight, corr, self._status(), (self._get("deli_min"), self._get("deli_max")), reward,
                         special)
        return LS.with_price(b, self._get("price"), self._currency())

    def _map_what(self):
        t = (self._get("tier_min"), self._get("tier_max"))
        mp = self._regex_maps() if self._use_regex() else None
        if mp and mp["tier"]:
            t = mp["tier"]
        tier = f"T{t[0]}" + (f"-{t[1]}" if t[1] and t[1] != t[0] else "") if t[0] else "maps"
        bits = [tier] + [f"{lbl.split()[-1].lower()} {self._get(k)}%+" for k, lbl in LS.MAP_PROPS if self._get(k)]
        bits += [f"{lbl.lower()} {self._get(s)}%+" for s, lbl in LS.MAP_DROPS if self._get(s)]
        lo, hi = self._get("deli_min"), self._get("deli_max")
        if lo or hi:
            bits.append(f"delirious {lo or 0}-{hi}%" if hi else f"delirious {lo}%+")
        if self._get("reward") not in ("", "any"):
            bits.append(self._get("reward").lower())
        if mp and (mp["blighted"] or mp["special"]):
            bits.append({"blighted": "blighted", "uber": "blight-ravaged"}.get(mp["blighted"]) or "Nightmare Map")
        elif self._get("special") not in ("", LS.SPECIALS[0][1]):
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
        v = self._combo(row, "warrant", names, self._get("warrant") or names[0], 32)
        self._warrant_map = dict(zip(names, ents))
        self._wsel = self.__dict__.get("_wsel", {})                 # stat id -> text, the skills / supports it must have
        if self.__dict__.get("_wsel_for", None) != v.get():
            self._wsel, self._wsel_for = {}, v.get()
        m = self._card("Skills and supports - click to require them")
        self._wbox = tk.Frame(m, bg=T.GLASS2)
        self._wbox.pack(fill="x")
        v.trace_add("write", lambda *a: self._warrant_changed())
        self._draw_warrant_mods()
        p = self._card("Price")
        self._price_row(p)
        self._actions(p, self._warrant_body, "warrants", self._warrant_what)

    def _warrant_changed(self):
        if self.__dict__.get("_wsel_for", None) != self._get("warrant"):
            self._wsel, self._wsel_for = {}, self._get("warrant")
            if self.view == "warrants" and self.__dict__.get("_wbox", None) is not None:
                self._draw_warrant_mods()

    def _scans(self):
        if self.__dict__.get("_scan_cache", None) is None:
            self._scan_cache = LS.ScanCache()
        return self._scan_cache

    def _draw_warrant_mods(self):
        box = self._wbox
        for w in box.winfo_children():
            w.destroy()
        e = self._warrant_map.get(self._get("warrant"))
        scan = self._scans().get(self._league(), e["type"]) if e else None
        top = tk.Frame(box, bg=T.GLASS2)
        top.pack(fill="x")
        Button(top, "Scan market ★", self.scan_warrant, kind="glass", height=24, size=8, color=T.GOLD).pack(
            side="left")
        if scan:
            txt = (f"★ = more common on its dearest instant-buyout warrants (up to {LS.SCAN_CAP_DIV} div) than on the "
                   f"cheapest - asking prices, {scan['n_dear']} + {scan['n_cheap']} listings")
        else:
            txt = "Scan reads this mercenary's cheapest and dearest instant-buyout warrants (a few requests) and stars " \
                  "the skills and supports the dear ones have more often."
        _lbl(top, txt, T.DIM, 8, anchor="w", justify="left", wraplength=430).pack(side="left", padx=8, fill="x")
        mods = scan["mods"] if scan else []
        for kind, title in (("skill", "Skills"), ("support", "Supports")):
            rows = [r for r in mods if r["kind"] == kind]
            if not rows:
                continue
            _lbl(box, title, T.MUTED, 8, True, anchor="w").pack(fill="x", pady=(6, 1))
            flow = tk.Frame(box, bg=T.GLASS2)
            flow.pack(fill="x")
            line, used = None, 99
            for r in rows[:40]:
                label = ("★" * r["stars"] + " " if r["stars"] else "") + r["text"]
                if used + len(label) > 70:
                    line, used = tk.Frame(flow, bg=T.GLASS2), 0
                    line.pack(fill="x", anchor="w")
                used += len(label) + 4
                self._mod_chip(line, r["id"], label, r["text"], r["stars"])
        picked_extra = [(sid, t) for sid, t in self._wsel.items() if sid not in {r["id"] for r in mods}]
        if picked_extra:
            line = tk.Frame(box, bg=T.GLASS2)
            line.pack(fill="x", pady=(4, 0))
            for sid, t in picked_extra:
                self._mod_chip(line, sid, t, t, 0)
        # any mercenary skill / support by name (before a scan, or one the scan did not see)
        find = tk.Frame(box, bg=T.GLASS2)
        find.pack(fill="x", pady=(8, 0))
        _lbl(find, "Find", T.MUTED, 8).pack(side="left")
        q = tk.StringVar()
        ent = make_entry(find, q, width=24)
        ent.pack(side="left", padx=6, ipady=2)
        self.app.bind_entry(ent)
        hits = tk.Frame(box, bg=T.GLASS2)
        hits.pack(fill="x")

        def update(*_):
            for w in hits.winfo_children():
                w.destroy()
            words = q.get().lower().split()
            if not words:
                return
            n = 0
            for st in self._entries():
                if st.get("group") == "Mercenary" and all(w in st["text"].lower() for w in words):
                    h = _lbl(hits, "+ " + st["text"], T.CYAN, 8, cursor="hand2", anchor="w")
                    h.pack(fill="x")
                    h.bind("<Button-1>", lambda ev, st=st: self._toggle_mod(st["id"], st["text"]))
                    n += 1
                    if n >= 8:
                        break
        q.trace_add("write", update)

    def _mod_chip(self, parent, sid, label, text, stars):
        on = sid in self._wsel
        col = T.GOLD if stars >= 2 else T.TEXT if stars else T.MUTED
        w = tk.Label(parent, text=("✓ " if on else "") + label, fg=T.GOLD if on else col,
                     bg=T.GLASS3 if on else T.GLASS2, relief="solid" if on else "flat", bd=1 if on else 0,
                     font=(T.FONT, 8, "bold" if on or stars >= 2 else "normal"), padx=6, pady=1, cursor="hand2")
        w.pack(side="left", padx=(0, 4), pady=2)
        w.bind("<Button-1>", lambda ev: self._toggle_mod(sid, text))
        return w

    def _toggle_mod(self, sid, text):
        if sid in self._wsel:
            self._wsel.pop(sid)
        else:
            self._wsel[sid] = text
        self._draw_warrant_mods()

    def scan_warrant(self, run=None):
        e = self._warrant_map.get(self._get("warrant"))
        if not e:
            return
        league, name = self._league(), self._get("warrant")
        self.say(f"Scanning {name} warrants on the trade site...", T.MUTED)

        def work():
            try:
                scan = LS.scan_warrant(league, e)
                self._scans().put(league, e["type"], scan)
                self.app.post(self._scan_done, name, scan)
            except Exception as exc:
                self.app.post(self.say, f"Scan failed: {exc}", T.CORAL)
        (run or (lambda f: threading.Thread(target=f, daemon=True, name="scan").start()))(work)

    def _scan_done(self, name, scan):
        n = sum(1 for r in scan["mods"] if r["stars"])
        self.say(f"{name}: {n} skills / supports starred from {scan['n_dear'] + scan['n_cheap']} listings.",
                 T.EMERALD)
        if self.view == "warrants" and self._get("warrant") == name:
            self._draw_warrant_mods()

    def _warrant_body(self):
        e = self._warrant_map.get(self._get("warrant"))
        if not e:
            raise ValueError("pick a mercenary first")
        b = LS.warrant_query(e, self._status(), sorted(self._wsel))
        return LS.with_price(b, self._get("price"), self._currency())

    def _warrant_what(self):
        bits = ["Warrant: " + self._get("warrant")] + list(self._wsel.values())[:4]
        return ", ".join(bits)

    # jewels -------------------------------------------------------------------------------------------------------
    def _jewels(self):
        c = self._card("Jewels")
        row = tk.Frame(c, bg=T.GLASS2)
        row.pack(fill="x")
        _lbl(row, "Kind", T.MUTED, 8).pack(side="left")
        kv = self._combo(row, "jkind", [lbl for _, lbl in LS.JEWEL_KINDS], LS.JEWEL_KINDS[0][1], 14)
        self._combo(row, "jrarity", ["any rarity", "rare", "magic", "unique"], "any rarity", 11)
        self._jmods = self.__dict__.get("_jmods", [])
        m = self._card("Modifiers - click to add, filter by typing")
        picked = tk.Frame(m, bg=T.GLASS2)
        picked.pack(fill="x")
        q = tk.StringVar()
        find = tk.Frame(m, bg=T.GLASS2)
        find.pack(fill="x", pady=(6, 2))
        _lbl(find, "Filter", T.MUTED, 8).pack(side="left")
        ent = make_entry(find, q, width=30)
        ent.pack(side="left", padx=6, ipady=2)
        self.app.bind_entry(ent)
        count = _lbl(find, "", T.DIM, 8)
        count.pack(side="left")
        lst = tk.Frame(m, bg=T.GLASS2)
        lst.pack(fill="x")

        def redraw_picked():
            for w in picked.winfo_children():
                w.destroy()
            if not self._jmods:
                _lbl(picked, "Nothing picked: any jewel of this kind.", T.DIM, 8, anchor="w").pack(fill="x")
            for i, (st, var) in enumerate(self._jmods):
                r = tk.Frame(picked, bg=T.GLASS2)
                r.pack(fill="x", pady=1)
                _lbl(r, "✓ " + st["text"].replace("\n", " ")[:64], T.GOLD, 8, True).pack(side="left")
                x = _lbl(r, "✕", T.CORAL, 9, True, cursor="hand2")
                x.pack(side="right")
                x.bind("<Button-1>", lambda e, i=i: (self._jmods.pop(i), redraw_picked(), update()))
                e = make_entry(r, var, width=5, justify="center")
                e.pack(side="right", padx=6, ipady=1)
                self.app.bind_entry(e)
                _lbl(r, "min", T.DIM, 8).pack(side="right")

        def add(st):
            if all(st["id"] != p_["id"] for p_, _ in self._jmods):
                self._jmods.append((st, tk.StringVar(value="")))
            redraw_picked()
            update()

        def update(*_):
            for w in lst.winfo_children():
                w.destroy()
            kind = next((k for k, l in LS.JEWEL_KINDS if l == kv.get()), "jewel")
            words = q.get().lower().split()
            have = {p_["id"] for p_, _ in self._jmods}
            mods = [md for md in LS.jewel_mods(kind) if md["id"] not in have
                    and all(w in md["text"].lower() for w in words)]
            if not mods and words:                          # anything else the trade site lists (implicits ...)
                idx = getattr(self.app.engine, "stat_idx", None) if self.app.engine else None
                mods = [dict(st, affix=st["group"].lower()) for st in (idx.search(q.get(), 8) if idx else [])]
            count.configure(text=f"{len(mods)} modifiers" + (" - first 60 shown" if len(mods) > 60 else ""))
            for md in mods[:60]:
                r = _lbl(lst, "+ " + md["text"].replace("\n", " ")[:76], T.TEXT, 8, cursor="hand2", anchor="w")
                r.pack(fill="x", pady=0)
                r.bind("<Button-1>", lambda e, md=md: add(md))
                r.bind("<Enter>", lambda e, w=r: w.configure(fg=T.GOLD))
                r.bind("<Leave>", lambda e, w=r: w.configure(fg=T.TEXT))
        q.trace_add("write", update)
        kv.trace_add("write", update)
        redraw_picked()
        update()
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
            Button(r, "Live ↗", lambda eid=e["id"]: self.open_saved(eid), kind="glass", height=24, size=8,
                   color=T.GOLD).pack(side="right")
            Button(r, "Search ↗", lambda eid=e["id"]: self.open_saved(eid, live=False), kind="glass", height=24,
                   size=8, color=T.CYAN).pack(side="right", padx=4)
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

    def open_once(self, build, run=None):
        """The plain "Search" button: open the search on the trade site now (not live, not saved)."""
        try:
            body = build()
        except Exception as exc:
            self.say(str(exc), T.CORAL)
            return
        self.open_body(body, "the search", run=run)

    def open_body(self, body, what, live=False, run=None, league=None):
        league = league or self._league()
        self.say(f"Opening {what} on the trade site...", T.MUTED)

        def work():
            try:
                url = LS.open_live(league, body, live=live)
                self.app.post(self.say, f"Opened {what} in your browser.", T.EMERALD)
                log.info("trade search opened: %s", url)
            except Exception as exc:
                self.app.post(self.say, f"Could not open it: {exc}", T.CORAL)
        (run or (lambda f: threading.Thread(target=f, daemon=True, name="search").start()))(work)

    def open_saved(self, eid, run=None, live=True):
        e = self.store.get(eid)
        if not e:
            return
        league = e.get("league") or self._league()
        self.say(f"Opening \"{e['name']}\" on the trade site...", T.MUTED)

        def work():
            try:
                url = LS.open_live(league, e["body"], live=live)
                self.store.touch(eid)
                self.app.post(self.say, f"Opened \"{e['name']}\" {'live ' if live else ''}in your browser.",
                              T.EMERALD)
                log.info("live search opened: %s", url)
            except Exception as exc:
                self.app.post(self.say, f"Could not open it: {exc}", T.CORAL)
        (run or (lambda f: threading.Thread(target=f, daemon=True, name="live").start()))(work)

    def say(self, text, color=T.MUTED):
        self.msg.configure(text=text, fg=color)
