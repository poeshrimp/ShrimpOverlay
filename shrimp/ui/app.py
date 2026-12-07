"""The overlay window: shell, tab host, card fly-out, and the bridge the engine talks to.

The price-check key opens the window next to the item and it closes when you move the mouse away (hold Ctrl
to keep it); the locked variant (Ctrl+Alt+D by default) opens it so that it stays until you close it.
"""
from __future__ import annotations

import collections
import math
import os
import threading
import time
import tkinter as tk
from tkinter import ttk

from .. import winutil
from ..config import APP_NAME, DISPLAY_VERSION, log, save_config
from ..icons import IconStore
from . import fonts, leave, theme as T
from .flyout import Flyout
from .widgets import Animator, NavHeader

TABS = [("price", "Price check"), ("economy", "Economy"), ("trends", "Trends"), ("items", "Items"), ("cards", "Div cards"), ("atlas", "Atlas"), ("regex", "Map regex"), ("live", "Search"), ("history", "History"),
        ("settings", "Settings")]
LEVEL_COLORS = {"ok": T.EMERALD, "busy": T.GOLD, "error": T.CORAL, "info": T.MUTED}


def follow_display(cfg, display):
    """The saved window size is in screen pixels: when Windows' display scale is not the one it was saved under
    (first start with this rule: 1.0), it grows / shrinks with everything else. -> True when it changed."""
    old = float(cfg.get("display_scale") or 1.0)
    if abs(old - display) < 0.01:
        return False
    if cfg.get("win_w") and cfg.get("win_h"):
        cfg["win_w"], cfg["win_h"] = int(cfg["win_w"] * display / old), int(cfg["win_h"] * display / old)
    cfg["display_scale"] = display
    try:
        save_config(cfg)
    except Exception:
        pass
    return True


def glass_tint(cfg):
    """0xAABBGGRR for the frosted backdrop: the theme's near-black (warm under gold) whose alpha follows
    Settings > Glass darkness."""
    dark = min(max(float(cfg.get("glass_darkness", 0.80)), 0.4), 0.97)
    return (int(dark * 255) << 24) | T.THEMES.get(cfg.get("theme"), T.THEMES["gold"])["tint"]


