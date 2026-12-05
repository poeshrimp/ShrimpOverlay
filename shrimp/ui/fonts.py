"""Typefaces: register the fonts shipped in assets/fonts (and any the user drops in) and pick what is installed.

* The interface uses the system sans (Segoe UI on Windows).
* Item names and headings use a small-caps serif. Path of Exile's own typeface is Fontin - if you have
  "Fontin SmallCaps" installed (it is free from exljbris / Font Squirrel) it is used automatically, and so is a
  .ttf / .otf placed in assets/fonts or %LOCALAPPDATA%\\ShrimpOverlay-POE1\\fonts. Otherwise the bundled
  Alegreya SC (SIL Open Font License) is used.
"""
from __future__ import annotations

import os
import sys

from ..config import TMP, log
from . import theme as T

ASSET_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "assets", "fonts")
if getattr(sys, "frozen", False):                                     # PyInstaller one-file build
    ASSET_DIR = os.path.join(getattr(sys, "_MEIPASS", ""), "assets", "fonts")
USER_DIR = os.path.join(TMP, "fonts")

UI_CANDIDATES = ("Segoe UI", "Inter", "Open Sans", "Noto Sans", "DejaVu Sans", "Helvetica", "Arial")
DISPLAY_CANDIDATES = ("Fontin SmallCaps", "Fontin Sans SmallCaps", "Alegreya SC")
MONO_CANDIDATES = ("Cascadia Mono", "Consolas", "DejaVu Sans Mono", "Courier New")

FR_PRIVATE = 0x10


def font_files() -> list[str]:
    out = []
    for d in (ASSET_DIR, USER_DIR):
        try:
            for name in sorted(os.listdir(d)):
                if name.lower().endswith((".ttf", ".otf")):
                    out.append(os.path.join(d, name))
        except OSError:
            pass
    return out


def register() -> list[str]:
    """Make the font files visible to this process only (Windows: AddFontResourceEx FR_PRIVATE).
    Must run before Tk creates its first font. Elsewhere it does nothing - the system font config decides."""
    loaded = []
    if sys.platform != "win32":
        return loaded
    try:
        import ctypes
        add = ctypes.windll.gdi32.AddFontResourceExW
        add.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
        for path in font_files():
            if add(path, FR_PRIVATE, None):
                loaded.append(path)
    except Exception as exc:
        log.info("font registration failed: %s", exc)
    return loaded


def pick(candidates, installed, fallback):
    """First candidate present in `installed` (case-insensitive), else `fallback`."""
    have = {f.lower(): f for f in installed}
    for c in candidates:
        if c.lower() in have:
            return have[c.lower()]
    return fallback


def resolve(root=None, installed=None):
    """Set theme.FONT / DISPLAY / MONO to families that exist. Safe to call without a Tk root (keeps defaults)."""
    if installed is None:
        try:
            import tkinter.font as tkfont
            installed = list(tkfont.families(root))
        except Exception:
            return
    T.FONT = pick(UI_CANDIDATES, installed, T.FONT)
    T.MONO = pick(MONO_CANDIDATES, installed, T.MONO)
    T.DISPLAY = pick(DISPLAY_CANDIDATES, installed, T.FONT)
    log.info("fonts: ui=%s display=%s mono=%s", T.FONT, T.DISPLAY, T.MONO)
