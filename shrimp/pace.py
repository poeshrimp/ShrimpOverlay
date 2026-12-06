"""How fast a market moves, and which cheap listings are probably not for sale - from data the user's own searches
already return (no extra trade requests).

Three honest signals, each labelled for what it is:

* **Pace** (one search): how old the listings are. The trade site re-dates a listing when it is listed or repriced, so
  a market where most of the cheapest copies went up today is turning over; one where the cheapest copies have sat
  for weeks is not selling at those prices. Listing ages, not sales.
* **Gone since your last check** (the same search run again): a listing seen last time, priced inside what this
  search returns, that is not there now was bought or taken down (or repriced above the range). The trade site gives
  every listing a stable id, so this is exact - "gone", not "sold".
* **Bait** (one search): a listing far below the next ones that is also old or from a seller who is away is the
  classic "too good to be true" - listed long ago and never answered, or a price-fixer's lure. Marked, never hidden;
  the valuation already ignores prices that far off.
"""
from __future__ import annotations

import datetime as dt
import statistics
import time

HOUR = 3600.0
DAY = 86400.0
BAIT_RATIO = 0.6          # at most this share of the next listings' median ...
BAIT_AGE = 3 * DAY        # ... and older than this, or from a seller who is away
STALE_AGE = 14 * DAY      # the cheapest listing sitting this long: nobody buys at that price (or it is not for sale)


def listed_at(iso):
    """'2026-12-01T10:00:00Z' -> unix time, or None."""
    try:
        return dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def ages(listings, now=None):
    now = time.time() if now is None else now
    out = []
    for l in listings or ():
        t = listed_at(l.get("indexed"))
        out.append(None if t is None else max(0.0, now - t))
    return out


def _span(seconds):
    if seconds < HOUR:
        return f"{max(1, int(seconds // 60))} min"
    if seconds < DAY:
        return f"{int(seconds // HOUR)} h"
    d = int(seconds // DAY)
    return f"{d} day{'s' if d != 1 else ''}"


def pace(listings, now=None):
    """{"n", "day", "week_plus", "median_age", "label": fast / steady / slow, "text"} for the listings a search
    returned (cheapest first), or None with too few dated listings to say anything."""
    a = [x for x in ages(listings, now) if x is not None]
    if len(a) < 3:
        return None
    n = len(a)
    day = sum(1 for x in a if x <= DAY)
    week_plus = sum(1 for x in a if x >= 7 * DAY)
    med = statistics.median(a)
    if day * 2 >= n:
        label, what = "fast", f"{day} of the {n} cheapest listed in the last day - turning over"
    elif week_plus * 2 > n:
        label, what = "slow", f"{week_plus} of the {n} cheapest listed a week or more ago - slow at these prices"
    else:
        label, what = "steady", f"the {n} cheapest were listed about {_span(med)} ago (median)"
    return {"n": n, "day": day, "week_plus": week_plus, "median_age": med, "label": label,
            "text": f"{label.title()} market: {what}"}


def bait(listings, chaos, now=None):
    """Indexes of listings that are probably not for sale, with the reason: {i: "why"}. `chaos(listing)` -> price in
    chaos or None. Looks at the cheapest ones only (a bait listing is bait because it is the cheapest)."""
    now = time.time() if now is None else now
    vals = [chaos(l) for l in listings]
    age = ages(listings, now)
    out = {}
    for i, l in enumerate(listings[:5]):
        v = vals[i]
        if v is None or v <= 0 or l.get("instant"):
            continue                    # an instant buyout is bought without the seller: never bait, however cheap
        nxt = [x for x in vals[i + 1:i + 6] if x]
        if len(nxt) < 2:
            break
        ref = min(nxt[0], statistics.median(nxt))         # far below the very next one too, not just a dear tail
        if v > BAIT_RATIO * ref:
            continue                                      # in line with the next listings: from here on, normal
        a = age[i]
        away = (l.get("status") or "online") in ("afk", "offline")
        cheap = f"{round((1 - v / ref) * 100)}% under the next listings"
        if a is not None and a >= BAIT_AGE:
            out[i] = f"{cheap} and listed {_span(a)} ago - probably not really for sale"
        elif away:
            out[i] = f"{cheap} and the seller is {l.get('status')} - probably not really for sale"
    if listings and 0 not in out and not listings[0].get("instant"):
        a0 = age[0]
        later = [x for x in age[1:6] if x is not None]
        if a0 is not None and a0 >= STALE_AGE and later and statistics.median(later) < a0 / 3:
            out[0] = f"the cheapest has sat for {_span(a0)} while newer ones are dearer - check it is real"
    return out


def gone(prev, current, chaos_max):
    """Listings of the previous run that are not in this one although their price is inside what this run returned.
    prev: [(lid, chaos, indexed)], current: lids now. -> {"seen", "gone": [chaos ...]} or None when it says nothing."""
    if not prev or chaos_max is None:
        return None
    cur = set(current)
    inside = [(lid, c) for lid, c, _ in prev if lid and c is not None and c <= chaos_max]
    if not inside:
        return None
    g = sorted(c for lid, c in inside if lid not in cur)
    return {"seen": len(inside), "gone": g}


def gone_text(g, prev_ts, now=None, fmt=lambda c: f"{c:g}c"):
    """'3 of 8 listings from your check 2 days ago are gone (bought or taken down), at 30c - 35c'."""
    if not g or prev_ts is None:
        return ""
    now = time.time() if now is None else now
    when = _span(max(0.0, now - prev_ts))
    if not g["gone"]:
        return f"none of the {g['seen']} listings from your check {when} ago has gone - not selling fast"
    lo, hi = g["gone"][0], g["gone"][-1]
    at = fmt(lo) if abs(hi - lo) < 1e-9 else f"{fmt(lo)} - {fmt(hi)}"
    return (f"{len(g['gone'])} of {g['seen']} listings from your check {when} ago are gone "
            f"(bought or taken down), at {at}")
