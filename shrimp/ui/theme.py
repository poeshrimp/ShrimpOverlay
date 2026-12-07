"""Palette, typefaces and small colour/maths helpers (no tkinter import here).

The look: warm obsidian surfaces, hairline borders and a single gold accent. Colour is used sparingly -
gold for prices and the active state, green / red for direction, the item's own rarity colour for names.
"""
from __future__ import annotations

import math

# -- surfaces (darkest -> lightest) ------------------------------------------------------------
BG = "#0b0a09"          # window base / outer edge
GLASS = "#12100e"       # panel
GLASS2 = "#1a1714"      # raised card / input
GLASS3 = "#241f1a"      # hover
EDGE = "#2e2822"        # hairline border
EDGE_GLOW = "#8f7138"   # the window border breathes toward this

RADIUS = 10             # card corners
SCALE = 1.0             # the size everything is drawn at: UI scale x Windows' display scale; px() follows it
SCALES = (0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0, 2.5)
SCREEN = 1.0            # Windows' display scale (winutil.display_scale), under the UI scale (DISPLAY is a font)


def set_scale(v, display=1.0) -> None:
    """v = the UI scale picked in Settings; display = Windows' display scale (150% on most 4K screens)."""
    global SCALE, SCREEN
    try:
        v = float(v)
    except (TypeError, ValueError):
        v = 1.0
    try:
        display = float(display)
    except (TypeError, ValueError):
        display = 1.0
    SCREEN = min(max(display, 1.0), 4.0)
    SCALE = min(max(v, 0.75), 2.5) * SCREEN


def px(n: float) -> int:
    """A size in pixels at the current UI scale."""
    return int(round(n * SCALE))
GLASS_ON = False        # True once configure(glass=True) ran: panels are see-through frosted glass


# -- themes: one accent (and surfaces tinted toward it); everything else is shared ----------------------------------
# "solid" / "glass": BG, GLASS, GLASS2, GLASS3, EDGE (glass: BG and GLASS are black, Windows draws the blur there).
# "tint": the frosted backdrop's colour (0xBBGGRR, Windows' order). "fix": shared colours a theme moves out of the accent's way (the frost accent sits where cyan was ...).
THEMES = {
    "gold": {"label": "Liquid gold", "accent": ("#d9b36a", "#efd08a", "#a07f3c", "#8f7138"),
             "solid": ("#0b0a09", "#12100e", "#1a1714", "#241f1a", "#2e2822"),
             "glass": ("#1d1915", "#2b251f", "#3b332b"),
             "text": ("#ece4d4", "#9a9082", "#70685b"), "tint": 0x0B0908},
    "frost": {"label": "Frost", "accent": ("#9cc4ea", "#c4dcf4", "#5f88ae", "#4f7393"),
              "solid": ("#090a0c", "#0f1114", "#161a1f", "#1f252c", "#29313a"),
              "glass": ("#161b21", "#212831", "#313b46"),
              "text": ("#e3e8ee", "#8d96a1", "#646d78"), "fix": {"CYAN": "#6fd3c3"}, "tint": 0x0F0A07},
    "ember": {"label": "Ember", "accent": ("#e0a060", "#f2c08e", "#a66a38", "#8f5a30"),
              "solid": ("#0c0908", "#140f0d", "#1c1513", "#271d1a", "#332622"),
              "glass": ("#1f1714", "#2d211d", "#3e2d27"),
              "text": ("#eee2da", "#9e8e85", "#74655d"), "fix": {"AMBER": "#e6c75a"}, "tint": 0x06080D},
    "silver": {"label": "Silver", "accent": ("#c9ced6", "#eceef1", "#8a9099", "#6f747b"),
               "solid": ("#0a0a0b", "#111112", "#18191b", "#222326", "#2c2d31"),
               "glass": ("#1a1b1d", "#26272a", "#36373b"),
               "text": ("#e8e8ea", "#95969b", "#6b6c71"), "tint": 0x0A0A0A},
}
THEME = "gold"


def configure(glass: bool, theme: str | None = None) -> None:
    """Pick the palette before any UI module is imported (gfx copies colours at import time).
    Glass: the window's base draws pure black, which Windows replaces with the blurred, tinted backdrop; cards and
    controls are lighter tones that sit on it like brighter glass. Off: the solid obsidian look.
    `theme`: a key of THEMES (unknown = gold)."""
    global BG, GLASS, GLASS2, GLASS3, EDGE, GLASS_ON, THEME, GOLD, GOLD_HI, GOLD_LO, EDGE_GLOW, TEXT, MUTED, DIM
    THEME = theme if theme in THEMES else "gold"
    th = THEMES[THEME]
    GLASS_ON = bool(glass)
    if GLASS_ON:
        BG, GLASS = "#000000", "#000000"
        GLASS2, GLASS3, EDGE = th["glass"]
    else:
        BG, GLASS, GLASS2, GLASS3, EDGE = th["solid"]
    GOLD, GOLD_HI, GOLD_LO, EDGE_GLOW = th["accent"]
    TEXT, MUTED, DIM = th["text"]
    g = globals()
    for k, v in _SHARED.items():
        g[k] = th.get("fix", {}).get(k, v)


