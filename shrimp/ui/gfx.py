"""Anti-aliased control graphics (PIL, supersampled) - the flat "obsidian and gold" look.

Tk draws flat, jagged shapes. Every control here is rendered at 3x and filtered down, so edges, borders and
gradients are clean. Functions return RGBA images at final size; the Tk side (fx.py) just displays them.
Pure PIL: unit-testable and previewable without a window.

Look: near-black surfaces, a one-pixel warm border that turns gold under the cursor, a restrained gold
gradient for the primary action, and nothing that moves unless you are interacting with it.
"""
from __future__ import annotations

import math
import os
import sys
from collections import OrderedDict

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from . import theme as T

S = 3                                     # supersampling factor


# -- colour helpers ---------------------------------------------------------------------------
def rgb(c):
    if isinstance(c, tuple):
        return c[:3]
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def mix(a, b, t):
    a, b = rgb(a), rgb(b)
    t = min(max(t, 0.0), 1.0)
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


GOLD = rgb(T.GOLD)
PANEL, RAISED, HOVER, EDGE = rgb(T.GLASS), rgb(T.GLASS2), rgb(T.GLASS3), rgb(T.EDGE)
MUTED, TEXT, BG = rgb(T.MUTED), rgb(T.TEXT), rgb(T.BG)
GLASS_TOP, GLASS_BOT = mix(RAISED, (255, 255, 255), 0.025), RAISED          # kept for callers / tests
# light tinted by the theme's accent (warm white under liquid gold, cool under frost ...)
SHEEN = mix((255, 255, 255), GOLD, 0.15)
GLINT = mix((255, 255, 255), GOLD, 0.07)
GOLD_HI, DEEP = rgb(T.GOLD_HI), mix(GOLD, (0, 0, 0), 0.75)
HEAD_TOP = mix(mix((22, 22, 22), GOLD, 0.06), RAISED, 0.5)              # title bar: the theme's surface tone
HEAD_BOT = mix(HEAD_TOP, (0, 0, 0), 0.38)


def _interp(stops, t):
    t = min(max(t, 0.0), 1.0)
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if t <= p1:
            u = 0 if p1 == p0 else (t - p0) / (p1 - p0)
            return tuple(int(c0[i] + (c1[i] - c0[i]) * u) for i in range(len(c0)))
    return stops[-1][1]


def vgrad(w, h, stops):
    """Vertical gradient image; stops = [(pos, (r,g,b[,a]))]."""
    stops = [(p, c if len(c) == 4 else (*c, 255)) for p, c in stops]
    col = Image.new("RGBA", (1, max(h, 1)))
    px = col.load()
    for y in range(max(h, 1)):
        px[0, y] = _interp(stops, y / max(h - 1, 1))
    return col.resize((max(w, 1), max(h, 1)))


def rr_mask(w, h, r):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=255)
    return m


def _scale_alpha(img, k):
    a = img.getchannel("A").point(lambda v: int(v * k))
    out = img.copy()
    out.putalpha(a)
    return out


def _clip(img, mask):
    out = img.copy()
    out.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
    return out


def _down(img, w, h):
    return img.resize((w, h), Image.LANCZOS)


def _sheen_layer(W, H, pos, strength=1.0, width=0.30):
    """A soft diagonal band of light that sweeps left -> right as pos goes 0 -> 1 (the 'flash' on hover)."""
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cx = -0.35 * W + pos * 1.7 * W
    bw, skew = width * W, H * 0.7
    ImageDraw.Draw(lay).polygon([(cx - bw / 2 + skew, 0), (cx + bw / 2 + skew, 0), (cx + bw / 2 - skew, H),
                                 (cx - bw / 2 - skew, H)], fill=(*SHEEN, int(165 * strength)))
    return lay.filter(ImageFilter.GaussianBlur(max(1.0, bw * 0.22)))


def _gloss(W, H, top=0.52, alpha=64):
    """Glass highlight over the upper part of a shape: bright at the top, gone by `top` of the height."""
    gh = max(int(H * top), 1)
    g = vgrad(W, gh, [(0, (255, 255, 255, alpha)), (1, (255, 255, 255, 4))])
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    lay.paste(g, (0, 0))
    return lay


# -- cards ------------------------------------------------------------------------------------------
_card_cache = OrderedDict()
CARD_CACHE_PIXELS = 6_000_000             # ~24 MB of RGBA: every card size the tabs use, many times over


def card_img(w, h, fill=None, bg=None, radius=None, accent=None):
    """A rounded glass card: the fill lightens a little toward the top, a rim of light runs along the top edge and
    fades down the sides, corners show `bg`. `accent` paints a slim rounded strip on the left (item rarity).
    Cached by size and colours (least recently used dropped first): a tab shown again, or a list of cards of the
    same size, costs nothing. Callers must not draw on the returned image."""
    key = (max(int(w), 4), max(int(h), 4), fill, bg, radius, accent)
    img = _card_cache.get(key)
    if img is not None:
        _card_cache.move_to_end(key)
        return img
    img = _card_img(*key)
    _card_cache[key] = img
    total = sum(k[0] * k[1] for k in _card_cache)
    while total > CARD_CACHE_PIXELS and len(_card_cache) > 1:
        old, _ = _card_cache.popitem(last=False)
        total -= old[0] * old[1]
    return img


