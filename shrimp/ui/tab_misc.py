"""History tab (with a detail panel for every past check) and Settings tab."""
from __future__ import annotations

import os
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import ttk

from .. import clipboard, sales, trade, updater as upd, winutil
from ..config import GITHUB_REPO, RING, TMP, VERSION, save_config
from . import theme as T
from .fx import Button, Chip, Switch
from .widgets import (Money, RowTable, ScrollFrame, TrendGraph, card, keycap_row, make_entry, money_text,
                      section_label, shown)


def _lbl(parent, text="", fg=T.TEXT, size=9, bold=False, bg=None, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=bg or parent.cget("bg"),
                    font=(T.FONT, size, "bold" if bold else "normal"), **kw)


def _age(ts):
    s = max(0, time.time() - ts)
    if s < 90:
        return "now"
    if s < 3600:
        return f"{int(s // 60)}m"
    if s < 86400:
        return f"{int(s // 3600)}h"
    return f"{int(s // 86400)}d"


class HistoryTab(tk.Frame):
    """Past price checks. Selecting one shows the item again - name in its rarity colour, its modifiers, what it was
    worth and the cheapest listings seen - and can re-price it or open its trade search."""
    DETAIL_H = 380

    def __init__(self, app, parent):
        super().__init__(parent, bg=T.GLASS)
        self.app = app
        self.cur = None
        self.view = "checks"
        bar = tk.Frame(self, bg=T.GLASS)
        bar.pack(fill="x", padx=10, pady=(10, 0))
        self.view_chips = {}
        for k, label in (("checks", "Price checks"), ("trades", "Your trades")):
            c = Chip(bar, label, k == self.view, lambda on, k=k: self.set_view(k), T.GOLD)
            c.pack(side="left", padx=(0, 4))
            self.view_chips[k] = c
        self.trades_view = None
        cols = [dict(key="when", title="WHEN", w=46, muted=True),
                dict(key="name", title="ITEM", w=250, kind="item", color_key="rcol"),
                dict(key="price", title="PRICE", w=100, kind="money"),
                dict(key="series", title="TREND", w=92, kind="spark")]
        self.table = RowTable(self, cols, row_h=32, on_select=self._pick, on_double=self._open, height=210,
                              icons=app.icons)
        self.table.pack(fill="x", padx=10, pady=(10, 4))
        self.detail = ScrollFrame(self)
        self.detail.pack(fill="both", expand=True, padx=10, pady=(2, 8))
        self.on_wheel = None
        self._empty_detail("Select a past check to see the item again.")

    def on_show(self):
        self.data_updated()

    def set_view(self, v):
        self.view = v
        for k, c in self.view_chips.items():
            if c.on != (k == v):
                c.on = k == v
                c._style()
        if v == "trades":
            self.table.pack_forget()
            self.detail.pack_forget()
            if self.trades_view is None:
                self.trades_view = TradesView(self.app, self)
            self.trades_view.pack(fill="both", expand=True)
            self.on_wheel = None
        else:
            if self.trades_view is not None:
                self.trades_view.pack_forget()
            self.table.pack(fill="x", padx=10, pady=(10, 4))
            self.detail.pack(fill="both", expand=True, padx=10, pady=(2, 8))
        self.data_updated()

    def data_updated(self):
        eng = self.app.engine
        if not eng:
            return
        if self.view == "trades":
            if self.trades_view is not None:
                self.trades_view.refresh()
            return
        div = eng.ninja.chaos_per_div()
        ci, di = eng.currency_icon("chaos"), eng.currency_icon("divine")
        fallback = eng.card_icon()
        rows = []
        for h in eng.history:
            money = None
            if h.get("chaos"):
                c = h["chaos"]
                money = (T.fmt_amount(c / div, True), di) if (div and c >= div * 0.9) else (T.fmt_amount(c), ci)
            rar = h.get("rarity")
            is_card = (rar or "").lower() in ("card", "divination card") or h.get("category") == "cards"
            col = T.rarity_color(rar, h.get("category"))
            rows.append({"_id": h["ts"], "when": time.strftime("%H:%M", time.localtime(h["ts"])),
                         "name": h.get("name") or "?", "icon": h.get("icon"), "rcol": col, "icon_tint": col,
                         "icon_fallback": fallback if is_card else None, "price": money,
                         "series": h.get("series"), "_h": h})
        self.table.set_rows(rows, keep_selection=True)

    # -- detail panel -------------------------------------------------------------------------------
    def _clear_detail(self):
        for w in self.detail.body.winfo_children():
            w.destroy()
        self.detail.to_top()

    def _empty_detail(self, text):
        self._clear_detail()
        _lbl(self.detail.body, text, T.DIM, 9).pack(pady=40)

    def _pick(self, i, row):
        self.cur = row["_h"]
        self._show_detail(self.cur)

    def _show_detail(self, h):
        eng = self.app.engine
        d = h.get("detail") or {}
        self._clear_detail()
        body = self.detail.body
        rar = d.get("rarity") or h.get("rarity")
        cat = d.get("category") or h.get("category")
        col = T.rarity_color(rar, cat)
        c = card(body, accent=col)
        c.pack(fill="x", pady=(0, 6))
        inner = tk.Frame(c, bg=T.GLASS2)
        inner.pack(side="left", fill="both", expand=True)
        top = tk.Frame(inner, bg=T.GLASS2)
        top.pack(fill="x", padx=12, pady=(10, 0))
        # picture
        icons = self.app.icons
        ph = None
        is_card = (rar or "").lower() in ("card", "divination card") or cat == "cards"
        if d.get("art_url"):
            ph = icons.photo(d["art_url"], (T.px(60), T.px(84)), on_ready=lambda: self._refresh(h))
        if ph is None and h.get("icon"):
            ph = icons.photo(h["icon"], T.px(52), on_ready=lambda: self._refresh(h))
        if ph is None and is_card and eng:
            ph = icons.photo(eng.card_icon(), T.px(52), on_ready=lambda: self._refresh(h))
        if ph is not None:
            self._ph = ph
            tk.Label(top, image=ph, bg=T.GLASS2, bd=0).pack(side="left", padx=(0, 12))
        mid = tk.Frame(top, bg=T.GLASS2)
        mid.pack(side="left", fill="x", expand=True)
        name = _lbl(mid, d.get("name") or h.get("name") or "?", col, 14, True, T.GLASS2, anchor="w", justify="left",
                    wraplength=290)
        name.configure(font=(T.DISPLAY, 15, "bold"))
        name.pack(anchor="w")
        if d.get("base_line"):
            _lbl(mid, d["base_line"], T.MUTED, 9, False, T.GLASS2, anchor="w").pack(anchor="w")
        meta = [x for x in (f"{time.strftime('%d %b %H:%M', time.localtime(h['ts']))}",
                            d.get("league")) if x]
        _lbl(mid, "  \u00b7  ".join(meta), T.DIM, 8, False, T.GLASS2, anchor="w").pack(anchor="w")
        right = tk.Frame(top, bg=T.GLASS2)
        right.pack(side="right", anchor="n")
        if h.get("chaos") and eng:
            div = eng.ninja.chaos_per_div()
            ci, di = eng.currency_icon("chaos"), eng.currency_icon("divine")
            m = Money(right, icons, bg=T.GLASS2, size=14)
            if div and h["chaos"] >= div * 0.9:
                m.set([("\u2248 " + T.fmt_amount(h["chaos"] / div, True), di)])
            else:
                m.set([("\u2248 " + T.fmt_amount(h["chaos"]), ci)])
            m.pack(anchor="e")
            sub = []
            if d.get("floor") is not None:
                sub.append(f"floor {money_text(self.app, d['floor'])}")
            if d.get("total") is not None:
                sub.append(f"{d['total']} listed")
            if sub:
                _lbl(right, "  \u00b7  ".join(sub), T.MUTED, 8, False, T.GLASS2).pack(anchor="e")
        else:
            _lbl(right, "no price", T.DIM, 9, False, T.GLASS2).pack(anchor="e")
        # properties + flags
        if d.get("props"):
            pr = tk.Frame(inner, bg=T.GLASS2)
            pr.pack(fill="x", padx=12, pady=(8, 0))
            for k, v in d["props"][:8]:
                f = tk.Frame(pr, bg=T.GLASS2)
                f.pack(side="left", padx=(0, 12))
                _lbl(f, k + " ", T.DIM, 8, False, T.GLASS2).pack(side="left")
                _lbl(f, v, T.TEXT, 8, True, T.GLASS2).pack(side="left")
        if d.get("flags"):
            fr = tk.Frame(inner, bg=T.GLASS2)
            fr.pack(fill="x", padx=12)
            for flag in d["flags"]:
                _lbl(fr, flag.upper(), T.FLAG_COLORS.get(flag, T.VIOLET), 7, True, T.GLASS2).pack(
                    side="left", padx=(0, 8), pady=(4, 0))
        # buttons
        bar = tk.Frame(inner, bg=T.GLASS2)
        bar.pack(fill="x", padx=12, pady=(10, 12))
        raw = d.get("raw")
        recheck = Button(bar, "Re-check price", lambda: self._recheck(raw), kind="gold", height=26, size=8, width=108)
        recheck.pack(side="left")
        if not raw:
            recheck.configure(state="disabled")
        if h.get("url"):
            Button(bar, "Trade site \u2197", lambda: webbrowser.open(h["url"]), kind="glass", height=26, size=8,
                   color=T.CYAN).pack(side="left", padx=6)
        if raw:
            Button(bar, "Copy item text", lambda: self._copy_text(raw), kind="glass", height=26, size=8).pack(
                side="left")
        # modifiers
        mods = d.get("mods") or []
        if mods:
            section_label(body, "Modifiers").pack(fill="x", pady=(6, 3))
            for m in mods:
                kind = m.get("kind", "explicit")
                row = tk.Frame(body, bg=T.GLASS)
                row.pack(fill="x", pady=1)
                tag = "" if kind == "explicit" else kind
                tier = f"T{m['tier']} " if m.get("tier") else ""
                _lbl(row, tier + tag, T.DIM, 7, True, T.GLASS, width=9, anchor="w").pack(side="left", padx=(4, 4))
                _lbl(row, m["text"], T.MOD_COLORS.get(kind, T.TEXT), 9, False, T.GLASS, anchor="w", justify="left",
                     wraplength=440).pack(side="left", fill="x", expand=True)
        elif d:
            _lbl(body, "No modifiers were recorded for this item.", T.DIM, 8).pack(anchor="w", pady=(6, 0))
        # listings
        lst = d.get("listings") or []
        if lst and eng:
            section_label(body, "Cheapest listings seen").pack(fill="x", pady=(10, 3))
            for l in lst:
                row = card(body)
                row.pack(fill="x", pady=1)
                icon = eng.currency_icon(l.get("currency", "chaos"))
                mm = Money(row, icons, bg=T.GLASS2, size=9)
                mm.set([(f"{l.get('amount', 0):g}" + ("" if icon else f" {l.get('currency', '')}"), icon, T.GOLD, 9)])
                mm.pack(side="left", padx=(10, 0), pady=3)
                _lbl(row, (l.get("account") or "")[:26], T.MUTED, 8, False, T.GLASS2).pack(side="left", padx=8)
        if not d:
            _lbl(body, "Item details were not stored for this older check - new checks keep them.", T.DIM, 8,
                 wraplength=440, justify="left").pack(anchor="w", pady=(6, 0))
        # price history graph
        section_label(body, "Price trend").pack(fill="x", pady=(10, 3))
        gw = card(body)
        gw.pack(fill="x", pady=(0, 8))
        self.graph = TrendGraph(gw, self.app.anim, width=440, height=130)
        self.graph.pack(fill="x", padx=2, pady=2)
        if h.get("series") and len(h["series"]) >= 2:
            kind = h.get("kind", "spread")
            self.graph.set_data(h["series"], ("7 days ago", "now") if kind == "trend" else ("cheapest", "dearest"),
                                title=h.get("name", ""), kind=kind)
        else:
            self.graph.clear("No graph stored for this check")

    def _refresh(self, h):
        if self.cur is h and shown(self):
            self._show_detail(h)

    def _recheck(self, raw):
        if not raw or not self.app.engine:
            return
        self.app.show_tab("price")
        self.app.engine.recheck(raw)

    def _copy_text(self, raw):
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append(raw)
        self.app.status("Item text copied", "ok")

    def _open(self, i, row):
        if row["_h"].get("url"):
            webbrowser.open(row["_h"]["url"])


