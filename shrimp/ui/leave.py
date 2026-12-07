"""When a transient price-check window closes by itself (pure logic, no Tk - unit-tested).

How it works:
  * Right after Ctrl+D the window sits next to the item. Moving the cursor away from BOTH the item and the window
    (more than `margin` px) closes it - you looked, you moved on.
  * Once the cursor has been inside the window it is yours to work in: it stays while the cursor is in or near it and
    closes when the cursor leaves it (the item's spot no longer keeps it open).
  * Holding Ctrl keeps it open; a locked window (Ctrl+Alt+D, opened by hand, pinned, moved) never closes by itself.
    A Ctrl+Alt+D window does close on a click outside it and its side panels (`clicked_away`): closing with intent.
"""
from __future__ import annotations

import math


def rect_distance(px, py, rect):
    """Distance from a point to a rectangle (x, y, w, h); 0 inside."""
    x, y, w, h = rect
    dx = max(x - px, 0, px - (x + w))
    dy = max(y - py, 0, py - (y + h))
    return math.hypot(dx, dy)


def decide(cursor, rects, anchor, margin, entered):
    """-> (close, entered). `rects`: the window and any visible side panel, as (x, y, w, h)."""
    cx, cy = cursor
    if any(rect_distance(cx, cy, r) == 0 for r in rects):
        return False, True
    near_window = any(rect_distance(cx, cy, r) <= margin for r in rects)
    if entered:
        return (not near_window), True
    near_item = anchor is not None and math.hypot(cx - anchor[0], cy - anchor[1]) <= margin
    return (not (near_window or near_item)), False


def clicked_away(cursor, rects, down, was_down, ours=False):
    """A mouse button went down just now, outside the window and its side panels. `ours`: the click landed on
    another window of the overlay (a drop-down list), which never counts."""
    if not down or was_down or ours:
        return False
    cx, cy = cursor
    return not any(rect_distance(cx, cy, r) == 0 for r in rects)