def _card_img(w, h, fill=None, bg=None, radius=None, accent=None):
    """Across its width a card is one column repeated: everything but the corners and the left accent strip is the
    same at every x. So a narrow card is drawn (supersampled) and its middle column stretched - the same picture
    at a fraction of the cost of a wide one (a Settings card went from ~110 ms to a few)."""
    w, h = max(int(w), 4), max(int(h), 4)
    r = min(radius if radius is not None else T.RADIUS, h / 2, w / 2)
    half = int(math.ceil(r)) + 8                          # corner + accent strip + the downscale filter's reach
    if w <= 2 * half + 8:
        return _card_img_full(w, h, fill, bg, radius, accent)
    narrow = _card_img_full(2 * half + 1, h, fill, bg, r, accent)
    out = Image.new("RGBA", (w, h))
    out.paste(narrow.crop((0, 0, half, h)), (0, 0))
    out.paste(narrow.crop((half, 0, half + 1, h)).resize((w - 2 * half, h), Image.NEAREST), (half, 0))
    out.paste(narrow.crop((half + 1, 0, 2 * half + 1, h)), (w - half, 0))
    return out


def _card_img_full(w, h, fill=None, bg=None, radius=None, accent=None):
    w, h = max(int(w), 4), max(int(h), 4)
    W, H = w * S, h * S
    r = int(min(radius if radius is not None else T.RADIUS, h / 2, w / 2) * S)
    fill, bgc = rgb(fill or T.GLASS2), rgb(bg or T.GLASS)
    img = Image.new("RGBA", (W, H), (*fill, 255))          # flat: children with the same bg blend in seamlessly
    edge = rgb(T.EDGE)
    rim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle((0, 0, W - 1, H - 1), radius=r, outline=(*edge, 255), width=S)
    light = vgrad(W, H, [(0, (*SHEEN, 70)), (0.35, (*SHEEN, 12)), (1, (*SHEEN, 0))])
    ring = Image.new("L", (W, H), 0)
    ImageDraw.Draw(ring).rounded_rectangle((0, 0, W - 1, H - 1), radius=r, outline=255, width=S)
    light.putalpha(ImageChops.multiply(light.getchannel("A"), ring))
    img = Image.alpha_composite(Image.alpha_composite(img, rim), light)
    if accent:
        strip = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(strip).rounded_rectangle((S * 2, r * 0.8, S * 5, H - r * 0.8), radius=S * 1.5, fill=(*rgb(accent), 255))
        img = Image.alpha_composite(img, strip)
    out = Image.new("RGBA", (W, H), (*bgc, 255))
    out = Image.alpha_composite(out, _clip(img, rr_mask(W, H, r)))
    return _down(out, w, h)


# -- buttons ------------------------------------------------------------------------------------------
def button_img(w, h, kind="glass", hover=0.0, pressed=False, color=GOLD, radius=None, disabled=False, sheen=None):
    """kind 'gold': the primary action - a restrained gold gradient. kind 'glass': a quiet outlined button whose
    border and fill warm up with `hover` (0..1) and take the accent `color`."""
    W, H = w * S, h * S
    r = int((radius if radius is not None else min(7.0, h / 4.0)) * S)
    mask = rr_mask(W, H, r)
    color = rgb(color)
    hover = min(max(hover, 0.0), 1.0)
    if kind == "gold":
        top = mix(color, (255, 255, 255), 0.20 + 0.12 * hover)
        bot = mix(color, (60, 36, 0), 0.20 - 0.08 * hover)
        img = vgrad(W, H, [(0, (*top, 255)), (1, (*bot, 255))])
        edge = mix(color, (30, 18, 0), 0.55)
    else:
        top = mix(mix(RAISED, (255, 255, 255), 0.03), HOVER, hover)
        bot = mix(RAISED, HOVER, hover * 0.8)
        img = vgrad(W, H, [(0, (*top, 255)), (1, (*bot, 255))])
        edge = mix(EDGE, color, 0.12 + 0.70 * hover)
    rim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(rim)
    d.rounded_rectangle((0, 0, W - 1, H - 1), radius=r, outline=(*edge, 255), width=S)
    if kind == "gold":                                            # a hairline of light along the top edge
        d.line([(r, S * 1.5), (W - r, S * 1.5)], fill=(*GLINT, 110), width=S)
    img = Image.alpha_composite(img, _gloss(W, H, 0.5, 70 if kind == "gold" else 14 + int(26 * hover)))
    img = Image.alpha_composite(img, rim)
    if kind == "gold":                                            # liquid-gold depth: warm light pooling at the bottom
        img = Image.alpha_composite(img, vgrad(W, H, [(0, (0, 0, 0, 0)), (0.7, (0, 0, 0, 0)), (1, (*GOLD_HI, 46))]))
    elif hover > 0:                                               # the border lights up, with a faint inner glow
        inner = ImageChops.multiply(ImageChops.invert(mask).filter(ImageFilter.GaussianBlur(2.5 * S)), mask)
        glow = Image.new("RGBA", (W, H), (*color, 0))
        glow.putalpha(inner.point(lambda v: int(v * 0.55 * hover)))
        img = Image.alpha_composite(img, glow)
    if sheen is not None:
        img = Image.alpha_composite(img, _sheen_layer(W, H, sheen, 0.8 if kind == "gold" else 0.4))
    if pressed:
        img = Image.alpha_composite(img, Image.new("RGBA", (W, H), (0, 0, 0, 52)))
    if disabled:
        img = _scale_alpha(img, 0.45)
    return _down(_clip(img, mask), w, h)


