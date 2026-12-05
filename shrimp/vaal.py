"""Should I vaal it? Expected value of corrupting a unique with a Vaal Orb.

The game does not publish the outcome odds, and the reference pages do not state them either. So this uses an EVEN
SPLIT, and the UI always says so: 1/4 no change, 1/4 a new (corrupted) implicit, 1/4 sockets / links / colours
change, 1/4 it turns into a rare item (a "brick", worth ~0 here). Uniques that transform into another unique
(e.g. Voll's Vision) are not covered.

Values are asking prices from one trade search of corrupted copies (engine.scan_corruptions ->
watch.corruption_summary): "no change" = the median corrupted copy that kept its normal implicit, "new implicit" =
the median of all copies with a corruption implicit - or, when the scan prices at least half of the odds, each
implicit's median weighted by the game's spawn weights (corruptions.py). A socket change is valued like no change (it usually is; a
6-link rare is not counted). Nothing is invented: if a group has no listings it is said, and the price you have now
stands in for "no change".
"""
from __future__ import annotations

ODDS_NOTE = "even-split odds (assumed, the game does not publish them)"
KEPT = "no new implicit"
MIN_LISTINGS = 2


def _median(values):
    v = sorted(values)
    return v[len(v) // 2] if v else None


def can_vaal(parsed):
    flags = parsed.get("flags") or ()
    return (parsed.get("rarity") or "").lower() == "unique" and bool(parsed.get("name")) \
        and "corrupted" not in flags and "mirrored" not in flags and not parsed.get("unidentified")


def normal_implicits(parsed):
    return [m["text"] for m in parsed.get("mods") or () if m.get("kind") == "implicit"]


def expected(price_now, rows, implicit_value=None):
    """price_now: what the uncorrupted item is worth (chaos); rows: watch.corruption_summary output;
    implicit_value: (value, note) for "new implicit" from corruptions.table (the game's weights x prices) - used
    instead of the plain median of every copy with an implicit when given.
    -> {"ev", "gain", "worse", "outcomes": [(label, chance, value, note)], "n", "notes"} or None without a price."""
    if not price_now or price_now <= 0:
        return None
    rows = rows or []
    notes = []
    kept = next((r for r in rows if r["implicit"] == KEPT), None)
    kept_prices = [p for p, _ in kept["listings"]] if kept else []
    if len(kept_prices) >= MIN_LISTINGS:
        same = _median(kept_prices)
        same_note = f"median of {len(kept_prices)} corrupted copies with the normal implicit"
    else:
        same = price_now
        same_note = "too few corrupted copies without a new implicit listed - today's price assumed"
        notes.append(same_note)
    imp_prices, seen = [], set()
    for r in rows:
        if r["implicit"] == KEPT:
            continue
        for p, l in r["listings"]:
            key = l.get("id") or id(l)
            if key not in seen:                           # a double-corrupted copy sits in two groups: count it once
                seen.add(key)
                imp_prices.append(p)
    if implicit_value and implicit_value[0] is not None:
        imp, imp_note = implicit_value
        imp_worse = (sum(1 for p in imp_prices if p < price_now) / len(imp_prices)) if imp_prices else             (1.0 if imp < price_now else 0.0)
    elif len(imp_prices) >= MIN_LISTINGS:
        imp = _median(imp_prices)
        imp_note = f"median of {len(imp_prices)} copies with a corruption implicit"
        imp_worse = sum(1 for p in imp_prices if p < price_now) / len(imp_prices)
    else:
        imp = same
        imp_note = "too few copies with a corruption implicit listed - valued like no change"
        imp_worse = 1.0 if same < price_now else 0.0
        notes.append(imp_note)
    q = 0.25
    outcomes = [("No change", q, same, same_note),
                ("New implicit", q, imp, imp_note),
                ("Sockets / links / colours", q, same, "valued like no change"),
                ("Turns rare (brick)", q, 0.0, "worth about nothing")]
    ev = sum(c * v for _, c, v, _ in outcomes)
    same_worse = 1.0 if same < price_now else 0.0
    worse = q * same_worse * 2 + q * imp_worse + q
    return {"ev": ev, "gain": ev - price_now, "worse": worse, "outcomes": outcomes,
            "n": len(kept_prices) + len(imp_prices), "notes": notes}


def summary(res, fmt=lambda v: f"{v:,.0f}c"):
    """One line for the price check: 'Vaal EV ≈ 812c (−188c) · 55% chance it ends worth less'."""
    if not res:
        return ""
    sign = "+" if res["gain"] >= 0 else "−"
    return (f"Vaal EV ≈ {fmt(res['ev'])} ({sign}{fmt(abs(res['gain']))})  ·  "
            f"{res['worse'] * 100:.0f}% chance it ends worth less")
