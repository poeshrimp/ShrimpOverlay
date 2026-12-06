"""Shrimp Overlay - Path of Exile 1 price check overlay.

Run:  python shrimp_overlay.py          (no build step needed)
"""
import os
import sys
import threading
import traceback
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def main():
    from shrimp import clipboard, winutil
    from shrimp.config import APP_NAME, VERSION, load_config, log
    from shrimp.winutil import Debounce, HotkeyPoller

    log.info("%s %s starting (python %s)", APP_NAME, VERSION, sys.version.split()[0])
    sys.excepthook = lambda *a: log.error("uncaught:\n%s", "".join(traceback.format_exception(*a)))
    threading.excepthook = lambda a: log.error(
        "thread %s crashed:\n%s", getattr(a.thread, "name", "?"),
        "".join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)))
    cfg = load_config()
    # after "Restart now" (Settings > Appearance) the old copy is still quitting: wait for it, a few seconds at most
    if not winutil.single_instance(wait=10.0 if "--restarted" in sys.argv else 0.0):   # already running (probably in the tray)
        log.info("another copy is already running - exiting")
        return
    winutil.lower_priority()
    from shrimp.ui import theme                            # before any other UI module: they copy the palette
    theme.configure(bool(cfg.get("glass", True)) and winutil.glass_supported(), cfg.get("theme", "gold"))

    from shrimp.engine import Engine
    from shrimp.ui.app import App
    from shrimp.ui.tab_market import MarketTab
    from shrimp.ui.tab_misc import HistoryTab, SettingsTab
    from shrimp.ui.tab_price import PriceTab
    from shrimp.ui.tab_cards import DivCardTab
    from shrimp.ui.tab_trends import TrendsTab
    from shrimp.ui.tab_items import ItemsTab
    from shrimp.ui.tab_regex import RegexTab
    from shrimp.ui.tab_atlas import AtlasTab

    app = App(cfg)
    engine = Engine(cfg, app)
    app.engine = engine
    host = app.content
    app.add_tab("price", PriceTab(app, host))
    app.add_tab("economy", MarketTab(app, host, "economy"))
    app.add_tab("trends", TrendsTab(app, host))
    app.add_tab("items", ItemsTab(app, host))
    app.add_tab("cards", DivCardTab(app, host))
    app.add_tab("atlas", AtlasTab(app, host))
    app.add_tab("regex", RegexTab(app, host))
    from shrimp.ui.tab_live import LiveTab
    app.add_tab("live", LiveTab(app, host))
    app.add_tab("history", HistoryTab(app, host))
    app.add_tab("settings", SettingsTab(app, host))
    app.start()
    from shrimp.ui.trade_popup import TradeCompanion
    trade = app.trade = TradeCompanion(app)
    app.on_quit.append(trade.stop)

    # -- actions (every one is safe to call from any thread) --------------------------------------
    def run_check(locked=False):
        threading.Thread(target=engine.check, args=(locked,), daemon=True, name="check").start()

    def open_web():
        res = (engine.state or {}).get("result") or {}
        if res.get("url"):
            webbrowser.open(res["url"])

    actions = {
        # check: transient window.  If Alt happens to be down it is the locked variant (Ctrl+Alt+D).
        "check": lambda: run_check(winutil.key_down(winutil.VK_MENU)),
        "check_locked": lambda: run_check(True),
        "quick": lambda: threading.Thread(target=engine.check, kwargs={"quick": True}, daemon=True,
                                          name="quick").start(),
        "web": open_web,
        "wiki": lambda: threading.Thread(target=engine.open_reference, args=("wiki",), daemon=True).start(),
        "poedb": lambda: threading.Thread(target=engine.open_reference, args=("poedb",), daemon=True).start(),
        "toggle": lambda: app.post(app.toggle),
        "refresh": engine.reload_catalogues,
        "hideout": lambda: threading.Thread(target=clipboard.chat_command, args=("/hideout",), daemon=True).start(),
        "hide": lambda: app.post(app.escape) if (app.visible or app.quick.visible) else None,
        "quit": app.quit,
    }

    # -- hotkeys: GetAsyncKeyState poller (+ a `keyboard` hook only to block the check key) ------------------
    debounce = Debounce(0.45)
    poller = HotkeyPoller()
    poller.start()
    app.poller = poller
    registered = []

    def fire(name):
        group = "check" if name in ("check", "check_locked", "quick") else ("lookup" if name in ("wiki", "poedb") else name)
        if debounce.ok(group):
            try:
                actions[name]()
            except Exception:
                log.exception("hotkey action %s failed", name)

    def apply_hotkeys():
        """Hotkeys are read by the GetAsyncKeyState poller, which is not in the input path. The `keyboard` library's
        low-level hook is only installed to block the check key from the game (cfg "suppress_check_key"): while a
        hook runs, every key in the game waits for Python, which made Ctrl / Alt lag whenever the overlay was busy."""
        notes = []
        keyboard = None
        if cfg.get("suppress_check_key"):
            try:
                import keyboard
            except Exception as exc:
                notes.append(f"keyboard library unavailable ({exc}); the check key cannot be blocked")
        try:
            import keyboard as kb
            for h in registered:
                try:
                    kb.remove_hotkey(h)
                except Exception:
                    pass
            if not keyboard and registered:
                kb.unhook_all()                                # setting switched off: no hook at all any more
        except Exception:
            pass
        registered.clear()
        winutil.KB_HOOK = False
        mapping = {}
        for k in [k for k in actions if k.startswith("macro")]:
            del actions[k]
        bindings = list(cfg["hotkeys"].items())
        for i, m in enumerate(cfg.get("macros") or []):
            if (m.get("key") or "").strip() and (m.get("command") or "").strip():
                actions[f"macro{i}"] = lambda text=m["command"]: trade.run_macro(text)
                bindings.append((f"macro{i}", m["key"].strip().lower()))
        for name, spec in bindings:
            if name not in actions or not spec:
                continue
            if winutil.IS_WIN and winutil.parse_hotkey(spec) is None:
                notes.append(f"{name}={spec}: key name not understood")
            mapping[name] = (spec, lambda n=name: fire(n))
            if keyboard and name in winutil.hooked_hotkeys(cfg, [name]):
                try:
                    registered.append(keyboard.add_hotkey(spec, lambda n=name: fire(n), suppress=True))
                    winutil.KB_HOOK = True
                except Exception as exc:
                    notes.append(f"{name}={spec}: {exc}")
        poller.set_bindings(mapping)
        log.info("hotkeys: %s", {k: v[0] for k, v in mapping.items()})
        return "; ".join(notes)

    def unhook():
        poller.stop()
        if winutil.KB_HOOK:
            try:
                import keyboard
                keyboard.unhook_all()
            except Exception:
                pass

    app.apply_hotkeys = apply_hotkeys
    app.on_quit.append(unhook)
    app.on_quit.append(lambda: engine.learner.commit() and engine.learner.save())
    note = apply_hotkeys()
    if note:
        log.warning(note)

    # -- tray icon ----------------------------------------------------------------------------------------------
    def start_tray():
        try:
            import pystray
            from PIL import Image, ImageDraw
        except Exception as exc:
            log.info("tray icon unavailable: %s", exc)
            return
        try:
            from shrimp.ui import gfx
            img = gfx.tray_img()                           # the shrimp, as on the exe and the window
            if img is None:
                img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
                d = ImageDraw.Draw(img)
                d.ellipse((4, 4, 60, 60), fill=(16, 24, 38, 255), outline=(232, 200, 121, 255), width=4)

            def show(icon=None, item=None):
                app.post(app.wake_manual)

            def hide(icon=None, item=None):
                app.post(app.hide)

            def quit_(icon=None, item=None):
                app.quit()

            icon = pystray.Icon("ShrimpOverlay", img, "Shrimp Overlay", pystray.Menu(
                pystray.MenuItem("Show overlay", show, default=True),
                pystray.MenuItem("Hide overlay", hide),
                pystray.MenuItem("Quit", quit_)))
            icon.run_detached()
            app.on_quit.append(lambda: icon.stop())
        except Exception:
            log.exception("tray icon failed")

    start_tray()
    if getattr(sys, "frozen", False) and cfg.get("icon_refreshed") != VERSION:   # once per version: Explorer drops
        winutil.refresh_shell_icon(sys.executable)                                # an old cached exe icon
        cfg["icon_refreshed"] = VERSION
        from shrimp.config import save_config
        save_config(cfg)
    msg = trade.start()
    log.info("trade companion: %s", msg)
    app.tabs["settings"].trade_status.configure(text=msg)
    engine.init_async()
    from shrimp.updater import Updater, clean_old_downloads
    app.updater = Updater(cfg, on_change=lambda: app.post(app.update_changed))
    clean_old_downloads()
    app.updater.start_background(quit_app=lambda: app.post(app.quit))
    app.run()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        tb = traceback.format_exc()
        try:
            from shrimp.config import LOG_PATH, log
            log.error("fatal:\n%s", tb)
        except Exception:
            LOG_PATH = "?"
        try:
            import tkinter
            from tkinter import messagebox
            r = tkinter.Tk()
            r.withdraw()
            messagebox.showerror("Shrimp Overlay crashed", f"{tb[-900:]}\n\nLog: {LOG_PATH}")
        except Exception:
            print(tb)
        sys.exit(1)