class App:
    MIN_W, MIN_H = 520, 460

    def __init__(self, cfg):
        self.cfg = cfg
        winutil.enable_dpi_awareness()
        fonts.register()                                    # bundled / user fonts must be known before Tk makes any
        self.root = tk.Tk()
        fonts.resolve(self.root)
        self.root.title(APP_NAME)
        self._set_window_icon()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        if not T.GLASS_ON:                                  # frosted glass brings its own see-through
            try:
                self.root.attributes("-alpha", float(cfg.get("window_alpha", 0.96)))
            except tk.TclError:
                pass
        self.root.configure(bg=T.EDGE)
        T.set_scale(cfg.get("ui_scale", 1.0), winutil.display_scale())
        follow_display(cfg, T.SCREEN)
        self.root.tk.call("tk", "scaling", 96 / 72 * T.SCALE)   # UI scale x Windows' display scale, the same on any PC
        self._setup_ttk()
        self.visible = True
        self.locked = False
        self._text_mode = False
        self.engine = None
        self.poller = None
        self.apply_hotkeys = None
        self.last_mon = None
        self._q = collections.deque()          # thread-safe inbox: worker threads NEVER touch Tk
        self._quitting = False
        self.on_quit = []                      # cleanup callbacks (tray, hotkeys ...)
        self._wake_time = 0.0
        self._anchor = None                    # where the item was when the window opened
        self._entered = False                  # the cursor has been inside the window since it opened
        self._last_motion = 0.0
        self.icons = IconStore(self.post)      # the game's real item graphics
        self.anim = Animator(self.root, enabled=bool(cfg.get("animations", True)))
        self.tabs = {}
        self.current_tab = None
        self._build_shell()
        self.flyout = Flyout(self)
        from .market_panel import MarketPanel, wants_side
        self.market = MarketPanel(self) if wants_side(cfg) else None     # the price check's listings, beside us
        self.atlas_panel = None                                            # the atlas tree (Atlas tab), made on first use
        from .quick import QuickBubble
        self.quick = QuickBubble(self)                                     # quick price: a bubble at the cursor
        self.root.bind_all("<MouseWheel>", self._on_wheel)
        self.root.bind("<Motion>", self._global_motion, add="+")
        self.root.after(20, self._drain)
        self.root.after(80, self._poll_leave)
        self.anim.add(self._pulse_border)
        self._place_default()
        self.root.update_idletasks()
        if cfg.get("no_focus_steal", True):
            winutil.set_noactivate(self.root, True)
        if T.GLASS_ON:
            winutil.enable_glass(self.root, glass_tint(cfg))

    # -- shell ---------------------------------------------------------------------------

    def _set_window_icon(self):
        """The shrimp as the window icon (taskbar, Alt+Tab); the exe file itself carries assets/shrimp.ico too."""
        from . import fx, gfx
        imgs = [fx.to_photo(gfx.logo_img(n)) for n in (48, 24)]
        self._icon_photos = [p for p in imgs if p is not None]
        if self._icon_photos:
            try:
                self.root.iconphoto(True, *self._icon_photos)
            except tk.TclError:
                pass
        if winutil.IS_WIN:                                  # Windows picks the taskbar's sizes from the .ico itself
            try:
                self.root.iconbitmap(default=gfx.asset_path("shrimp.ico"))
            except tk.TclError:
                pass
            # the taskbar button / Task Manager read the frame window's icon: set it there once the window exists
            ico = gfx.asset_path("shrimp.ico")
            for ms in (50, 1500):
                self.root.after(ms, lambda: winutil.set_window_icon(self.root, ico))

    def _setup_ttk(self):
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("TCombobox", fieldbackground=T.GLASS2, background=T.GLASS2, foreground=T.TEXT,
                     arrowcolor=T.GOLD, bordercolor=T.EDGE, lightcolor=T.GLASS2, darkcolor=T.GLASS2,
                     selectbackground=T.GLASS2, selectforeground=T.TEXT, padding=4, relief="flat")
        st.map("TCombobox", fieldbackground=[("readonly", T.GLASS2)], foreground=[("readonly", T.TEXT)],
               bordercolor=[("focus", T.GOLD), ("hover", T.GOLD_LO)], arrowcolor=[("hover", T.GOLD_HI)])
        self.root.option_add("*TCombobox*Listbox.background", T.GLASS2)
        self.root.option_add("*TCombobox*Listbox.foreground", T.TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", T.GOLD_LO)
        self.root.option_add("*TCombobox*Listbox.selectForeground", T.TEXT)
        self.root.option_add("*TCombobox*Listbox.font", (T.FONT, 9))

    def _build_shell(self):
        self.shell = tk.Frame(self.root, bg=T.GLASS)
        self.shell.pack(fill="both", expand=True, padx=1, pady=1)
        self.header = NavHeader(self.shell, self.anim, APP_NAME, DISPLAY_VERSION, TABS, self.show_tab,
                                on_hide=lambda: self.hide(), on_close=self.quit, on_shine=self._on_shine,
                                glide=bool(self.cfg.get("animations", True)))
        self.header.pack(fill="x")
        self.header.bind("<ButtonPress-1>", self._drag_start, add="+")
        self.header.bind("<B1-Motion>", self._drag_move, add="+")
        self.header.bind("<ButtonRelease-1>", self._drag_end, add="+")
        self.tabbar = self.header                      # the header holds the tab buttons
        tk.Frame(self.shell, bg=T.EDGE, height=1).pack(fill="x")
        self.content = tk.Frame(self.shell, bg=T.GLASS)
        self.content.pack(fill="both", expand=True)
        tk.Frame(self.shell, bg=T.EDGE, height=1).pack(fill="x", side="bottom")
        foot = tk.Frame(self.shell, bg=T.GLASS, height=24)
        foot.pack(fill="x", side="bottom")
        foot.pack_propagate(False)
        self.foot_dot = tk.Label(foot, text="\u25cf", bg=T.GLASS, fg=T.MUTED, font=(T.FONT, 8))
        self.foot_dot.pack(side="left", padx=(10, 3))
        self.foot_text = tk.Label(foot, text="Starting...", bg=T.GLASS, fg=T.MUTED, font=(T.FONT, 8), anchor="w")
        self.foot_text.pack(side="left", fill="x", expand=True)
        grip = tk.Label(foot, text="\u25e2", bg=T.GLASS, fg=T.DIM, font=(T.FONT, 10), cursor="size_nw_se" if winutil.IS_WIN else "bottom_right_corner")
        grip.pack(side="right", padx=(0, 4))
        grip.bind("<ButtonPress-1>", self._rs_start)
        grip.bind("<B1-Motion>", self._rs_move)
        # click to pin / unpin: a pinned window never closes by itself
        self.lock_text = tk.Label(foot, text="", bg=T.GLASS, fg=T.GOLD, font=(T.FONT, 8, "bold"), cursor="hand2")
        self.lock_text.pack(side="right", padx=6)
        self.lock_text.bind("<Button-1>", lambda e: self.set_locked(not self.locked))
        self.timing_text = tk.Label(foot, text="", bg=T.GLASS, fg=T.DIM, font=(T.FONT, 8))
        self.timing_text.pack(side="right", padx=6)
        # how close the trade site's request limit is (shown only while it matters)
        self.limit_box = tk.Frame(foot, bg=T.GLASS)
        self.limit_bar = tk.Canvas(self.limit_box, width=54, height=6, bg=T.GLASS, highlightthickness=0, bd=0)
        self.limit_bar.pack(side="left", pady=(1, 0))
        self.limit_text = tk.Label(self.limit_box, text="", bg=T.GLASS, fg=T.DIM, font=(T.FONT, 8))
        self.limit_text.pack(side="left", padx=(5, 0))
        self._limit_job = None
        from .. import trade as _trade
        _trade.LIMITER.on_change = lambda: self.post(self._limit_refresh)
        # shown only while an update exists: click opens Settings > Updates
        self.update_label = tk.Label(foot, text="", bg=T.GLASS, fg=T.GOLD_HI, font=(T.FONT, 8, "bold"), cursor="hand2")
        self.update_label.bind("<Button-1>", lambda e: self.open_updates())
        self._update_shown = False

    # -- updates ------------------------------------------------------------------------------------------
    updater = None

    def update_changed(self):
        """The updater's state changed (runs on the UI thread): footer notice + the Settings > Updates panel."""
        u = self.updater
        want = bool(u and u.status in ("available", "downloading", "ready") and u.info)
        if want:
            txt = {"available": f"\u2b06 Update {u.info.version}", "downloading": "\u2b06 Downloading update...",
                   "ready": "\u2b06 Installing..."}[u.status]
            self.update_label.configure(text=txt)
            if not self._update_shown:
                self.update_label.pack(side="right", padx=8)
                self._update_shown = True
        elif self._update_shown:
            self.update_label.pack_forget()
            self._update_shown = False
        st = self.tabs.get("settings")
        if st is not None and hasattr(st, "update_changed"):
            st.update_changed()

    def open_updates(self):
        self.wake_manual()
        self.show_tab("settings")
        st = self.tabs.get("settings")
        if st is not None and hasattr(st, "show_updates"):
            st.show_updates()

    def add_tab(self, key, widget):
        self.tabs[key] = widget

    def show_tab(self, key):
        """While the window is open, a tab you leave stays laid out under the one you go to, which is raised:
        un-mapping and re-mapping a tab's hundreds of widgets was most of the cost of switching back and forth.
        A tab underneath is marked `_hidden_tab` (so `widgets.shown()` - refreshes, animations - treats it as
        hidden) and pinned at its size (`_pin`). When the window hides, or a resize starts, the tabs underneath
        are taken down (`_unstack_hidden`): opening the window maps one tab, as before."""
        if key == self.current_tab or key not in self.tabs:
            return
        old = self.tabs.get(self.current_tab)
        if old is not None:
            old._hidden_tab = True
            self._pin(old)
            try:
                f = self.root.focus_get()
                if f is not None and str(f).startswith(str(old)):
                    self.root.focus_set()                 # typing must not land in a tab you cannot see
            except (KeyError, tk.TclError):
                pass
        self.current_tab = key
        w = self.tabs[key]
        w._hidden_tab = False
        w.place(x=0, y=0, relwidth=1, relheight=1, width=0, height=0)     # follows the window again
        w._stacked = True
        w.lift()
        if hasattr(self.tabs[key], "on_show"):
            self.tabs[key].on_show()
        if key not in ("cards", "scry"):
            self.flyout.collapse_quietly()
        if key != "price" and self.market is not None:
            self.market.collapse_quietly()
        if key != "atlas" and self.__dict__.get("atlas_panel") is not None:
            self.atlas_panel.collapse_quietly()
        self.cfg["last_tab"] = key
        if self.tabbar.current != key:
            self.tabbar.select(key, notify=False)

    def start(self):
        self.show_tab(self.cfg.get("last_tab") if self.cfg.get("last_tab") in self.tabs else "price")
        self.tabbar.select(self.current_tab, notify=False)
        self.root.after(600, self._prewarm, [k for k in self.tabs if k != self.current_tab])

    def _pin(self, w):
        """A tab underneath keeps a fixed size (the content area's now) instead of following the window."""
        try:
            cw, ch = self.content.winfo_width(), self.content.winfo_height()
        except tk.TclError:
            return
        if cw > 1 and ch > 1:
            w.place(x=0, y=0, relwidth=0, relheight=0, width=cw, height=ch)
        else:
            w.place(x=0, y=0, relwidth=1, relheight=1, width=0, height=0)

    def _unstack_hidden(self):
        for k, w in self.tabs.items():
            if k != self.current_tab and w.__dict__.get("_stacked"):
                w.place_forget()
                w._stacked = False

    def _prewarm(self, keys):
        """After start-up, lay out each other tab once underneath the current one (one per idle moment) so its
        glass faces are drawn and cached before the first click, then take it down again: the first visit of a
        tab only maps its widgets and fills in its data. A tab already shown meanwhile is skipped."""
        while keys:
            w = self.tabs.get(keys.pop(0))
            if w is None or w.__dict__.get("_stacked"):
                continue
            w._hidden_tab = True
            self._pin(w)
            w._stacked = True
            cur = self.tabs.get(self.current_tab)
            if cur is not None:
                w.lower(cur)
            try:
                self.root.update_idletasks()
            except tk.TclError:
                return
            self.root.after(150, self._prewarm_done, w, keys)       # its <Configure> -> face draws run meanwhile
            return

    def _prewarm_done(self, w, keys):
        if self.tabs.get(self.current_tab) is not w and w.__dict__.get("_stacked"):
            w.place_forget()
            w._stacked = False
        if keys:
            self.root.after(60, self._prewarm, keys)

    # -- thread-safe bridge for the engine ------------------------------------------------------------
    def post(self, fn, *args):
        """Thread-safe: queue a call for the Tk thread (Tk itself is not thread-safe)."""
        self._q.append((fn, args))

    def _drain(self):
        t0 = time.time()
        try:
            while self._q and time.time() - t0 < 0.012:
                fn, args = self._q.popleft()
                try:
                    fn(*args)
                except Exception:
                    log.exception("UI task %s failed", getattr(fn, "__name__", fn))
        finally:
            if not self._quitting:
                self.root.after(10 if self._q else 25, self._drain)

    def status(self, text, level="info"):
        def do():
            col = LEVEL_COLORS.get(level, T.MUTED)
            self.foot_dot.configure(fg=col)
            self.foot_text.configure(text=text)
            self.header.set_status(text if level != "ok" else "Ready", col)
        self.post(do)

    def set_timing(self, text):
        self.timing_text.configure(text=text)

    def set_league(self, league):
        self.post(self.header.set_league, league)

    def economy_updated(self):
        for key in ("economy", "cards", "scry", "atlas", "regex"):
            t = self.tabs.get(key)
            if t and hasattr(t, "data_updated"):
                t.data_updated()
        self.flyout.refresh()

    def history_updated(self):
        t = self.tabs.get("history")
        if t:
            t.data_updated()

    # price-tab passthroughs
    def _price(self):
        return self.tabs["price"]

    def _stale(self, state):
        """A check that a newer one replaced (both can run: a slow search never blocks the next hotkey): its later
        steps are dropped, so they never overwrite the newer item in the window, the bubble or the status line."""
        cur = getattr(self.engine, "state", None) if self.engine is not None else None
        return state is not None and cur is not None and state is not cur

    def _to_bubble(self, state, res=None, error=None):
        """A quick check (or its later steps) also goes to the bubble while it is showing."""
        if state is None or state.get("quick"):
            self.quick.update(state, res, error)

    def quick_start(self, cursor):
        if self.visible and not self.locked:
            self.hide()                                   # a quick check replaces a transient window
        self.quick.start(cursor)

    def escape(self):
        """The hide key: the bubble first, then the window."""
        if self.quick.visible:
            self.quick.hide()
        elif self.visible:
            self.hide()

    def price_error(self, msg):
        self._price().show_error(msg)
        self.show_tab("price")
        self.status("Could not read the item", "error")
        if self.quick.visible:
            self.quick.update(None, error=msg)

    def price_show_item(self, state):
        self.show_tab("price")
        self._price().show_item(state)
        self.timing_text.configure(text=state.get("timing", ""))
        self._to_bubble(state)

    def price_show_unid(self, state):
        if self._stale(state):
            return
        self._price().show_unid(state)
        self.status("Unidentified unique - pick which one it is", "info")
        self._to_bubble(state)

    def price_show_ninja(self, state):
        if self._stale(state):
            return
        self._price().show_ninja(state)
        self._to_bubble(state)

    def price_searching(self, state):
        if self._stale(state):
            return
        self._price().show_searching(state)
        self.status("Searching trade...", "busy")

    def price_show_results(self, state, res):
        if self._stale(state):
            return
        self._price().show_results(state, res)
        self._to_bubble(state, res)
        val = res.get("valuation")
        if val:
            from ..trade import fmt_price
            self.status(f"{fmt_price(val['realistic'], res.get('div_rate'))} \u00b7 {res.get('total', 0)} listed", "ok")
        else:
            self.status(f"{res.get('total', 0)} listed", "ok")

    def price_search_error(self, state, msg):
        if self._stale(state):
            return
        self._price().show_search_error(msg)
        self._to_bubble(state, error=msg)
        self.status("Search failed", "error")

    # -- visibility / placement --------------------------------------------------------------------------------
    def monitor_rect(self):
        if self.last_mon:
            return self.last_mon
        return {"left": 0, "top": 0, "width": self.root.winfo_screenwidth(), "height": self.root.winfo_screenheight()}

    def _size(self, mon):
        w = int(self.cfg.get("win_w") or T.px(620))
        h = int(self.cfg.get("win_h") or T.px(860))
        return min(w, mon["width"] - 20), min(h, mon["height"] - 60)

    def _place_default(self):
        mon = self.monitor_rect()
        w, h = self._size(mon)
        self.root.geometry(f"{w}x{h}+{mon['left'] + mon['width'] - w - 24}+{mon['top'] + 40}")

    def place_near(self, cursor, mon):
        mon = mon or self.monitor_rect()
        self.last_mon = mon
        w, h = self._size(mon)
        if self.cfg.get("near_cursor", True) and cursor:
            right_half = cursor[0] > mon["left"] + mon["width"] / 2
            x = cursor[0] - w - 48 if right_half else cursor[0] + 48
            y = cursor[1] - h // 3
        else:
            x, y = self.root.winfo_x(), self.root.winfo_y()
        x = int(min(max(x, mon["left"] + 8), mon["left"] + mon["width"] - w - 8))
        y = int(min(max(y, mon["top"] + 8), mon["top"] + mon["height"] - h - 8))
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.sync_panels()

    def sync_panels(self):
        """Keep the side panels glued to the overlay after it moved or changed size."""
        self.flyout.sync()
        if self.market is not None:
            self.market.sync()
        if self.__dict__.get("atlas_panel") is not None:
            self.atlas_panel.sync()

    def wake(self, cursor=None, mon=None, locked=False):
        if self.quick.visible:
            self.quick.hide()                             # the window replaces the bubble
        self._wake_time = time.time()
        self._anchor = cursor
        self._entered = False
        self.set_locked(locked)
        self._click_away = bool(locked) and cursor is not None    # Ctrl+Alt+D: a click outside closes it
        self._mouse_was = True                                    # a button held at the hotkey is no click
        if cursor:
            self.place_near(cursor, mon)
        self.root.deiconify()
        self.root.attributes("-topmost", True)
        self.root.lift()
        self.visible = True
        if self.market is not None and self.current_tab == "price":
            self.market.reopen()
        if self.__dict__.get("atlas_panel") is not None and self.current_tab == "atlas":
            self.atlas_panel.reopen()
        if self.cfg.get("no_focus_steal", True) and not self._text_mode:
            winutil.set_noactivate(self.root, True)

    def set_locked(self, on):
        """Pinned windows never close by themselves; the footer label shows the state and toggles it on click."""
        self.locked = bool(on)
        self._click_away = False                  # pinned / moved by hand: it stays until you close it
        if self.locked:
            self.lock_text.configure(text="● PINNED · Esc closes", fg=T.GOLD)
        else:
            self.lock_text.configure(text="○ pin", fg=T.DIM)

    def wake_manual(self):
        self.wake(None, None, True)             # opened by hand: stay open

    def hide(self, *_):
        self.end_text()
        self.root.withdraw()
        self._unstack_hidden()
        self.flyout.hide_now()
        if self.market is not None:
            self.market.hide_now(keep=True)
        if self.__dict__.get("atlas_panel") is not None:
            self.atlas_panel.hide_now(keep=True)
        self.visible = False

    def toggle(self):
        if self.root.winfo_viewable():
            self.hide()
        else:
            self.wake_manual()

    def restart(self, launch=None):
        """Start a fresh copy and quit (theme / UI scale are read once at start). The new copy waits for this one's
        single-instance lock (`--restarted`)."""
        import subprocess
        save_config(self.cfg)
        cmd = winutil.restart_command()
        try:
            if launch:
                launch(cmd)
            else:
                flags = 0x00000008 | 0x00000200 if winutil.IS_WIN else 0   # DETACHED_PROCESS | NEW_PROCESS_GROUP
                subprocess.Popen(cmd, creationflags=flags, close_fds=True)
        except Exception as exc:
            log.error("restart failed: %s", exc)
            return False
        self.quit()
        return True

    def quit(self):
        """Safe from any thread (tray, hotkey, header button)."""
        self.post(self._quit_now)

    def _quit_now(self):
        if self._quitting:
            return
        self._quitting = True
        log.info("quitting")
        if self.updater:
            self.updater.stop()
        try:
            self.cfg["win_w"], self.cfg["win_h"] = self.root.winfo_width(), self.root.winfo_height()
        except Exception:
            pass
        try:
            save_config(self.cfg)
        except Exception:
            pass
        for fn in list(self.on_quit):
            try:
                fn()
            except Exception:
                pass
        try:
            if self.engine:
                self.engine.ninja.stop()
        except Exception:
            pass
        killer = threading.Timer(2.0, lambda: os._exit(0))     # never leave a zombie process behind
        killer.daemon = True
        killer.start()
        try:
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass

    # -- drag / resize ----------------------------------------------------------------------------------------------
    def limit_view(self, st):
        """-> (show, fraction, colour, text) for the trade-limit bar."""
        if st["wait"] > 0:
            return True, 1.0, T.CORAL, f"trade limit - wait {int(st['wait'] + 0.99)}s"
        if st["usage"] <= 0 or not st["max"]:
            return False, 0.0, T.DIM, ""
        u = st["usage"]
        col = T.EMERALD if u < 0.5 else (T.AMBER if u < 0.85 else T.CORAL)
        per = st["period"]
        span = f"{per}s" if per < 120 else f"{per // 60}m"
        return True, u, col, f"trade {st['hits']}/{st['max']} per {span}"

    def _limit_refresh(self):
        from .. import trade as _trade
        show, frac, col, text = self.limit_view(_trade.LIMITER.status())
        if show:
            if not self.limit_box.winfo_ismapped():
                self.limit_box.pack(side="right", padx=6, before=self.timing_text)
            c = self.limit_bar
            c.delete("all")
            c.create_rectangle(0, 0, 54, 6, fill=T.GLASS3, outline="")
            c.create_rectangle(0, 0, max(2, int(54 * frac)), 6, fill=col, outline="")
            self.limit_text.configure(text=text, fg=col if frac >= 0.5 else T.DIM)
        elif self.limit_box.winfo_ismapped():
            self.limit_box.pack_forget()
        if self._limit_job:
            self.root.after_cancel(self._limit_job)
            self._limit_job = None
        if show:                                       # windows drain over time; nothing runs once the bar is gone
            self._limit_job = self.root.after(1000, self._limit_refresh)

    def _drag_start(self, e):
        on_button = self.header._zone(e.x, e.y) is not None
        self._drag = None if on_button else (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())
        if self._drag:
            self.set_locked(True)                       # you moved it by hand: it should stay
            self._drag_glass(True)

    def _drag_move(self, e):
        """Mouse moves arrive faster than the window can repaint: keep the latest and move once per idle turn."""
        if getattr(self, "_drag", None):
            self._drag_to = (e.x_root - self._drag[0], e.y_root - self._drag[1])
            if not self.__dict__.get("_drag_job"):
                self._drag_job = self.root.after_idle(self._drag_apply)

    def _drag_apply(self):
        self._drag_job = None
        to = self.__dict__.get("_drag_to")
        if to:
            self.root.geometry(f"+{to[0]}+{to[1]}")
            self.sync_panels()

    def _drag_end(self, _e=None):
        if getattr(self, "_drag", None):
            job = self.__dict__.get("_drag_job")
            if job:
                self.root.after_cancel(job)
            self._drag_apply()                           # the last position, then the glass back
            self._drag = None
            self._drag_glass(False)

    def _drag_glass(self, moving):
        """Windows 10: acrylic glass lags while the window moves - plain blur on the overlay and the open side
        panels while dragging (winutil.drag_glass)."""
        if not T.GLASS_ON:
            return
        tint = glass_tint(self.cfg)
        wins = [self.root] + [p.win for p in (self.flyout, self.market, self.__dict__.get("atlas_panel"))
                              if p is not None and getattr(p, "win", None) is not None]
        for w in wins:
            try:
                winutil.drag_glass(w, tint, moving)
            except Exception:
                pass

    def _rs_start(self, e):
        self._unstack_hidden()                            # only the tab you see follows the new size
        self._rs = (e.x_root, e.y_root, self.root.winfo_width(), self.root.winfo_height())

    def _rs_move(self, e):
        x0, y0, w0, h0 = self._rs
        w = max(T.px(self.MIN_W), w0 + e.x_root - x0)
        h = max(T.px(self.MIN_H), h0 + e.y_root - y0)
        self.root.geometry(f"{w}x{h}")
        self.cfg["win_w"], self.cfg["win_h"] = w, h
        self.sync_panels()

    # -- keyboard focus only while typing ---------------------------------------------------------------------------
    def bind_entry(self, entry):
        entry.bind("<Button-1>", lambda e: self.begin_text(), add="+")
        entry.bind("<FocusOut>", lambda e: self.end_text(), add="+")
        entry.bind("<Return>", lambda e: (self.end_text(), self.root.focus_set()), add="+")

    def begin_text(self):
        # typing: the window cannot close while text mode is on (see _poll_leave), but it is not pinned for good -
        # once the cursor leaves it, it closes like any other transient window
        if self.cfg.get("no_focus_steal", True) and not self._text_mode:
            self._prev_fg = winutil.foreground_window()       # the game, to give focus back afterwards
            self._text_mode = True
            winutil.set_noactivate(self.root, False, toolwindow=True)
            winutil.focus_window(self.root)

    def end_text(self):
        if self._text_mode:
            self._text_mode = False
            if self.cfg.get("no_focus_steal", True):
                winutil.set_noactivate(self.root, True)
                winutil.restore_foreground(getattr(self, "_prev_fg", 0))    # the check key must reach the game again

    # -- global behaviours ---------------------------------------------------------------------------------------------
    def _on_wheel(self, e):
        try:
            w = self.root.winfo_containing(e.x_root, e.y_root)
        except (KeyError, tk.TclError):          # e.g. the open combobox list ("popdown") is under the cursor
            return
        while w is not None:
            fn = getattr(w, "on_wheel", None)
            if fn:
                fn(e.delta)
                return
            w = w.master

    def _poll_leave(self):
        """A transient window closes once the cursor strays (rules in leave.py). Holding Ctrl keeps it open."""
        try:
            if (self.visible and not self.locked and not self._text_mode
                    and time.time() - self._wake_time > 0.6 and not winutil.ctrl_held()):
                r = self.root
                rects = [(r.winfo_rootx(), r.winfo_rooty(), r.winfo_width(), r.winfo_height())]
                for panel in (self.flyout, self.market, self.__dict__.get("atlas_panel")):
                    rc = panel.rect() if panel is not None else None
                    if rc:
                        rects.append(rc)
                close, self._entered = leave.decide(winutil.cursor_pos(), rects, self._anchor,
                                                    float(self.cfg.get("leave_margin", 70)), self._entered)
                if close:
                    self.hide()
            elif self.visible and self.locked and self.__dict__.get("_click_away") and not self._text_mode:
                self._poll_click_away()
        except Exception:
            log.exception("leave poll failed")
        finally:
            if not self._quitting:
                self.root.after(80, self._poll_leave)

    def _panel_rects(self):
        r = self.root
        rects = [(r.winfo_rootx(), r.winfo_rooty(), r.winfo_width(), r.winfo_height())]
        for panel in (self.flyout, self.market, self.__dict__.get("atlas_panel")):
            rc = panel.rect() if panel is not None else None
            if rc:
                rects.append(rc)
        return rects

    def _poll_click_away(self):
        """A Ctrl+Alt+D window: stays when the cursor wanders, closes on a click outside it (leave.clicked_away)."""
        down = winutil.key_down(winutil.VK_LBUTTON) or winutil.key_down(winutil.VK_RBUTTON)
        was, self._mouse_was = self.__dict__.get("_mouse_was", True), down
        if time.time() - self._wake_time < 0.4:
            return
        cur = winutil.cursor_pos()
        try:
            ours = self.root.winfo_containing(*cur) is not None
        except (KeyError, tk.TclError):
            ours = True                           # e.g. an open drop-down list
        if leave.clicked_away(cur, self._panel_rects(), down, was, ours):
            self.hide()

    def _global_motion(self, e):
        """Cursor motion over the overlay (kept as a hook; the tab bar no longer reacts to it)."""
        now = time.time()
        if now - self._last_motion < 0.016:
            return
        self._last_motion = now
        try:
            x = e.x_root - self.root.winfo_rootx()
            w = max(self.root.winfo_width(), 1)
            if not (getattr(e.widget, "master", None) is self.tabbar or e.widget is self.tabbar):
                self.tabbar.cursor_moved(min(max(x / w, 0.0), 1.0), x, 0.35)
        except Exception:
            pass

    def _on_shine(self, frac):
        """The header's reflection is sweeping across: every visible graph glints as it passes."""
        self.tabbar.shine_passed(frac)
        for g in list(self.anim.graphs):
            try:
                g.shine(frac)
            except Exception:
                pass

    def _pulse_border(self, now):
        if not self.visible or not self.anim.enabled:
            return
        self._pulse_n = getattr(self, "_pulse_n", 0) + 1
        if self._pulse_n % 4:                      # ~8 fps is plenty for a slow glow
            return
        t = 0.5 + 0.5 * math.sin(now * 0.9)
        col = T.blend(T.EDGE, T.EDGE_GLOW, 0.22 + 0.22 * t)
        try:
            self.root.configure(bg=col)
        except tk.TclError:
            pass

    def run(self):
        try:
            self.root.mainloop()
        finally:
            os._exit(0)
