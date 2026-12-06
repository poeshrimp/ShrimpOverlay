"""Why the price check says what it says, and a price note to list your own item with.

`why` is one sentence on how the ≈ price came out of the listings (trade.valuation): which listings it is the middle
of, what was left out and why. `tags` turns the same numbers into the game's stash-tab note ("~price 12 chaos"):
"sell fast" just under the cheapest listing that looks real (the cheapest instant buyout when those set the price), "fair" at the ≈ price. Nothing here is a sale price:
the listings are asking prices, which the sentence says.
"""
from __future__ import annotations

import math

from .trade import BULK_QTY

FAST = 0.95                      # "sell fast": this much of the cheapest real listing, rounded down
DIV_SLACK = 0.01                 # a divine note may round the price by at most this much, else the note is in chaos


def _n(k, word):
    return f"{k} {word}{'' if k == 1 else 's'}"


def why(val, total=None, money=str):
    """-> one sentence, or "" when there is nothing to explain. money(chaos) -> '12c' / '1.40 div'."""
    if not val:
        return ""
    if val.get("ninja_led") and val.get("bulk"):
        return (f"poe.ninja's price, which follows the game's own Currency Exchange: it trades instantly, while the "
                f"trade site's exchange has only whisper offers (they would say {money(val['trade_realistic'])}). "
                f"The in-game ratio moves a little from hour to hour.")
    if val.get("ninja_led"):
        return (f"Every offer read is a whisper offer, far under poe.ninja's {money(val['realistic'])}: a whisper "
                f"price can be set low and never honoured (price-fixing), an instant buyout cannot, so poe.ninja's "
                f"price is shown. The whisper offers would say {money(val['trade_realistic'])}.")
    if val.get("bulk"):
        if val.get("stock_short"):
            s = f"Fewer than {BULK_QTY} in stock across the offers read: the dearest offer kept is the price."
        else:
            s = f"The cheapest price at which {BULK_QTY} can be bought from the sellers' stock."
        if val.get("high_dropped"):
            s = s[:-1] + f"; {_n(val['high_dropped'], 'offer')} over 4× the median left out."
        return s
    n, basis = val.get("n") or 0, val.get("basis") or 0
    read = f"{n} of {total} listed" if total and total > n else _n(n, "listing")
    if n < 4:
        s = (f"Only {read} to go by: " + ("that listing's price." if n == 1 else "the middle of them.")
             if n else "")
    elif val.get("instant_led"):
        s = (f"The middle of the {basis} cheapest instant buyouts ({val['n_instant']} of the {_n(n, 'listing')} read can be bought "
             f"on the spot; whisper-only listings are often stale).")
    elif basis == 1:
        s = f"The cheapest listing that looks real ({read} read)."
    else:
        s = f"The middle of the {basis} cheapest listings that look real ({read} read)."
    left = []
    if val.get("low_dropped"):
        left.append(f"{_n(val['low_dropped'], 'listing')} far under the rest (bait or price-fixing)")
    if val.get("high_dropped"):
        left.append(f"{val['high_dropped']} over 4× the median")
    if left:
        s = s[:-1] + "; " + " and ".join(left) + " left out."
    if s and val.get("instant_floor") and not val.get("instant_led"):
        s += f" Cheapest instant buyout: {money(val['instant_floor'])}."
    return s + " Asking prices, not sales." if s else ""


def note(chaos, div=None, down=False):
    """The stash-tab note for a price: '~price 12 chaos', '~price 1.4 divine' from about one divine up.
    down=True rounds down (a 'sell fast' price must not end up above what it undercuts)."""
    if chaos is None or chaos <= 0:
        return None
    if div and chaos >= div:
        v = chaos / div
        v = math.floor(v * 10 + 1e-9) / 10 if down else round(v, 1)
        if abs(v * div - chaos) <= DIV_SLACK * chaos:
            return f"~price {v:g} divine"
        # one decimal of a divine is too coarse here (1.84 -> 1.8 gives away ~8c on a stack): exact in chaos
    c = math.floor(chaos + 1e-9) if down else round(chaos)
    return f"~price {max(1, int(c))} chaos"


def tags(val, div=None, stack=1):
    """-> [(label, note text)] for the price-tag helper ([] without a price). A stack is priced whole, as the
    trade site reads a note on it."""
    if not val or not val.get("realistic"):
        return []
    stack = max(1, int(stack or 1))
    fair = val["realistic"] * stack
    floor = (val["instant_floor"] if val.get("instant_led") else val["floor"]) * stack   # undercut what can be bought
    out = []
    if not val.get("bulk") and not val.get("ninja_led") and floor:   # never undercut price-fixers
        fast = note(floor * FAST, div, down=True)
        if fast and fast != note(fair, div):
            out.append(("Sell fast", fast))
    fair_note = note(fair, div)
    if fair_note:
        out.append(("Fair", fair_note))
    return out
