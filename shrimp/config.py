"""Paths, user config and logging. Pure stdlib; safe to import anywhere."""
from __future__ import annotations

import json
import logging
import logging.handlers
import os
import threading
from collections import deque

APP_NAME = "Shrimp Overlay"
APP_ID = "ShrimpOverlay-POE1"            # data folder name in %LOCALAPPDATA% (kept so settings survive)
VERSION = "1.13.18"
DISPLAY_VERSION = f"PoE1 v{VERSION}"
CONTACT = "community price-check overlay, not affiliated with GGG"
GITHUB_REPO = "poeshrimp/ShrimpOverlay"      # releases are published here (see RELEASING.md)

_BASE = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
TMP = os.path.join(_BASE, APP_ID)
os.makedirs(TMP, exist_ok=True)
CONFIG_PATH = os.path.join(TMP, "config.json")
LOG_PATH = os.path.join(TMP, "shrimp.log")


# -- Logging (file + in-memory ring shown in Settings > Diagnostics) ----------
log = logging.getLogger("shrimp")
log.setLevel(logging.DEBUG)
RING: deque = deque(maxlen=250)


class _RingHandler(logging.Handler):
    def emit(self, record):
        try:
            RING.append(self.format(record))
        except Exception:
            pass


if not log.handlers:
    _fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S")
    try:
        _fh = logging.handlers.RotatingFileHandler(
            LOG_PATH, maxBytes=600_000, backupCount=2, encoding="utf-8")
        _fh.setFormatter(_fmt)
        log.addHandler(_fh)
    except OSError:
        pass
    _rh = _RingHandler()
    _rh.setFormatter(_fmt)
    log.addHandler(_rh)

# -- Config -------------------------------------------------------------------
DEFAULT_CONFIG = {
    "config_version": 2,
    "league": None,              # null = auto-detect current challenge league
    "near_cursor": True,         # open next to the item you checked
    "animations": True,          # tab underline glide, graph draw-in, header reflection
    "window_alpha": 0.96,
    "no_focus_steal": True,      # overlay never takes keyboard focus from the game
    "auto_search_on_change": False,
    "listings_first": True,      # Price tab: listings right under the item, graph and filters below
    "listings_side": True,       # Price tab: listings, note and graph in a panel beside the overlay (ui/market_panel)
    "compact_filters": True,     # Price tab: only the filter row you work on shows its slider
    "trends_view": "movers",     # Trends tab: "movers" / "mechanics"
    "trends_period": "24h",
    "trends_min": "≥ 5c",
    "radar_watch": [],           # Market Radar: monitored items [{"type", "label", "chaos", "ts"}]
    "trends_mech_sort": "7d",
    "items_view": "corrupted",   # Items tab: uniques / corrupted / foulborn / vestigial / bases / dust
    "dust_sort": "per_chaos",    # Dust view: per_chaos / per_slot / dust
    "items_min": "≥ 10c",
    "listings_fetch": 10,        # 10 = one fetch call, 20 = two
    "collapse_listings": True,   # one listing per seller (a single price-fixer cannot fill the cheapest rows)
    "listed_within": "",
    "learn_filters": "normal",   # tick filters the way you usually do normal / careful / off         # "" = any time, else 1day / 3days / 1week / 2weeks / 1month / 2months
    "ninja_refresh_minutes": 60,
    "cards_view": "map",         # Div cards tab: "map" (value per map) or "card" (price list)
    "loot_filter_path": "",      # a .filter file for card colours; blank = the game's choice, else NeverSink's
    "card_flags": {},            # card key -> "out" | "in": manual outlier choices in the Div cards explorer
    "layout_grades": {},         # your own map layout grades {"Strand": "A"}
    "last_tab": "price",
    "leave_margin": 70,          # px the cursor may stray before a transient window closes
    "hotkeys": {
        "check": "ctrl+d",             # price check; window closes when the mouse moves away
        "check_locked": "ctrl+alt+d",  # price check; window stays until you close it
        "quick": "alt+d",              # quick price: a small bubble at the cursor, no window
        "web": "f6",
        "wiki": "alt+w",               # open the hovered item on the wiki
        "poedb": "alt+g",              # open the hovered item on poedb
        "refresh": "f8",
        "hideout": "f5",               # type /hideout into the game chat (only while the game is in front)
        "toggle": "f4",
        "hide": "esc",
        "quit": "ctrl+shift+q",
    },
    # chat macros: a hotkey types ONE command in the game chat (GGG: one action per key press). {last} = whoever
    # whispered you last. Empty key = off.
    "macros": [{"key": "", "command": "/dnd"}, {"key": "", "command": "/kingsmarch"},
               {"key": "", "command": "/invite {last}"}, {"key": "", "command": "/tradewith {last}"},
               {"key": "", "command": "@{last} thanks, good luck!"}, {"key": "", "command": "/exit"}],
    "theme": "gold",             # accent colours: gold / frost / ember / silver (ui/theme.py THEMES)
    "ui_scale": 1.0,             # text and control size, 0.9 - 2.5, on top of Windows' display scale
    "display_scale": 1.0,        # Windows' display scale the saved window size belongs to (ui.app.follow_display)
    "glass": True,               # frosted-glass window (Windows 10 1803+ / 11 with transparency effects on)
    "glass_darkness": 0.80,      # 0.4 (clear) .. 0.97 (nearly solid)
    "instant_only": True,        # price checks read instant buyouts only (whisper prices can be price-fixed)
    "trade_companion": False,    # pop-up for trade whispers (Client.txt); off on a new install, saved once turned on
    "client_log": "",            # path to Client.txt; empty = find it next to the running game
    "trade_replies": {"thanks": "@{name} thanks, good luck!", "busy": "@{name} busy, I'll invite you shortly",
                      "sold": "@{name} sorry, it's sold", "still": "@{name} is it still available?"},
    "regex_current": None,       # map regex tab: the picks in use ({"avoid", "want", "want_all", "mins"})
    "regex_presets": {},         # name -> saved picks
    "regex_hide_t17": False,
    "trade_pos": None,           # [x, y] of the trade pop-up once moved
    "suppress_check_key": False,
    "auto_update_check": True,   # ask GitHub at every start (and every few hours) whether a newer release exists
    "auto_install_updates": True,  # an update found at start-up installs itself (SHA-256 checked) and restarts the tool
    "update_last_check": 0,
}

_cfg_lock = threading.Lock()


def load_config() -> dict:
    cfg = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULT_CONFIG.items()}
    try:
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH, encoding="utf-8") as f:
                user = json.load(f)
            for k, v in user.items():
                if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                    cfg[k].update(v)
                else:
                    cfg[k] = v
        else:
            save_config(cfg)
    except Exception as exc:       # corrupt json etc. - keep defaults
        log.warning("config load failed: %s", exc)
    return cfg


def save_config(cfg: dict):
    tmp = CONFIG_PATH + ".tmp"
    with _cfg_lock:
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2)
            os.replace(tmp, CONFIG_PATH)
        except Exception as exc:
            log.warning("config save failed: %s", exc)