# -- text ---------------------------------------------------------------------------------------
TEXT = "#ece4d4"
MUTED = "#9a9082"
DIM = "#70685b"

# -- accents ------------------------------------------------------------------------------------
GOLD = "#d9b36a"        # prices, active tab, primary button
GOLD_HI = "#efd08a"
GOLD_LO = "#a07f3c"
EMERALD = "#5fd08a"
CORAL = "#f0716f"
CYAN = "#7cc4e4"        # links and "computed" values
VIOLET = "#a98bdc"
AMBER = "#e8a257"
_SHARED = {"CYAN": CYAN, "AMBER": AMBER}       # what a theme's "fix" may move

# -- typefaces (fonts.resolve() swaps in what is actually installed) -----------------------------
FONT = "Segoe UI"        # interface
DISPLAY = "Alegreya SC"  # item names and headings (small caps, close in spirit to the game's Fontin)
MONO = "Consolas"

# -- Path of Exile colours ----------------------------------------------------------------------
# Item names use the game's own rarity colours. The unique orange is the game's #af6025 lifted a touch so it
# stays readable at small sizes on a dark panel.
RARITY = {"normal": "#c8c8c8", "magic": "#8888ff", "rare": "#ffff77", "unique": "#c4712a",
          "gem": "#1ba29b", "currency": "#aa9e82", "card": "#0ebaff"}
# modifier lines, as the in-game tooltip colours them
MOD_COLORS = {"explicit": "#8888ff", "implicit": "#8888ff", "crafted": "#b4b4ff", "enchant": "#b4b4ff",
              "fractured": "#a29162", "veiled": "#a9a0e8", "scourge": "#ff6e4a", "rune": "#b4b4ff"}
FLAG_COLORS = {"corrupted": "#e0554f", "mirrored": "#7cc4e4", "synthesised": "#8ec7a8", "fractured": "#a29162"}


def rarity_color(rarity: str | None, category: str | None = None) -> str:
    """Colour of an item name: its rarity, with gems / currency / cards keeping their own."""
    rar = (rarity or "").lower()
    cat = (category or "").lower()
    if cat == "gems" or rar == "gem":
        return RARITY["gem"]
    if cat == "cards" or rar in ("card", "divination card"):
        return RARITY["card"]
    if cat == "currency" or rar == "currency":
        return RARITY["currency"]
    return RARITY.get(rar, TEXT)


def rgb(c: str):
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def blend(a: str, b: str, t: float) -> str:
    """Mix colour a toward b by t (0 -> a, 1 -> b)."""
    t = max(0.0, min(1.0, t))
    ra, ga, ba = rgb(a)
    rb, gb, bb = rgb(b)
    return "#%02x%02x%02x" % (round(ra + (rb - ra) * t), round(ga + (gb - ga) * t), round(ba + (bb - ba) * t))


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 0.5 - 0.5 * math.cos(math.pi * t)


def fmt_chaos(v: float) -> str:
    if v is None:
        return "-"
    if v >= 1000:
        return f"{v:,.0f}c"
    if v >= 100:
        return f"{v:.0f}c"
    if v >= 10:
        return f"{v:.1f}c"
    return f"{v:.2f}c"


def fmt_pct(p: float | None) -> str:
    if p is None:
        return "-"
    return f"{'+' if p >= 0 else ''}{p:.1f}%"


def trend_color(change: float | None) -> str:
    if change is None:
        return MUTED
    return EMERALD if change >= 0 else CORAL


def fmt_amount(v, divine=False):
    """Plain number for a price shown next to a currency icon (no 'c' / 'd' suffix)."""
    if v is None:
        return "-"
    if divine:
        if v >= 100:
            return f"{v:,.0f}"
        if v >= 10:
            return f"{v:.1f}"
        if v >= 1:
            return f"{v:.2f}"
        return f"{v:.3f}"
    if v >= 1000:
        return f"{v:,.0f}"
    if v >= 100:
        return f"{v:.0f}"
    if v >= 10:
        return f"{v:.1f}"
    return f"{v:.2f}"


def keycaps(spec: str) -> list[str]:
    """'ctrl+alt+d' -> ['Ctrl', 'Alt', 'D'] - how a hotkey is written on the little key labels."""
    names = {"ctrl": "Ctrl", "control": "Ctrl", "alt": "Alt", "shift": "Shift", "esc": "Esc", "escape": "Esc",
             "space": "Space", "enter": "Enter", "tab": "Tab"}
    out = []
    for part in (spec or "").replace(" ", "").split("+"):
        if not part:
            continue
        low = part.lower()
        if low in names:
            out.append(names[low])
        elif len(part) == 1 or (low.startswith("f") and low[1:].isdigit()):
            out.append(part.upper())
        else:
            out.append(part.title())
    return out