def chip_img(w, h, color=GOLD, on=0.0, hover=0.0, sheen=None):
    """Toggle pill: quiet outline when off; when on it becomes a glowing tinted glass pill."""
    W, H = w * S, h * S
    color = rgb(color)
    on = min(max(on, 0.0), 1.0)
    hover = min(max(hover, 0.0), 1.0)
    off_fill = mix(RAISED, HOVER, hover * 0.6)
    top = mix(off_fill, mix(PANEL, color, 0.42), on)
    bot = mix(off_fill, mix(PANEL, color, 0.14), on)
    edge = mix(mix(EDGE, MUTED, hover * 0.5), mix(color, (255, 255, 255), 0.12), on)
    mask = rr_mask(W, H, H // 2)
    img = vgrad(W, H, [(0, (*top, 255)), (1, (*bot, 255))])
    if on > 0.02:
        inner = ImageChops.multiply(ImageChops.invert(mask).filter(ImageFilter.GaussianBlur(3 * S)), mask)
        glow = Image.new("RGBA", (W, H), (*color, 0))
        glow.putalpha(inner.point(lambda v: int(v * 0.8 * on)))
        img = Image.alpha_composite(img, glow)
        img = Image.alpha_composite(img, _gloss(W, H, 0.55, int(52 * on)))
    rim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle((0, 0, W - 1, H - 1), radius=H // 2, outline=(*edge, 255), width=S)
    img = Image.alpha_composite(img, rim)
    if sheen is not None:
        img = Image.alpha_composite(img, _sheen_layer(W, H, sheen, 0.4))
    return _down(_clip(img, mask), w, h)


def check_img(size, level, color=GOLD):
    """Check box: a quiet outlined square that fills with gold (and shows a tick) as `level` goes 0 -> 1."""
    W = size * S
    r = int(size * 0.26 * S)
    level = min(max(level, 0.0), 1.0)
    color = rgb(color)
    mask = rr_mask(W, W, r)
    off_fill = mix(RAISED, (0, 0, 0), 0.12)
    on_fill = vgrad(W, W, [(0, (*mix(color, (255, 255, 255), 0.20), 255)), (1, (*mix(color, DEEP, 0.18), 255))])
    img = Image.new("RGBA", (W, W), (*off_fill, 255))
    if level > 0.01:
        img = Image.alpha_composite(img, _scale_alpha(on_fill, level))
    edge = mix(EDGE, mix(color, (30, 18, 0), 0.45), level)
    if level < 0.5:
        edge = mix(MUTED, EDGE, 0.55 + level)           # a slightly lit rim when empty so it reads as a control
    rim = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle((0, 0, W - 1, W - 1), radius=r, width=S, outline=(*edge, 255))
    img = Image.alpha_composite(img, rim)
    if level > 0.55:
        t = Image.new("RGBA", (W, W), (0, 0, 0, 0))
        a = int(255 * min(1.0, (level - 0.55) / 0.35))
        ImageDraw.Draw(t).line([(0.26 * W, 0.53 * W), (0.43 * W, 0.69 * W), (0.75 * W, 0.31 * W)],
                               fill=(30, 20, 4, a), width=int(0.13 * W), joint="curve")
        img = Image.alpha_composite(img, t)
    return _down(_clip(img, mask), size, size)


def switch_img(w, h, level, color=GOLD, hover=0.0):
    """Settings toggle: a pill track and a round knob that slides right as `level` goes 0 -> 1."""
    W, H = w * S, h * S
    color = rgb(color)
    level = min(max(level, 0.0), 1.0)
    track = mix(mix(RAISED, HOVER, hover * 0.7), mix(color, (60, 36, 0), 0.25), level)
    edge = mix(mix(EDGE, MUTED, 0.35 + hover * 0.2), mix(color, (30, 18, 0), 0.4), level)
    img = Image.new("RGBA", (W, H), (*track, 255))
    rim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle((0, 0, W - 1, H - 1), radius=H // 2, outline=(*edge, 255), width=S)
    img = Image.alpha_composite(img, rim)
    pad = 3 * S
    d_ = H - 2 * pad
    cx0 = pad + (W - 2 * pad - d_) * level
    knob = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    kd = ImageDraw.Draw(knob)
    kcol = mix(mix(MUTED, TEXT, 0.35), GLINT, level)
    kd.ellipse((cx0, pad, cx0 + d_, pad + d_), fill=(*kcol, 255))
    img = Image.alpha_composite(img, knob)
    return _down(_clip(img, rr_mask(W, H, H // 2)), w, h)


# -- range slider ---------------------------------------------------------------------------------------------
def slider_img(w, h, xa, xb, a_on, b_on, color=GOLD):
    """A thin track with the gold selection between two round thumbs (pixel x positions xa <= xb).
    A thumb that is 'off' (no min / max set) is drawn hollow and muted."""
    color = rgb(color)
    s = 3
    W, H = w * s, h * s
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    th = 4 * s
    ty0 = (H - th) // 2
    x_in = 7 * s
    d.rounded_rectangle((x_in, ty0, W - x_in, ty0 + th), radius=th // 2, fill=(*mix(EDGE, BG, 0.35), 255))
    x0, x1 = int(xa * s), int(xb * s)
    if x1 - x0 > 1:
        seg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(seg)
        sd.rounded_rectangle((x0, ty0, x1, ty0 + th), radius=th // 2, fill=(*mix(color, (60, 36, 0), 0.12), 255))
        img = Image.alpha_composite(img, seg)
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = ImageDraw.Draw(shadow)
    rad = 6.5 * s
    for xc, on in ((xa, a_on), (xb, b_on)):
        cx, cy = xc * s, H / 2
        sh.ellipse((cx - rad, cy - rad + 1.5 * s, cx + rad, cy + rad + 1.5 * s), fill=(0, 0, 0, 110))
    img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(1.4 * s)))
    d = ImageDraw.Draw(img)
    for xc, on in ((xa, a_on), (xb, b_on)):
        cx, cy = xc * s, H / 2
        if on:
            d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(*mix(color, (255, 255, 255), 0.30), 255),
                      outline=(*mix(color, (30, 18, 0), 0.5), 255), width=s)
            glint = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(glint).ellipse((cx - rad * 0.55, cy - rad * 0.8, cx + rad * 0.45, cy - rad * 0.1),
                                          fill=(*GLINT, 130))      # the glint that makes it a bead
            img = Image.alpha_composite(img, glint)
            d = ImageDraw.Draw(img)
        else:
            d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(*RAISED, 255),
                      outline=(*mix(MUTED, EDGE, 0.35), 255), width=s)
    return img.resize((w, h), Image.LANCZOS)


# -- glowing glass (tab selection, selected rows) -----------------------------------------------------------------------
GLOW_PAD = 8


def glass_glow_img(w, h, radius=None, strength=1.0, tint=GOLD, bloom=GLOW_PAD, sheen=None):
    """A pill of tinted golden glass that glows: soft bloom outside, light pooled along the inner edge, a glossy top
    and a bright hairline. Returned image is (w + 2*bloom) x (h + 2*bloom); the shape sits in the middle."""
    tint = rgb(tint)
    strength = min(max(strength, 0.0), 1.0)
    W, H = (w + 2 * bloom) * S, (h + 2 * bloom) * S
    r = int((radius if radius is not None else h / 2.4) * S)
    box = (bloom * S, bloom * S, (bloom + w) * S - 1, (bloom + h) * S - 1)
    bh = box[3] - box[1] + 1
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(bl).rounded_rectangle(box, radius=r, fill=(*tint, int(170 * strength)))
    out = Image.alpha_composite(out, bl.filter(ImageFilter.GaussianBlur(bloom * S * 0.5)))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=r, fill=255)
    body = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    body.paste(vgrad(W, bh, [(0, (*mix(tint, (255, 255, 255), 0.34), int(185 * strength))),
                             (0.5, (*tint, int(126 * strength))),
                             (1, (*mix(tint, (70, 40, 0), 0.25), int(98 * strength)))]), (0, box[1]))
    inner = ImageChops.multiply(ImageChops.invert(mask).filter(ImageFilter.GaussianBlur(3.2 * S)), mask)
    edge_glow = Image.new("RGBA", (W, H), (*mix(tint, (255, 255, 255), 0.25), 0))
    edge_glow.putalpha(inner.point(lambda v: int(v * 0.85 * strength)))
    body = Image.alpha_composite(body, edge_glow)
    gl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gl.paste(_gloss(W - 6 * S, bh // 2, 1.0, int(70 * strength)), (3 * S, box[1] + S))
    body = Image.alpha_composite(body, gl)
    rim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle(box, radius=r, outline=(*mix(tint, (255, 255, 255), 0.35), int(235 * strength)),
                                          width=S)
    body = Image.alpha_composite(body, rim)
    if sheen is not None:
        body = Image.alpha_composite(body, _sheen_layer(W, H, sheen, 0.8 * max(strength, 0.4)))
    out = Image.alpha_composite(out, _clip(body, mask))
    return _down(out, w + 2 * bloom, h + 2 * bloom)


def glass_row_img(w, h, strength=1.0, tint=GOLD):
    """Selected / hovered table row: a band of golden glass, brightest on the left where a gold bar sits, fading to
    clear on the right, with faint light along the top and bottom edges."""
    tint = rgb(tint)
    strength = min(max(strength, 0.0), 1.0)
    grad = ImageOps.invert(Image.linear_gradient("L").transpose(Image.ROTATE_90)).resize((w, h))   # 255 left -> 0 right
    band = Image.new("RGBA", (w, h), (*tint, 0))
    band.putalpha(grad.point(lambda v: int((18 + v * 0.34) * strength)))
    d = ImageDraw.Draw(band)
    d.line([(0, 0), (w, 0)], fill=(*mix(tint, (255, 255, 255), 0.3), int(46 * strength)))
    d.line([(0, h - 1), (w, h - 1)], fill=(*tint, int(30 * strength)))
    bar = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(bar).rectangle((0, 3, 2, h - 4), fill=(*mix(tint, (255, 255, 255), 0.15), int(255 * strength)))
    glow = bar.filter(ImageFilter.GaussianBlur(4))
    glow.putalpha(glow.getchannel("A").point(lambda v: int(v * 0.9)))
    return Image.alpha_composite(Image.alpha_composite(band, glow), bar)


# -- placeholders (shown only until the real picture arrives, or when the game has none) -------------------------
def placeholder_icon(size, color="#9a9082"):
    """A neutral rounded tile with a small diamond - not a game graphic, just 'an item goes here'."""
    W = size * S
    col = rgb(color)
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = int(W * 0.18)
    d.rounded_rectangle((0, 0, W - 1, W - 1), radius=r, fill=(*mix(RAISED, col, 0.07), 255),
                        outline=(*mix(EDGE, col, 0.40), 255), width=S)
    c, k = W / 2, W * 0.16
    d.polygon([(c, c - k), (c + k, c), (c, c + k), (c - k, c)], fill=(*mix(col, PANEL, 0.45), 255))
    return _down(img, size, size)


def bulb_img(size, color=GOLD, glow=True):
    """A small light bulb: marks a filter whose default tick was learned from how you price (learning.py)."""
    W = size * S
    col = rgb(color)
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, r = W / 2, W * 0.27
    cy = W * 0.40
    if glow:
        halo = Image.new("RGBA", (W, W), (0, 0, 0, 0))
        ImageDraw.Draw(halo).ellipse((cx - r * 1.6, cy - r * 1.6, cx + r * 1.6, cy + r * 1.6), fill=(*col, 70))
        img = Image.alpha_composite(img, halo.filter(ImageFilter.GaussianBlur(W * 0.08)))
        d = ImageDraw.Draw(img)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(*col, 255))                       # the glass
    nw = r * 0.95                                                                       # the neck
    d.polygon([(cx - r * 0.78, cy + r * 0.55), (cx + r * 0.78, cy + r * 0.55), (cx + nw * 0.55, W * 0.74),
               (cx - nw * 0.55, W * 0.74)], fill=(*col, 255))
    base = mix(col, PANEL, 0.35)
    for i, y in enumerate((W * 0.76, W * 0.84)):                                        # the screw base
        w2 = nw * (0.55 - i * 0.08)
        d.rounded_rectangle((cx - w2, y, cx + w2, y + W * 0.055), radius=int(S), fill=(*base, 255))
    d.ellipse((cx - r * 0.45, cy - r * 0.55, cx - r * 0.05, cy - r * 0.15), fill=(255, 255, 255, 150))   # shine
    return _down(img, size, size)


def card_glyph(w, h):
    """Small stand-in for a divination card (used only if the game's real card icon cannot be downloaded)."""
    W, H = w * S, h * S
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    gold = mix(GOLD, BG, 0.25)
    d.rounded_rectangle((0, 0, W - 1, H - 1), radius=int(W * 0.12), fill=(*mix(RAISED, GOLD, 0.06), 255),
                        outline=(*gold, 255), width=S)
    px, py = W * 0.16, H * 0.12
    d.rectangle((px, py, W - px, H * 0.56), fill=(*mix(PANEL, GOLD, 0.22), 255), outline=(*mix(gold, BG, 0.3), 255), width=S)
    for i, frac in enumerate((0.68, 0.78)):
        d.line([(W * 0.24, H * frac), (W * (0.76 if i == 0 else 0.62), H * frac)], fill=(*mix(gold, BG, 0.45), 255), width=S)
    return _down(img, w, h)


# -- graph ----------------------------------------------------------------------------------------------------------------
_gcache = {}


def _graph_static(w, h, grid_ys, bg):
    k = ("bg", w, h, tuple(round(g) for g in grid_ys), tuple(rgb(bg)))
    im = _gcache.get(k)
    if im is None:
        if len(_gcache) > 40:
            _gcache.clear()
        im = Image.new("RGB", (w, h), rgb(bg))
        d = ImageDraw.Draw(im)
        for gy in grid_ys:
            for x in range(0, w, 7):
                d.line([(x, gy), (x + 2, gy)], fill=mix(EDGE, bg, 0.55))
        _gcache[k] = im
    return im.copy()


def _graph_grad(w, h, color, top, base_y):
    k = ("grad", w, h, tuple(rgb(color)), round(top), round(base_y))
    g = _gcache.get(k)
    if g is None:
        col = Image.new("RGB", (1, h))
        px = col.load()
        c = rgb(color)
        for y in range(h):
            px[0, y] = c
        alpha = Image.new("L", (1, h))
        ap = alpha.load()
        for y in range(h):
            if y < top - 4:
                v = 0.0
            else:
                v = 0.30 * max(0.0, 1 - max(y - top, 0) / max(base_y - top, 1)) ** 1.3
            ap[0, y] = int(255 * v)
        g = (col.resize((w, h)), alpha.resize((w, h)))
        _gcache[k] = g
    return g


_RAINBOW = {}


def _rainbow(w, h, shift):
    """Soft pastel rainbow, hue drifting across x (cached by quantised shift)."""
    import colorsys
    k = ("rb", w, h, round(shift * 24) % 24)
    im = _RAINBOW.get(k)
    if im is None:
        if len(_RAINBOW) > 60:
            _RAINBOW.clear()
        row = Image.new("RGB", (w, 1))
        px = row.load()
        for x in range(w):
            r, g, b = colorsys.hsv_to_rgb((x / max(w, 1) * 0.85 + shift) % 1.0, 0.55, 1.0)
            px[x, 0] = (int(r * 255), int(g * 255), int(b * 255))
        im = _RAINBOW[k] = row.resize((w, h))
    return im


def _prox_mask(w, h, xs, width, gain):
    """'L' mask, bright around x = xs (a gaussian bump across the width)."""
    row = Image.new("L", (w, 1))
    px = row.load()
    for x in range(w):
        px[x, 0] = int(255 * min(1.0, gain * math.exp(-((x - xs) / width) ** 2)))
    return row.resize((w, h))


def graph_img(w, h, pts, base_y, color, grid_ys, bg, tip=None, pulse=0.0, shine=None, phase=0.0):
    """Smooth glowing trend line over a soft gradient area. pts: [(x, y)] in final pixels.

    shine = (position 0..1, intensity 0..1): the overlay's glass flash is passing. The line flashes, the
    water under it ripples, and the area it covers picks up a slight rainbow tint that travels with it."""
    out = _graph_static(w, h, grid_ys, bg)
    if len(pts) >= 2:
        c = rgb(color)
        env = 0.0
        xs = 0.0
        if shine is not None:
            pos, env = shine
            xs = pos * w
            wid = 0.17 * w
            pts = [(x, y + 2.6 * env * math.exp(-((x - xs) / wid) ** 2) * math.sin((x - xs) / 12.0 + phase))
                   for x, y in pts]
        k = 2
        flat = [(x * k, y * k) for x, y in pts]
        am = Image.new("L", (w * k, h * k), 0)
        ImageDraw.Draw(am).polygon(flat + [(flat[-1][0], base_y * k), (flat[0][0], base_y * k)], fill=255)
        am = am.resize((w, h), Image.BILINEAR)
        top = min(y for _, y in pts)
        gcol, galpha = _graph_grad(w, h, color, top, base_y)
        out.paste(gcol, (0, 0), ImageChops.multiply(am, galpha))
        if env > 0.02:                                   # rainbow-tinted water travelling with the flash
            tint = ImageChops.multiply(am, _prox_mask(w, h, xs, 0.22 * w, 0.30 * env))
            out.paste(_rainbow(w, h, pos * 0.6 + phase * 0.02), (0, 0), tint)
            # a second, lower water surface that sloshes harder than the line itself
            lo = [(x, y + 7 + 2.0 * env * math.sin((x - xs) / 10.0 - phase * 1.2)) for x, y in pts]
            wm = Image.new("L", (w * k, h * k), 0)
            ImageDraw.Draw(wm).line([(x * k, y * k) for x, y in lo], fill=255, width=int(1.6 * k), joint="curve")
            wm = ImageChops.multiply(wm.resize((w, h), Image.LANCZOS), _prox_mask(w, h, xs, 0.22 * w, 0.55 * env))
            out.paste(_rainbow(w, h, pos * 0.6 + 0.3), (0, 0), wm)
        lm = Image.new("L", (w * k, h * k), 0)
        ImageDraw.Draw(lm).line(flat, fill=255, width=int(2.1 * k), joint="curve")
        lm = lm.resize((w, h), Image.LANCZOS)
        boost = 1.0 + 1.1 * env
        glow = lm.filter(ImageFilter.GaussianBlur(3.0 + 2.0 * env)).point(lambda v: min(255, int(v * 2.4 * 0.55 * boost)))
        out.paste(c, (0, 0), glow)
        out.paste(c, (0, 0), lm)
        if env > 0.02:                                   # white-hot flash along the line near the shine
            fl = ImageChops.multiply(lm, _prox_mask(w, h, xs, 0.14 * w, 0.75 * env))
            out.paste((255, 255, 255), (0, 0), fl)
    res = out.convert("RGBA")
    if tip:
        res = Image.alpha_composite(res, _dot(w, h, tip, color, pulse))
    return res


def _dot(w, h, tip, color, pulse):
    W, H = w * S, h * S
    x, y = tip[0] * S, tip[1] * S
    halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    r = (8 + 3 * pulse) * S
    ImageDraw.Draw(halo).ellipse((x - r, y - r, x + r, y + r), fill=(*rgb(color), 70))
    halo = halo.filter(ImageFilter.GaussianBlur(2.2 * S))
    dot = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dot)
    dd.ellipse((x - 4.6 * S, y - 4.6 * S, x + 4.6 * S, y + 4.6 * S), fill=(*rgb(color), 255))
    dd.ellipse((x - 2.1 * S, y - 2.1 * S, x + 2.1 * S, y + 2.1 * S), fill=(255, 255, 255, 255))
    return Image.alpha_composite(halo, dot).resize((w, h), Image.LANCZOS)


def badge_img(w, h, color, bg):
    W, H = w * S, h * S
    m = rr_mask(W, H, H // 2)
    body = Image.new("RGBA", (W, H), (*mix(bg, color, 0.16), 255))
    rim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle((0, 0, W - 1, H - 1), radius=H // 2, width=S, outline=(*mix(bg, color, 0.55), 255))
    return _down(_clip(Image.alpha_composite(body, rim), m), w, h)


# -- header ------------------------------------------------------------------------------------------------------------------
def header_img(w, h):
    img = vgrad(w, h, [(0, (*HEAD_TOP, 255)), (1, (*HEAD_BOT, 255))])
    d = ImageDraw.Draw(img)
    d.line([(0, 0), (w, 0)], fill=(255, 255, 255, 22))
    line = Image.new("RGBA", (w, 1), (0, 0, 0, 0))                    # gold hairline along the bottom, fading at the ends
    lp = line.load()
    for x in range(w):
        t = x / max(w - 1, 1)
        lp[x, 0] = (*GOLD, int(150 * math.sin(math.pi * t) ** 1.4))
    img.alpha_composite(line, (0, h - 1))
    return img


def shine_img(w, h):
    """Very soft diagonal reflection that drifts across the header now and then."""
    S2 = 2
    im = Image.new("RGBA", (w * S2, h * S2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    W, H = w * S2, h * S2
    d.polygon([(0.30 * W, H), (0.52 * W, 0), (0.80 * W, 0), (0.58 * W, H)], fill=(*SHEEN, 22))
    d.polygon([(0.62 * W, H), (0.76 * W, 0), (0.84 * W, 0), (0.70 * W, H)], fill=(*SHEEN, 14))
    im = im.filter(ImageFilter.GaussianBlur(2.2 * S2))
    return im.resize((w, h), Image.LANCZOS)


def dot_sprite(color, pulse=0.0, size=44):
    """Glowing leading dot for the graph (small RGBA sprite, centred)."""
    W = size * S
    c = W / 2
    halo = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    r = (7 + 3.2 * pulse) * S
    ImageDraw.Draw(halo).ellipse((c - r, c - r, c + r, c + r), fill=(*rgb(color), 80))
    halo = halo.filter(ImageFilter.GaussianBlur(2.4 * S))
    dot = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(dot)
    d.ellipse((c - 4.6 * S, c - 4.6 * S, c + 4.6 * S, c + 4.6 * S), fill=(*rgb(color), 255))
    d.ellipse((c - 2.1 * S, c - 2.1 * S, c + 2.1 * S, c + 2.1 * S), fill=(255, 255, 255, 255))
    return Image.alpha_composite(halo, dot).resize((size, size), Image.LANCZOS)


def graph_base_img(w, h, pts, base_y, color, grid_ys, bg, shine=None, phase=0.0):
    """Graph without the leading dot (the dot is a separate sprite that can pulse cheaply)."""
    return graph_img(w, h, pts, base_y, color, grid_ys, bg, tip=None, shine=shine, phase=phase)


# -- navigation glyphs (two-tone line icons: a stroke in `color`, a faint fill behind it) -----------------------------
NAV_GLYPHS = ("price", "economy", "trends", "items", "cards", "regex", "history", "settings", "hide", "close", "search", "map", "flag", "pin")


def nav_icon(kind, size, color=TEXT, fill_alpha=46):
    """Line icon for the title-bar buttons and small UI marks. `kind` is one of NAV_GLYPHS."""
    W = size * S
    col = rgb(color)
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    lw = max(int(W * 0.085), S)
    st = (*col, 255)
    fl = (*col, fill_alpha)
    u = W / 24.0                                        # a 24-unit grid, like the usual icon sets

    def P(*pts):
        return [(x * u, y * u) for x, y in pts]

    if kind == "price":                                 # a price tag with a hole and a coin
        poly = P((3, 12.5), (11.5, 4), (20, 4), (20, 12.5), (11.5, 21))
        d.polygon(poly, fill=fl)
        d.line(poly + [poly[0]], fill=st, width=lw, joint="curve")
        d.ellipse([15 * u - 1.6 * u, 8.5 * u - 1.6 * u, 15 * u + 1.6 * u, 8.5 * u + 1.6 * u], outline=st, width=lw)
    elif kind == "economy":                             # rising line in a framed chart
        d.rounded_rectangle([3 * u, 3 * u, 21 * u, 21 * u], radius=int(3 * u), fill=fl, outline=st, width=lw)
        d.line(P((6.5, 16.5), (10.5, 12), (13.5, 14.5), (18, 8.5)), fill=st, width=lw, joint="curve")
        d.line(P((15, 8.5), (18, 8.5), (18, 11.5)), fill=st, width=lw, joint="curve")
    elif kind == "trends":                              # a riser and a faller: biggest movers
        d.ellipse([2.5 * u, 2.5 * u, 21.5 * u, 21.5 * u], fill=fl)
        d.line(P((8, 18.5), (8, 6)), fill=st, width=lw)
        d.line(P((4.5, 9.5), (8, 5.5), (11.5, 9.5)), fill=st, width=lw, joint="curve")
        d.line(P((16, 5.5), (16, 18)), fill=st, width=lw)
        d.line(P((12.5, 14.5), (16, 18.5), (19.5, 14.5)), fill=st, width=lw, joint="curve")
    elif kind == "items":                               # a cut gem: uniques, bases, corruptions
        top = P((7, 4.5), (17, 4.5), (21, 9.5), (12, 20.5), (3, 9.5))
        d.polygon(top, fill=fl)
        d.line(top + [top[0]], fill=st, width=lw, joint="curve")
        d.line(P((3, 9.5), (21, 9.5)), fill=st, width=lw)
        d.line(P((9.5, 9.5), (12, 20.5), (14.5, 9.5)), fill=st, width=lw, joint="curve")
        d.line(P((7, 4.5), (9.5, 9.5), (12, 4.5), (14.5, 9.5), (17, 4.5)), fill=(*col, 170), width=max(lw // 2, 1))
    elif kind == "cards":                               # two stacked cards
        d.rounded_rectangle([8 * u, 2.5 * u, 20.5 * u, 18.5 * u], radius=int(2 * u), outline=(*col, 150), width=lw)
        d.rounded_rectangle([3.5 * u, 5.5 * u, 16 * u, 21.5 * u], radius=int(2 * u), fill=(*mix(col, PANEL, 0.82), 255),
                            outline=st, width=lw)
        d.rectangle([6.5 * u, 8.5 * u, 13 * u, 13.5 * u], fill=fl)
        d.line(P((6.5, 17), (13, 17)), fill=st, width=lw)
    elif kind == "history":                             # a clock with a back-arrow
        d.ellipse([3.5 * u, 3.5 * u, 20.5 * u, 20.5 * u], fill=fl, outline=st, width=lw)
        d.line(P((12, 7.5), (12, 12), (15.5, 14)), fill=st, width=lw, joint="curve")
    elif kind == "regex":                               # '.*' in a search box: the map regex builder
        d.rounded_rectangle([2.5 * u, 4.5 * u, 21.5 * u, 19.5 * u], radius=int(3.5 * u), fill=fl, outline=st, width=lw)
        d.ellipse([6 * u, 13.2 * u, 8.8 * u, 16 * u], fill=st)
        c = (15 * u, 10.5 * u)
        for a in (90, 30, 150):
            dx, dy = 3.6 * u * math.cos(math.radians(a)), 3.6 * u * math.sin(math.radians(a))
            d.line([(c[0] - dx, c[1] - dy), (c[0] + dx, c[1] + dy)], fill=st, width=lw)
    elif kind == "settings":                            # a gear
        c, ro, ri = 12 * u, 9.6 * u, 7.0 * u
        pts = []
        for i in range(32):
            a = i / 32 * 2 * math.pi
            r_ = ro if (i // 2) % 2 == 0 else ri
            pts.append((c + r_ * math.cos(a), c + r_ * math.sin(a)))
        d.polygon(pts, fill=fl)
        d.line(pts + [pts[0]], fill=st, width=lw, joint="curve")
        d.ellipse([c - 3 * u, c - 3 * u, c + 3 * u, c + 3 * u], outline=st, width=lw)
    elif kind == "hide":
        d.line(P((6, 12.5), (18, 12.5)), fill=st, width=lw)
    elif kind == "close":
        d.line(P((6.5, 6.5), (17.5, 17.5)), fill=st, width=lw)
        d.line(P((17.5, 6.5), (6.5, 17.5)), fill=st, width=lw)
    elif kind == "search":
        d.ellipse([4 * u, 4 * u, 16 * u, 16 * u], fill=fl, outline=st, width=lw)
        d.line(P((14.5, 14.5), (20, 20)), fill=st, width=lw)
    elif kind == "map":                                 # a folded map
        poly = P((3, 6), (9, 3.5), (15, 6), (21, 3.5), (21, 18), (15, 20.5), (9, 18), (3, 20.5))
        d.polygon(poly, fill=fl)
        d.line(poly + [poly[0]], fill=st, width=lw, joint="curve")
        d.line(P((9, 3.5), (9, 18)), fill=st, width=lw)
        d.line(P((15, 6), (15, 20.5)), fill=st, width=lw)
    elif kind == "flag":
        d.polygon(P((6, 4), (19, 7.5), (6, 11.5)), fill=fl, outline=None)
        d.line(P((6, 4), (19, 7.5), (6, 11.5)), fill=st, width=lw, joint="curve")
        d.line(P((6, 3.5), (6, 21)), fill=st, width=lw)
    elif kind == "pin":
        d.ellipse([7 * u, 3 * u, 17 * u, 13 * u], fill=fl, outline=st, width=lw)
        d.line(P((12, 13), (12, 21)), fill=st, width=lw)
    else:
        raise ValueError(kind)
    return _down(img, size, size)


def nav_button_img(size, state="idle", hover=0.0):
    """Square title-bar button. 'active' = glowing golden glass (with its bloom: size + 2*GLOW_PAD); 'idle' = faint glass
    that warms with `hover`; 'ghost' = clear until hovered (close / hide)."""
    if state == "active":
        return glass_glow_img(size, size, radius=size / 3.2, strength=1.0)
    img = Image.new("RGBA", (size + 2 * GLOW_PAD, size + 2 * GLOW_PAD), (0, 0, 0, 0))
    if state == "ghost" and hover <= 0:
        return img
    b = button_img(size, size, "glass", hover=hover, radius=size / 3.2)
    if state == "ghost":
        b = _scale_alpha(b, min(1.0, hover * 1.2))
    img.paste(b, (GLOW_PAD, GLOW_PAD), b)
    return img


# -- the app's own shrimp icon (assets/shrimp_24.png / shrimp_48.png; the exe uses assets/shrimp.ico) -------------------
def asset_path(name):
    base = getattr(sys, "_MEIPASS", None) if getattr(sys, "frozen", False) else None
    base = base or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    return os.path.join(base, "assets", name)


_LOGO = {}


def tray_img(size=64):
    """The shrimp for the notification-area icon: the .ico's own 64 px picture, else the 48 px png scaled."""
    try:
        ico = Image.open(asset_path("shrimp.ico"))
        if (size, size) in (ico.info.get("sizes") or ()):
            ico.size = (size, size)
            return ico.convert("RGBA")
    except (OSError, ValueError):
        pass
    return logo_img(size)


def logo_img(size=24):
    """The shrimp at `size` px (drawn at 24 and 48; other sizes scaled from the nearer one), None if it is missing."""
    if size not in _LOGO:
        try:
            img = Image.open(asset_path("shrimp_24.png" if size <= 32 else "shrimp_48.png")).convert("RGBA")
            if img.size != (size, size):
                img = img.resize((size, size), Image.LANCZOS)
            _LOGO[size] = img
        except (OSError, ValueError):
            _LOGO[size] = None
    return _LOGO[size]