MACRO_SLOTS = 8


class TradesView(tk.Frame):
    """Your trades from the chat log: sold / bought, the whisper's price, totals at today's rates."""
    DAYS = ((1, "Today"), (7, "7 days"), (30, "30 days"), (None, "All"))

    def __init__(self, app, parent):
        super().__init__(parent, bg=T.GLASS)
        self.app = app
        self.days = 7
        bar = tk.Frame(self, bg=T.GLASS)
        bar.pack(fill="x", padx=10, pady=(8, 2))
        self.day_chips = {}
        for d, label in self.DAYS:
            c = Chip(bar, label, d == self.days, lambda on, d=d: self.set_days(d), T.CYAN, height=20)
            c.pack(side="left", padx=(0, 4))
            self.day_chips[d] = c
        self.summary = _lbl(self, "", T.TEXT, 10, bold=True, anchor="w", justify="left")
        self.summary.pack(fill="x", padx=12, pady=(6, 2))
        cols = [dict(key="when", title="WHEN", w=78, muted=True),
                dict(key="way", title="", w=50, color_key="wcol"),
                dict(key="name", title="ITEM", w=260),
                dict(key="price", title="PRICE", w=100, kind="money")]
        self.table = RowTable(self, cols, row_h=28, height=300, icons=app.icons)
        self.table.pack(fill="both", expand=True, padx=10, pady=(4, 2))
        self.note = _lbl(self, "", T.DIM, 8, anchor="w", justify="left", wraplength=600)
        self.note.pack(fill="x", padx=12, pady=(2, 8))

    def set_days(self, d):
        self.days = d
        for k, c in self.day_chips.items():
            if c.on != (k == d):
                c.on = k == d
                c._style()
        self.refresh()

    def refresh(self):
        eng = self.app.engine
        db = eng.search_db() if eng else None
        recs = db.trades(eng.ninja.league or None, self.days) if db else []
        rates = eng.ninja.rates if eng else {}
        lookup = eng.ninja.lookup if eng else None
        to_chaos = lambda a, c: sales.chaos_of(a, c, rates, lookup)
        rows = []
        for r in recs:
            amount = r["amount"]
            price = None
            if amount:
                icon = None
                try:
                    icon = eng.currency_icon(r["currency"].lower()) or eng.ninja.icon_for(r["currency"])
                except Exception:
                    pass
                price = (f"{amount:g}", icon) if icon else (f"{amount:g} {r['currency']}", None)
            item = r["item"] if not r.get("count") else f"{r['count']:g} × {r['item']}"
            rows.append({"_id": (r["t"], r["way"], r["item"]),
                         "when": time.strftime("%d %b %H:%M", time.localtime(r["t"])),
                         "way": ("sold" if r["way"] == "sold" else "bought") + (" ?" if r["unsure"] else ""),
                         "wcol": T.EMERALD if r["way"] == "sold" else T.CYAN, "name": item, "price": price})
        self.table.set_rows(rows)
        s = sales.summary(recs, to_chaos)
        if not recs:
            self.summary.config(text="No trades in this period")
        else:
            self.summary.config(text=f"Sold {s['sold']} for {money_text(self.app, s['sold_chaos'])}   ·   "
                                     f"bought {s['bought']} for {money_text(self.app, s['bought_chaos'])}"
                                     + (f"   ·   {s['unpriced']} without a known price" if s["unpriced"] else ""))
        on = self.app.cfg.get("trade_companion", False)
        self.note.config(text=("From your chat log (Client.txt): a sale is a buyer's trade whisper, the buyer in your "
                               "area and an accepted trade; a purchase is your whisper and an accepted trade soon after. "
                               "Prices are the whispers' asking prices in today's chaos, not proof of payment; "
                               "'?' = more than one whisper fitted. Only whisper trades are here: instant buyouts "
                               "from your merchant tabs never reach the chat log."
                               + ("" if on else "  Turn the trade companion on in Settings to record trades.")))


