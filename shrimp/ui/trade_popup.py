"""Trade companion pop-up: a small glass window with one card per open trade whisper.

It never takes keyboard focus (WS_EX_NOACTIVATE), so clicking a button leaves the game in front and the command goes
straight into the game chat. Drag the header to move it; the spot is remembered.
"""
from __future__ import annotations

import threading
import time
import tkinter as tk

from .. import clipboard, sales, whispers, winutil
from ..config import log
from ..config import save_config
from . import theme as T
from .fx import Button
from .widgets import Money

WIDTH = 330


def _ago(t, now=None):
    s = max(0, int((now or time.time()) - t))
    return "now" if s < 45 else (f"{s // 60} min" if s < 3600 else f"{s // 3600} h")


def item_text(trade):
    tr = trade["trade"]
    return f"{tr['count']:g} × {tr['item']}" if tr.get("count") else tr["item"]


def where_text(trade):
    tr = trade["trade"]
    if tr.get("left") is None:
        return ""
    return f"{tr.get('tab') or 'stash'}  ·  left {tr['left']}, top {tr['top']}"


_CURRENCY = {"chaos orb": "chaos", "divine orb": "divine", "exalted orb": "exalted", "mirror of kalandra": "mirror",
             "orb of alchemy": "alch", "orb of fusing": "fusing", "chromatic orb": "chrome", "vaal orb": "vaal",
             "orb of annulment": "annul", "orb of alteration": "alt", "regal orb": "regal", "gemcutter's prism": "gcp"}


def currency_id(name):
    """Trade whispers say 'divine' (item listings) or 'Divine Orb' (bulk exchange): both -> the trade id."""
    n = (name or "").strip().lower()
    return _CURRENCY.get(n, n)


def actions_for(trade, replies):
    """[(label, command template, kind)] for a card; templates use {name}."""
    if trade["way"] == "in":
        return [("Invite", "/invite {name}", "gold"), ("Trade", "/tradewith {name}", "glass"),
                ("Thanks", replies.get("thanks", ""), "glass"), ("Kick", "/kick {name}", "glass"),
                ("Busy", replies.get("busy", ""), "glass"), ("Sold", replies.get("sold", ""), "glass")]
    return [("Hideout", "/hideout {name}", "gold"), ("Still?", replies.get("still", ""), "glass"),
            ("Again", "@{name} " + trade["text"], "glass"), ("Thanks", replies.get("thanks", ""), "glass")]


