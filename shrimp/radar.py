"""Market Radar: items whose market is doing something unusual right now, each with the reason and how far to trust it.

Inputs are poe.ninja only (no trade-site crawling, per GGG's rules): every item's 7-day daily price series and its
listing count now, plus our own hourly snapshots of those listing counts (historydb.market) so a shrinking or swelling
supply can be seen - poe.ninja only ever tells the count of today.

Signals (one per item, the first that applies):
  shortage  listings fell >= 30% since ~24 h ago while the price held or rose  -> supply drying up
  spike     price +20% or more in 24 h
  dump      price -20% or more in 24 h, or listings up >= 50% while the price falls
  climb     +30% or more over 7 days, rising (or flat) every one of the last 4 days
Confidence: high = a deep market (>= 100 listed or >= 50 traded) whose 7-day direction agrees with the signal,
medium = enough market that one trade cannot do it; thinner markets are left out entirely (trends.liquid).
"""
from __future__ import annotations

from . import trends

DEEP_LISTINGS = 100
DEEP_TRADED = 50
SHORTAGE_DROP = 30.0
SPIKE = 20.0
DUMP = -20.0
FLOOD = 50.0
CLIMB_7D = 30.0

KINDS = {"shortage": "Shortage", "spike": "Spike", "dump": "Dump", "climb": "Steady climb"}


def snapshot_rows(lists):
    """[(type, label, chaos, listings)] for historydb.record_market."""
    out = []
    for typ, items in lists.items():
        for it in items or ():
            n = it.get("listings")
            if it.get("volume") is None and n:                 # exchange items carry traded volume, not a count
                out.append((typ, trends.label(it), float(it.get("chaos") or 0), float(n)))
    return out


def _deep(it):
    vol = it.get("volume")
    if vol is not None:
        return bool(it.get("chaos")) and vol / it["chaos"] >= DEEP_TRADED
    return (it.get("listings") or 0) >= DEEP_LISTINGS


def _steady(series, days=4):
    tail = (series or [])[-days:]
    return len(tail) == days and all(b >= a * 0.995 for a, b in zip(tail, tail[1:]))


def _pct(now, then):
    return (now / then - 1) * 100 if then else None


def classify(it, then=None):
    """-> (kind, score, reason) or None. then = (chaos, listings) from ~24 h ago (our snapshot) or None."""
    c24 = trends.change_24h(it.get("series"))
    c7 = trends.change_7d(it)
    n_now = it.get("listings") if it.get("volume") is None else None
    n_then = then[1] if then else None
    dl = _pct(n_now, n_then) if n_now is not None and n_then and n_then >= trends.MIN_LISTINGS else None
    price = f"price {c24:+.0f}% in 24 h" if c24 is not None else "price steady"
    if dl is not None and dl <= -SHORTAGE_DROP and (c24 or 0) >= 0:
        return "shortage", -dl + max(c24 or 0, 0), f"listed {n_then:,.0f} → {n_now:,.0f} ({dl:+.0f}%) while {price}"
    if c24 is not None and c24 >= SPIKE:
        extra = f", listings {dl:+.0f}%" if dl is not None else ""
        return "spike", c24, f"{price} (7 d {c7:+.0f}%){extra}" if c7 is not None else price + extra
    if c24 is not None and c24 <= DUMP:
        extra = f", listings {dl:+.0f}%" if dl is not None else ""
        return "dump", -c24, f"{price} (7 d {c7:+.0f}%){extra}" if c7 is not None else price + extra
    if dl is not None and dl >= FLOOD and (c24 or 0) < 0:
        return "dump", dl, f"listed {n_then:,.0f} → {n_now:,.0f} ({dl:+.0f}%) while {price}"
    if c7 is not None and c7 >= CLIMB_7D and _steady(it.get("series")):
        return "climb", c7 / 2, f"7 d {c7:+.0f}%, up every day for 4 days"
    return None


def confidence(kind, it):
    c7 = trends.change_7d(it)
    agrees = c7 is not None and ((c7 > 0) if kind in ("shortage", "spike", "climb") else (c7 < 0))
    return "high" if _deep(it) and agrees else "medium"


def signals(lists, then=None, min_chaos=5.0, kinds=None, limit=120):
    """-> [{"item", "type", "kind", "score", "reason", "confidence"}], strongest first.
    then: {(type, label): (chaos, listings)} from historydb.market_then."""
    then = then or {}
    out = []
    for typ, items in lists.items():
        for it in items or ():
            if (it.get("chaos") or 0) < min_chaos or not trends.liquid(it):
                continue
            hit = classify(it, then.get((typ, trends.label(it))))
            if not hit or (kinds and hit[0] not in kinds):
                continue
            kind, score, reason = hit
            out.append({"item": it, "type": typ, "kind": kind, "score": score, "reason": reason,
                        "confidence": confidence(kind, it)})
    out.sort(key=lambda s: (s["confidence"] != "high", -s["score"]))
    return out[:limit]


def watch_change(entry, lists):
    """A monitored item ({"type", "label", "chaos", "ts"}) -> (item now or None, % change since it was added)."""
    for it in lists.get(entry.get("type")) or ():
        if trends.label(it) == entry.get("label"):
            return it, _pct(it.get("chaos") or 0, entry.get("chaos"))
    return None, None