def scale_label(v) -> str:
    try:
        return f"{round(float(v) * 100)}%"
    except (TypeError, ValueError):
        return "100%"


class SettingsTab(tk.Frame):
    HOTKEYS = (("check", "Price check  (closes when the mouse moves away)"),
               ("check_locked", "Price check  (window stays open)"),
               ("quick", "Quick price  (small bubble at the cursor)"),
               ("web", "Open trade search"), ("wiki", "Open item on the wiki"), ("poedb", "Open item on poedb"),
               ("toggle", "Show / hide overlay"), ("refresh", "Refresh data"),
               ("hideout", "Go to hideout  (types /hideout in chat)"), ("hide", "Hide"), ("quit", "Quit"))
    LEARN = (("normal", "after 5 of your ticks"), ("careful", "after 10 of your ticks"), ("off", "off"))
    LISTED = (("", "any time"), ("1day", "1 day"), ("3days", "3 days"), ("1week", "1 week"), ("2weeks", "2 weeks"),
              ("1month", "1 month"), ("2months", "2 months"))

    def __init__(self, app, parent):
        super().__init__(parent, bg=T.GLASS)
        self.app = app
        self.scroll = ScrollFrame(self)
        self.scroll.pack(fill="both", expand=True)
        self.on_wheel = self.scroll.on_wheel
        b = self.scroll.body
        cfg = app.cfg

        def section(title):
            section_label(b, title).pack(fill="x", padx=12, pady=(16, 5))
            f = card(b)
            f.pack(fill="x", padx=10)
            return f

        def toggle(parent, label, key, cb=None, hint=""):
            row = tk.Frame(parent, bg=T.GLASS2)
            row.pack(fill="x", padx=12, pady=5)

            def flipped(on):
                cfg[key] = on
                save_config(cfg)
                if cb:
                    cb(on)
            Switch(row, bool(cfg.get(key)), flipped, T.GOLD).pack(side="right")
            _lbl(row, label, T.TEXT, 9, False, T.GLASS2).pack(side="left")
            if hint:
                _lbl(row, hint, T.DIM, 8, False, T.GLASS2).pack(side="left", padx=8)

        def entry(parent, label, value, width=18):
            row = tk.Frame(parent, bg=T.GLASS2)
            row.pack(fill="x", padx=12, pady=4)
            _lbl(row, label, T.TEXT, 9, False, T.GLASS2).pack(side="left")
            var = tk.StringVar(value=str(value))
            e = make_entry(row, var, width=width, justify="center")
            e.pack(side="right", ipady=3)
            app.bind_entry(e)
            return var

        # updates ------------------------------------------------------------------------------------
        self.upd_head = section_label(b, "Updates")
        self.upd_head.pack(fill="x", padx=12, pady=(16, 5))
        u = card(b)
        u.pack(fill="x", padx=10)
        self.upd_card = u
        row = tk.Frame(u, bg=T.GLASS2)
        row.pack(fill="x", padx=12, pady=(10, 2))
        self.upd_status = _lbl(row, "", T.TEXT, 9, False, T.GLASS2, anchor="w", justify="left", wraplength=360)
        self.upd_status.pack(side="left", fill="x", expand=True)
        self.upd_btn = Button(row, "Check now", self._upd_button, kind="glass", height=28, width=120)
        self.upd_btn.pack(side="right")
        dyn = tk.Frame(u, bg=T.GLASS2)                      # progress bar + release notes appear here, in order
        dyn.pack(fill="x")
        self.upd_bar = tk.Canvas(dyn, height=4, bg=T.GLASS, highlightthickness=0, bd=0)
        self.upd_notes = _lbl(dyn, "", T.MUTED, 8, False, T.GLASS2, anchor="w", justify="left", wraplength=520)
        toggle(u, "Check for updates automatically", "auto_update_check", hint="every start, from GitHub")
        toggle(u, "Install updates when the tool starts", "auto_install_updates", hint="restarts itself in seconds")
        _lbl(u, f"Installed: {VERSION}  \u00b7  updates come from github.com/{GITHUB_REPO}", T.DIM, 8, False,
             T.GLASS2).pack(anchor="w", padx=12, pady=(0, 10))
        self.update_changed()

        # price check -------------------------------------------------------------------------------
        h = section("Hotkeys")
        self.hk = {}
        for name, label in self.HOTKEYS:
            self.hk[name] = entry(h, label, cfg["hotkeys"].get(name, ""), 16)
        _lbl(h, "The first price-check key closes the window when the mouse moves away (hold Ctrl to keep it); "
                "the second stays until you press Esc or close it.", T.DIM, 8, bg=T.GLASS2, wraplength=520,
             justify="left").pack(anchor="w", padx=12, pady=(2, 4))
        toggle(h, "Block the check key from the game", "suppress_check_key", hint="stops the key reaching the game; needs a keyboard hook, which can make keys in the game lag a little")
        Button(h, "Apply hotkeys", self._apply_hotkeys, kind="gold", height=30, width=130).pack(
            anchor="e", padx=12, pady=(4, 12))

        # chat macros -----------------------------------------------------------------------------------
        mc = section("Chat macros")
        _lbl(mc, "A hotkey types one command in the game chat (only while the game is in front). {last} is whoever "
                 "whispered you last. One command per key: the game's rules allow one action per key press.",
             T.DIM, 8, bg=T.GLASS2,
             wraplength=520, justify="left").pack(anchor="w", padx=12, pady=(8, 4))
        self.macro_vars = []
        hdr = tk.Frame(mc, bg=T.GLASS2)
        hdr.pack(fill="x", padx=12)
        _lbl(hdr, "HOTKEY", T.DIM, 7, True, T.GLASS2, width=12).pack(side="left")
        _lbl(hdr, "COMMAND", T.DIM, 7, True, T.GLASS2).pack(side="left", padx=(14, 0))
        macros = list(cfg.get("macros") or [])
        macros += [{"key": "", "command": ""}] * max(0, MACRO_SLOTS - len(macros))
        for m in macros[:MACRO_SLOTS]:
            row = tk.Frame(mc, bg=T.GLASS2)
            row.pack(fill="x", padx=12, pady=2)
            kv, cv = tk.StringVar(value=m.get("key", "")), tk.StringVar(value=m.get("command", ""))
            ke = make_entry(row, kv, width=12, justify="center")
            ke.pack(side="left", ipady=3)
            ce = make_entry(row, cv, width=44)
            ce.pack(side="left", padx=(8, 0), ipady=3, fill="x", expand=True)
            app.bind_entry(ke)
            app.bind_entry(ce)
            self.macro_vars.append((kv, cv))
        Button(mc, "Apply macros", self._apply_hotkeys, kind="gold", height=30, width=130).pack(
            anchor="e", padx=12, pady=(6, 12))

        # trade companion --------------------------------------------------------------------------------
        tc = section("Trade companion")
        toggle(tc, "Pop up trade whispers", "trade_companion", cb=lambda _on: self._restart_trade(),
               hint="buttons: invite, trade, thanks ...")
        self.log_var = entry(tc, "Client.txt  (empty = find it)", cfg.get("client_log", ""), 34)
        self.reply_vars = {}
        for key, label in (("thanks", "Thanks"), ("busy", "Busy"), ("sold", "Sold"), ("still", "Still there?  (yours)")):
            self.reply_vars[key] = entry(tc, label, (cfg.get("trade_replies") or {}).get(key, ""), 34)
        row = tk.Frame(tc, bg=T.GLASS2)
        row.pack(fill="x", padx=12, pady=(6, 12))
        self.trade_status = _lbl(row, "", T.DIM, 8, False, T.GLASS2, anchor="w", justify="left", wraplength=360)
        self.trade_status.pack(side="left", fill="x", expand=True)
        Button(row, "Apply", self._restart_trade, kind="gold", height=30, width=100).pack(side="right")

        # general ---------------------------------------------------------------------------------------
        g = section("General")
        row = tk.Frame(g, bg=T.GLASS2)
        row.pack(fill="x", padx=12, pady=(8, 4))
        _lbl(row, "League", T.TEXT, 9, False, T.GLASS2).pack(side="left")
        self.league = ttk.Combobox(row, state="readonly", width=22, values=["(auto)"])
        self.league.set(cfg.get("league") or "(auto)")
        self.league.pack(side="right")
        self.league.bind("<<ComboboxSelected>>", self._league_changed)
        threading.Thread(target=self._load_leagues, daemon=True).start()
        toggle(g, "Open next to the item", "near_cursor")
        toggle(g, "Animations", "animations", lambda on: setattr(app.anim, "enabled", on), hint="tab glide, graph draw-in")
        toggle(g, "Re-search when filters change", "auto_search_on_change", hint="1.3 s delay")
        toggle(g, "Never steal game focus", "no_focus_steal", hint="restart to apply")
        from .. import winutil
        toggle(g, "Frosted glass window", "glass",
               hint="restart to apply" if winutil.glass_supported() else "needs Windows 10/11 transparency effects")
        row = tk.Frame(g, bg=T.GLASS2)
        row.pack(fill="x", padx=12, pady=4)
        _lbl(row, "Theme", T.TEXT, 9, False, T.GLASS2).pack(side="left")
        self.theme = ttk.Combobox(row, state="readonly", width=13, values=[t["label"] for t in T.THEMES.values()])
        self.theme.set(T.THEMES.get(cfg.get("theme"), T.THEMES["gold"])["label"])
        self.theme.pack(side="right")
        self.theme.bind("<<ComboboxSelected>>", self._theme_changed)
        row = tk.Frame(g, bg=T.GLASS2)
        row.pack(fill="x", padx=12, pady=4)
        _lbl(row, "UI scale", T.TEXT, 9, False, T.GLASS2).pack(side="left")
        _lbl(row, "text and controls" + (f", on top of Windows' {scale_label(T.DISPLAY)}" if T.DISPLAY > 1.01 else ""),
             T.DIM, 8, False, T.GLASS2).pack(side="left", padx=8)
        self.scale = ttk.Combobox(row, state="readonly", width=13, values=[scale_label(v) for v in T.SCALES])
        self.scale.set(scale_label(cfg.get("ui_scale", 1.0)))
        self.scale.pack(side="right")
        self.scale.bind("<<ComboboxSelected>>", self._scale_changed)
        self.restart_row = tk.Frame(g, bg=T.GLASS2)      # shown once theme / scale changed: they apply at start
        self.restart_note = _lbl(self.restart_row, "Theme and UI scale apply when the overlay starts.", T.MUTED, 8,
                                 False, T.GLASS2)
        self.restart_note.pack(side="left")
        Button(self.restart_row, "Restart now", app.restart, kind="gold", height=26, size=8).pack(side="right")
        self._restart_anchor = tk.Frame(g, bg=T.GLASS2)
        self._restart_anchor.pack(fill="x")
        self.margin = entry(g, "Close distance (px)", cfg.get("leave_margin", 70), 8)
        self.margin.trace_add("write", lambda *a: self._num(self.margin, "leave_margin", 20, 600))
        tk.Frame(g, bg=T.GLASS2, height=6).pack()

        # trade search ------------------------------------------------------------------------------------
        t = section("Trade search")
        toggle(t, "One listing per seller", "collapse_listings", hint="a price-fixer fills one row, not ten")
        toggle(t, "Listings beside the window", "listings_side", hint="slide out on the left - restart to apply")
        toggle(t, "Listings above the filters", "listings_first", hint="when not beside it - restart to apply")
        toggle(t, "One slider at a time", "compact_filters", cb=lambda on: self._refilter(),
               hint="click a filter to adjust it - fits one screen")
        row = tk.Frame(t, bg=T.GLASS2)
        row.pack(fill="x", padx=12, pady=(4, 4))
        _lbl(row, "Only listings newer than", T.TEXT, 9, False, T.GLASS2).pack(side="left")
        self.listed = ttk.Combobox(row, state="readonly", width=12, values=[lbl for _, lbl in self.LISTED])
        self.listed.set(dict(self.LISTED).get(cfg.get("listed_within") or "", "any time"))
        self.listed.pack(side="right")
        self.listed.bind("<<ComboboxSelected>>", self._listed_changed)
        row = tk.Frame(t, bg=T.GLASS2)
        row.pack(fill="x", padx=12, pady=(0, 4))
        _lbl(row, "Learn how I price (ticks, minimums)", T.TEXT, 9, False, T.GLASS2).pack(side="left")
        _lbl(row, "a bulb marks a learned tick or minimum", T.DIM, 8, False, T.GLASS2).pack(side="left", padx=8)
        self.learn = ttk.Combobox(row, state="readonly", width=13, values=[lbl for _, lbl in self.LEARN])
        self.learn.set(dict(self.LEARN).get(cfg.get("learn_filters", "normal"), "after 5 of your ticks"))
        self.learn.pack(side="right")
        self.learn.bind("<<ComboboxSelected>>", self._learn_changed)
        row = tk.Frame(t, bg=T.GLASS2)
        row.pack(fill="x", padx=12, pady=(2, 10))
        self.learn_note = _lbl(row, "", T.DIM, 8, False, T.GLASS2)
        self.learn_note.pack(side="left")
        Button(row, "Forget my habits", self._forget_habits, kind="glass", height=26, size=8).pack(side="right")

        # economy -----------------------------------------------------------------------------------------
        e = section("Economy")
        self.refresh_min = entry(e, "poe.ninja refresh (minutes)", cfg.get("ninja_refresh_minutes", 60), 8)
        self.refresh_min.trace_add("write", lambda *a: self._num(self.refresh_min, "ninja_refresh_minutes", 5, 720,
                                                                 apply=self._apply_refresh))
        lf = tk.Frame(e, bg=T.GLASS2)
        lf.pack(fill="x", padx=12, pady=4)
        _lbl(lf, "Card colours (loot filter)", T.TEXT, 9, False, T.GLASS2).pack(side="left")
        self.filter_info = _lbl(e, "", T.DIM, 8, False, T.GLASS2, anchor="w", justify="left", wraplength=520)
        self.filter_info.pack(fill="x", padx=12)
        self._filter_info()
        tk.Frame(e, bg=T.GLASS2, height=6).pack()

        # diagnostics ---------------------------------------------------------------------------------------
        d = section("Diagnostics")
        self.diag = tk.Text(d, height=14, bg=T.GLASS, fg=T.MUTED, relief="flat", font=(T.MONO, 8), wrap="word",
                            highlightthickness=1, highlightbackground=T.EDGE, padx=8, pady=6, bd=0)
        self.diag.pack(fill="x", padx=10, pady=10)
        bar = tk.Frame(d, bg=T.GLASS2)
        bar.pack(fill="x", padx=10, pady=(0, 10))
        for text, cmd in (("Show last clipboard text", self.show_clipboard), ("Copy report", self.copy_report),
                          ("Open folder", lambda: os.startfile(TMP) if hasattr(os, "startfile") else None)):
            Button(bar, text, cmd, kind="glass", height=26, size=8).pack(side="left", padx=(0, 6))
        _lbl(b, f"Shrimp Overlay {VERSION}  \u00b7  not affiliated with or endorsed by Grinding Gear Games in any way",
             T.DIM, 8, wraplength=520).pack(pady=16)

    # -- updates ----------------------------------------------------------------------------------------------
    def update_changed(self):
        u = getattr(self.app, "updater", None)
        if u is None:
            self.upd_status.configure(text="Updates are checked in the installed app.", fg=T.MUTED)
            self.upd_btn.configure(state="disabled")
            return
        st = u.status
        msg = u.message or {"idle": "Press the button to check for a new version.", "checking": "Checking..."}.get(st, "")
        self.upd_status.configure(text=msg, fg=T.AMBER if st == "error" else (T.GOLD_HI if st == "available" else T.TEXT))
        label, enabled = {"available": (f"Install {u.info.version}" if u.info else "Install", True),
                          "downloading": ("Downloading...", False), "ready": ("Installing...", False),
                          "checking": ("Checking...", False)}.get(st, ("Check now", True))
        self.upd_btn.configure(text=label, state="normal" if enabled else "disabled")
        self.upd_btn.kind = "gold" if st == "available" else "glass"
        self.upd_btn._render()
        notes = (u.info.notes if (u.info and st in ("available", "downloading", "ready")) else "")
        if notes:
            self.upd_notes.configure(text=notes[:420] + ("..." if len(notes) > 420 else ""))
            self.upd_notes.pack_forget()
            self.upd_notes.pack(fill="x", padx=12, pady=(2, 4))
        else:
            self.upd_notes.pack_forget()
        if st == "downloading":
            self.upd_bar.pack_forget()
            self.upd_bar.pack(fill="x", padx=12, pady=(2, 6), before=self.upd_notes if notes else None)
            self.upd_bar.update_idletasks()
            w = max(self.upd_bar.winfo_width(), 10)
            self.upd_bar.delete("all")
            self.upd_bar.create_rectangle(0, 0, w * u.progress, 4, fill=T.GOLD, outline="")
        else:
            self.upd_bar.pack_forget()

    def _upd_button(self):
        u = getattr(self.app, "updater", None)
        if u is None:
            return
        if u.status == "available":
            u.install_async(self.app.quit)
        else:
            u.check_async(manual=True)

    def show_updates(self):
        self.scroll.to_top()

    # -- handlers -------------------------------------------------------------------------------------------------
    def _refilter(self):
        pt = self.app.tabs.get("price")
        if pt is not None and pt.state is not None:
            pt._build_filters(pt.state)

    def on_show(self):
        self.refresh_diag()
        self._filter_info()

    def _load_leagues(self):
        names = trade.list_leagues()
        if names:
            self.app.post(lambda: self.league.configure(values=["(auto)"] + names))

    def _theme_changed(self, _e=None):
        label = self.theme.get()
        self.app.cfg["theme"] = next((k for k, t in T.THEMES.items() if t["label"] == label), "gold")
        save_config(self.app.cfg)
        self._offer_restart()

    def _scale_changed(self, _e=None):
        cfg = self.app.cfg
        new = next((v for v in T.SCALES if scale_label(v) == self.scale.get()), 1.0)
        old = float(cfg.get("ui_scale", 1.0) or 1.0)
        if cfg.get("win_w") and cfg.get("win_h"):           # the window you sized grows / shrinks with everything else
            cfg["win_w"], cfg["win_h"] = int(cfg["win_w"] * new / old), int(cfg["win_h"] * new / old)
        cfg["ui_scale"] = new
        save_config(cfg)
        self._offer_restart()

    def _offer_restart(self):
        self.restart_row.pack(fill="x", padx=12, pady=(2, 6), after=self._restart_anchor)

    def _learn_changed(self, _e=None):
        label = self.learn.get()
        self.app.cfg["learn_filters"] = next((k for k, lbl in self.LEARN if lbl == label), "normal")
        save_config(self.app.cfg)

    def _filter_info(self):
        """Which loot filter colours the Div card explorer - picked up by itself, nothing to download."""
        from .. import lootfilter
        path = lootfilter.find_user_filter(override=self.app.cfg.get("loot_filter_path", ""))
        self.filter_info.configure(text=(
            f"Your filter: {lootfilter.filter_name(path)} (follows the game's choice and its updates)" if path else
            "The game's filter is picked up by itself - also online FilterBlade filters, once the game has loaded "
            "them. Until then NeverSink's tiers are used (the base FilterBlade builds on)."))

    def _forget_habits(self):
        eng = self.app.engine
        if eng is not None:
            eng.learner.reset()
        self.learn_note.configure(text="Forgotten - filters start from the defaults again.")

    def _listed_changed(self, _e=None):
        label = self.listed.get()
        self.app.cfg["listed_within"] = next((k for k, lbl in self.LISTED if lbl == label), "")
        save_config(self.app.cfg)

    def _league_changed(self, _e=None):
        v = self.league.get()
        self.app.cfg["league"] = None if v == "(auto)" else v
        save_config(self.app.cfg)
        eng = self.app.engine
        if eng and v != "(auto)":
            eng.league = v
            eng.ninja.league = v
            eng.ninja.lists.clear()
            self.app.header.set_league(v)
            threading.Thread(target=eng.ninja.refresh_core, kwargs={"force": True}, daemon=True).start()

    def _num(self, var, key, lo, hi, apply=None):
        try:
            v = int(float(var.get()))
        except ValueError:
            return
        if lo <= v <= hi:
            self.app.cfg[key] = v
            save_config(self.app.cfg)
            if apply:
                apply(v)

    def _apply_refresh(self, v):
        if self.app.engine:
            self.app.engine.ninja.interval = v

    def _apply_hotkeys(self):
        for name, var in self.hk.items():
            self.app.cfg["hotkeys"][name] = var.get().strip().lower()
        self.app.cfg["macros"] = [{"key": k.get().strip().lower(), "command": c.get().strip()}
                                  for k, c in self.macro_vars if k.get().strip() or c.get().strip()]
        save_config(self.app.cfg)
        if self.app.apply_hotkeys:
            self.app.status(self.app.apply_hotkeys() or "Hotkeys applied", "ok")
        price = self.app.tabs.get("price")
        if price and hasattr(price, "refresh_hint"):
            price.refresh_hint()

    def _restart_trade(self):
        cfg = self.app.cfg
        cfg["client_log"] = self.log_var.get().strip().strip('"')
        cfg["trade_replies"] = {k: v.get().strip() for k, v in self.reply_vars.items()}
        save_config(cfg)
        trade = getattr(self.app, "trade", None)
        msg = trade.start() if trade else "Trade companion starts with the app"
        self.trade_status.configure(text=msg)
        return msg

    # -- diagnostics ------------------------------------------------------------------------------------------------
    def report(self) -> str:
        eng = self.app.engine
        lines = [f"Shrimp Overlay {VERSION}",
                 f"admin: {winutil.is_admin()}   (an elevated game window needs the overlay run as admin too)",
                 f"clipboard backend: {'Windows' if clipboard.IS_WIN else 'not Windows'}",
                 f"league: {getattr(eng, 'league', None)}   ninja: {getattr(getattr(eng, 'ninja', None), 'league', None)}"]
        nj = getattr(eng, "ninja", None)
        if nj and nj.lists:
            div = nj.chaos_per_div()
            lines.append("poe.ninja: " + ", ".join(f"{t}<-{nj.sources.get(t, '?')}" for t in list(nj.lists)[:6])
                         + (f"   1 divine = {div:.0f}c" if div else ""))
        elif nj and nj.last_error:
            lines.append(f"poe.ninja: {nj.last_error}")
        poller = getattr(self.app, "poller", None)
        seen = getattr(poller, "last_seen", None)
        lines.append("last hotkey seen (poller): " + (f"{seen[0]} {time.time() - seen[1]:.0f}s ago" if seen else "none yet"))
        if eng and eng.timings:
            lines.append(f"last check: {eng.timings}")
        return "\n".join(lines)

    def refresh_diag(self):
        self._write(self.report() + "\n\n" + "\n".join(list(RING)[-6:]))

    def _write(self, text):
        self.diag.configure(state="normal")
        self.diag.delete("1.0", "end")
        self.diag.insert("end", text)
        self.diag.configure(state="disabled")

    def show_clipboard(self):
        eng = self.app.engine
        self._write(eng.clipboard_test() if eng else "Engine not ready.")

    def copy_report(self):
        text = self.report() + "\n\n" + "\n".join(RING)
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append(text)
        self.app.status("Report copied to clipboard", "ok")