# Every button sends exactly one command, only when clicked (GGG third-party policy: one action per manual input).
class TradePopup:
    def __init__(self, app, companion, send=None):
        self.app, self.companion = app, companion
        self.send = send or self._send
        self.win = None
        self.body = None
        self._drag = None
        self._tick = None

    # -- window ------------------------------------------------------------------------------------------------
    def _build(self):
        w = self.win = tk.Toplevel(self.app.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        if not T.GLASS_ON:
            try:
                w.attributes("-alpha", float(self.app.cfg.get("window_alpha", 0.96)))
            except tk.TclError:
                pass
        w.configure(bg=T.EDGE)
        inner = tk.Frame(w, bg=T.GLASS)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        head = tk.Frame(inner, bg=T.GLASS, cursor="fleur")
        head.pack(fill="x", padx=10, pady=(6, 2))
        self.title = tk.Label(head, text="TRADES", fg=T.DIM, bg=T.GLASS, font=(T.FONT, 8, "bold"))
        self.title.pack(side="left")
        close = tk.Label(head, text="×", fg=T.MUTED, bg=T.GLASS, font=(T.FONT, 11), cursor="hand2")
        close.pack(side="right")
        close.bind("<Button-1>", lambda _e: self.dismiss_all())
        for wid in (head, self.title):
            wid.bind("<ButtonPress-1>", self._drag_start)
            wid.bind("<B1-Motion>", self._drag_move)
            wid.bind("<ButtonRelease-1>", self._drag_end)
        self.body = tk.Frame(inner, bg=T.GLASS)
        self.body.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self._place()
        w.update_idletasks()
        winutil.set_noactivate(w, True)
        if T.GLASS_ON:
            from .app import glass_tint
            winutil.enable_glass(w, glass_tint(self.app.cfg))

    def _place(self):
        pos = self.app.cfg.get("trade_pos")
        if pos and len(pos) == 2:
            x, y = int(pos[0]), int(pos[1])
        else:
            mon = self.app.monitor_rect()
            x, y = mon["left"] + 24, mon["top"] + 120
        self.win.geometry(f"+{x}+{y}")

    def _drag_start(self, e):
        self._drag = (e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y())

    def _drag_move(self, e):
        if self._drag:
            self.win.geometry(f"+{e.x_root - self._drag[0]}+{e.y_root - self._drag[1]}")

    def _drag_end(self, _e):
        if self._drag:
            self._drag = None
            self.app.cfg["trade_pos"] = [self.win.winfo_x(), self.win.winfo_y()]
            save_config(self.app.cfg)

    # -- content -----------------------------------------------------------------------------------------------
    def refresh(self):
        """Redraw from the companion (call on the Tk thread)."""
        trades = self.companion.snapshot()
        if not trades:
            if self.win:
                self.win.withdraw()
            self._stop_tick()
            return
        if self.win is None:
            self._build()
        for c in self.body.winfo_children():
            c.destroy()
        n_in = sum(1 for t in trades if t["way"] == "in")
        self.title.configure(text=f"TRADES  ·  {n_in} buying  ·  {len(trades) - n_in} selling to you"
                             if len(trades) != n_in else f"TRADES  ·  {n_in} buying")
        for t in trades[:5]:
            self._card(t)
        self.win.deiconify()
        self.win.attributes("-topmost", True)
        self._start_tick()

    def _card(self, t):
        tr = t["trade"]
        incoming = t["way"] == "in"
        box = tk.Frame(self.body, bg=T.GLASS2, highlightthickness=1,
                       highlightbackground=T.EMERALD if t["here"] else T.EDGE)
        box.pack(fill="x", pady=(4, 0))
        top = tk.Frame(box, bg=T.GLASS2)
        top.pack(fill="x", padx=8, pady=(6, 0))
        tk.Label(top, text="▼" if incoming else "▲", fg=T.EMERALD if incoming else T.CYAN, bg=T.GLASS2,
                 font=(T.FONT, 7)).pack(side="left")
        tk.Label(top, text=" " + t["name"], fg=T.GOLD_HI, bg=T.GLASS2, font=(T.FONT, 9, "bold")).pack(side="left")
        if t["here"]:
            tk.Label(top, text="  IN YOUR AREA" if incoming else "  HERE", fg=T.EMERALD, bg=T.GLASS2,
                     font=(T.FONT, 7, "bold")).pack(side="left")
        if t.get("repeats", 1) > 1:
            tk.Label(top, text=f"  ×{t['repeats']}", fg=T.AMBER, bg=T.GLASS2, font=(T.FONT, 7, "bold")).pack(side="left")
        x = tk.Label(top, text="×", fg=T.DIM, bg=T.GLASS2, font=(T.FONT, 10), cursor="hand2")
        x.pack(side="right")
        x.bind("<Button-1>", lambda _e, i=t["id"]: self.companion.dismiss(i))
        tk.Label(top, text=_ago(t["time"]), fg=T.DIM, bg=T.GLASS2, font=(T.FONT, 7)).pack(side="right", padx=4)
        mid = tk.Frame(box, bg=T.GLASS2)
        mid.pack(fill="x", padx=8)
        tk.Label(mid, text=item_text(t), fg=T.TEXT, bg=T.GLASS2, font=(T.FONT, 9), anchor="w", justify="left",
                 wraplength=WIDTH - 120).pack(side="left")
        if tr.get("amount") is not None:
            m = Money(mid, self.app.icons, bg=T.GLASS2, size=10)
            eng = self.app.engine
            icon = eng.currency_icon(currency_id(tr["currency"])) if eng else None
            m.set([(f"{tr['amount']:g}", icon, T.GOLD, 10)] + ([] if icon else [(" " + tr["currency"], None, T.GOLD, 9)]))
            m.pack(side="right")
        where = where_text(t)
        if where or tr.get("note"):
            tk.Label(box, text="  ·  ".join(x for x in (where, tr.get("note")) if x), fg=T.MUTED, bg=T.GLASS2,
                     font=(T.FONT, 7), anchor="w", wraplength=WIDTH - 30, justify="left").pack(fill="x", padx=8)
        btns = tk.Frame(box, bg=T.GLASS2)
        btns.pack(fill="x", padx=6, pady=(4, 6))
        for label, tmpl, kind in actions_for(t, self.app.cfg.get("trade_replies") or {}):
            if tmpl:
                Button(btns, label, lambda tm=tmpl, tt=t: self.act(tt, tm), kind=kind, height=22, size=7).pack(
                    side="left", padx=2)

    def act(self, trade, template):
        cmds = [whispers.expand(c, self.companion, trade["name"]) for c in whispers.commands(template)]
        cmds = [c for c in cmds if c]
        if cmds:
            threading.Thread(target=self.send, args=(cmds,), daemon=True, name="trade-cmd").start()

    def _send(self, cmds):
        for i, c in enumerate(cmds):
            if not clipboard.chat_command(c):
                self.app.status("Click the trade buttons while the game is in front", "warn")
                return False
            if i < len(cmds) - 1:
                time.sleep(0.25)
        return True

    def dismiss_all(self):
        for t in self.companion.snapshot():
            self.companion.dismiss(t["id"])

    # -- 'n min ago' refresh: once a minute while cards are open, nothing when idle --------------------------
    def _start_tick(self):
        if self._tick is None:
            self._tick = self.app.root.after(60_000, self._on_tick)

    def _stop_tick(self):
        if self._tick is not None:
            try:
                self.app.root.after_cancel(self._tick)
            except Exception:
                pass
            self._tick = None

    def _on_tick(self):
        self._tick = None
        self.companion.handle({"kind": "tick"})        # drops expired trades (calls back on change)
        self.refresh()


class TradeCompanion:
    """Owns the chat-log reader, the open trades and the pop-up; also runs the chat macros ({last} needs it)."""

    def __init__(self, app, find_exe=winutil.game_exe, tail_cls=whispers.LogTail):
        self.app = app
        self.find_exe, self.tail_cls = find_exe, tail_cls
        self.companion = whispers.Companion(on_change=lambda: app.post(self.popup.refresh))
        self.popup = TradePopup(app, self.companion)
        self.tail = None
        self.path = None
        self._retry = None
        self.ledger = sales.Ledger(self._record)      # your trades (sold / bought) from the same log
        self._backfilled = set()

    def _on_line(self, line):
        ev = self.companion.feed(line)
        if ev:
            self.ledger.feed(ev)
        return ev

    def _db(self):
        eng = getattr(self.app, "engine", None)
        return eng.search_db() if eng and hasattr(eng, "search_db") else None

    def _record(self, rec):
        db = self._db()
        if db is None:
            return
        try:
            db.add_trade(rec)
        except Exception:
            log.exception("could not store a trade")
            return
        self.app.post(self.app.history_updated)

    def _backfill(self, path):
        """Trades from before the overlay started (the end of Client.txt), once per log file and run."""
        if path in self._backfilled:
            return
        self._backfilled.add(path)

        def run():
            try:
                n = sales.backfill(path, self._record)
                log.info("chat log: %d past trades read", n)
            except Exception:
                log.exception("reading past trades failed")
        threading.Thread(target=run, daemon=True, name="trades-backfill").start()

    def start(self):
        """(Re)start reading per the settings. Returns a status line for Settings."""
        self.stop()
        if not self.app.cfg.get("trade_companion", False):
            return "Trade companion is off"
        self.path = whispers.find_log(self.app.cfg.get("client_log", ""), self.find_exe())
        if not self.path:
            # the game may not be running yet: look again in a minute (cheap: one window lookup)
            self._retry = self.app.root.after(60_000, self.start)
            return "Client.txt not found yet - start the game, or set its path"
        self.tail = self.tail_cls(self.path, self._on_line).start()
        self._backfill(self.path)
        return f"Reading {self.path}"

    def stop(self):
        if self._retry is not None:
            try:
                self.app.root.after_cancel(self._retry)
            except Exception:
                pass
            self._retry = None
        if self.tail:
            self.tail.stop()
            self.tail = None

    def run_macro(self, text, send=None):
        """Expand and type a macro; False (and a status line) when {last} has nobody to fill in."""
        cmds = [whispers.expand(c, self.companion) for c in whispers.commands(text)]
        if not cmds or not all(cmds):
            self.app.status("Macro needs a name: nobody has whispered you yet", "info")
            return False
        threading.Thread(target=send or self.popup._send, args=(cmds,), daemon=True, name="macro").start()
        return True
