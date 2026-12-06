"""Your trades: what you sold and bought, read from the game's chat log (Client.txt).

The log says "Trade accepted." but neither with whom nor what changed hands, so a trade is pieced together:
* sold: someone sent the trade site's whisper to buy an item of yours, joined your area, and a trade was accepted
  while they were there, within WINDOW of the whisper;
* bought: you sent such a whisper to a seller and a trade was accepted within WINDOW, with no buyer of yours in
  your area.
When more than one whisper fits, the newest is taken and the trade is marked "unsure". The price is the one the
whisper named (the listing's asking price), not proof of what was paid. Player names are not kept.
"""
from __future__ import annotations

import os
import time

from .whispers import parse_line

WINDOW = 20 * 60                 # seconds from the whisper to the accepted trade
BACKFILL_BYTES = 16 << 20        # how much of the end of Client.txt is read for past trades at start


def stamp_time(stamp):
    """'2026/12/05 13:22:11' (the log's local time) -> epoch seconds, or None."""
    try:
        return time.mktime(time.strptime(stamp, "%Y/%m/%d %H:%M:%S"))
    except (TypeError, ValueError):
        return None


class Ledger:
    """Feed it chat-log events in order (whispers.parse_line); on_trade(record) is called for every trade found.
    record = {"t", "way": "sold"|"bought", "item", "count", "amount", "currency", "league", "unsure"}"""

    def __init__(self, on_trade):
        self.on_trade = on_trade
        self.incoming = []           # {"name", "trade", "t", "here"}
        self.outgoing = []           # {"name", "trade", "t"}

    def feed_line(self, line):
        ev = parse_line(line)
        if ev:
            self.feed(ev)
        return ev

    def feed(self, ev):
        t = stamp_time(ev.get("stamp"))
        if t is None:
            return
        kind = ev["kind"]
        self.incoming = [p for p in self.incoming if t - p["t"] <= WINDOW]
        self.outgoing = [p for p in self.outgoing if t - p["t"] <= WINDOW]
        if kind in ("from", "to") and ev.get("trade"):
            pend = self.incoming if kind == "from" else self.outgoing
            here = any(p["here"] for p in self.incoming if p["name"] == ev["name"]) if kind == "from" else False
            pend[:] = [p for p in pend if not (p["name"] == ev["name"] and p["trade"]["item"] == ev["trade"]["item"])]
            pend.append({"name": ev["name"], "trade": ev["trade"], "t": t, "here": here})
        elif kind in ("joined", "left"):
            for p in self.incoming:
                if p["name"] == ev["name"]:
                    p["here"] = kind == "joined"
        elif kind == "accepted":
            here = [p for p in self.incoming if p["here"]]
            if here:
                self._done(here, self.incoming, "sold", t)
            elif self.outgoing:
                self._done(self.outgoing, self.outgoing, "bought", t)

    def _done(self, fits, pend, way, t):
        best = max(fits, key=lambda p: p["t"])
        pend.remove(best)
        tr = best["trade"]
        self.on_trade({"t": t, "way": way, "item": tr["item"], "count": tr.get("count"), "amount": tr.get("amount"),
                       "currency": tr.get("currency") or "", "league": tr.get("league") or "",
                       "unsure": len({p["name"] for p in fits}) > 1})


def backfill(path, on_trade, max_bytes=BACKFILL_BYTES):
    """Read the end of the chat log for trades made before the overlay started. -> number of trades found."""
    found = []
    led = Ledger(lambda r: (found.append(r), on_trade(r)))
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            f.seek(max(0, size - max_bytes))
            data = f.read()
    except OSError:
        return 0
    lines = data.split(b"\n")
    if size > max_bytes:
        lines = lines[1:]                        # the first line is cut
    for raw in lines:
        led.feed_line(raw.decode("utf-8", "replace").rstrip("\r"))
    return len(found)


def chaos_of(amount, currency, rates, lookup=None):
    """A whisper's price in chaos at today's rates: item whispers name the trade id ('divine'), bulk whispers the
    currency's name ('Divine Orb'); None when it cannot be told."""
    if not amount:
        return None
    cur = (currency or "").strip()
    low = cur.lower()
    if low in ("chaos", "chaos orb", "chaos orbs"):
        return float(amount)
    if rates.get(low):
        return amount * rates[low]
    hit = lookup(cur) if lookup else None
    if not hit and low.endswith("s") and lookup:
        hit = lookup(cur[:-1])
    return amount * hit["chaos"] if hit and hit.get("chaos") else None


def summary(records, to_chaos):
    """Totals of trades -> {"sold", "bought", "sold_chaos", "bought_chaos", "unpriced"}. to_chaos(amount, currency)
    -> chaos or None (today's rates: the log keeps no rate)."""
    out = {"sold": 0, "bought": 0, "sold_chaos": 0.0, "bought_chaos": 0.0, "unpriced": 0}
    for r in records:
        out[r["way"]] += 1
        c = to_chaos(r.get("amount"), r.get("currency")) if r.get("amount") else None
        if c is None:
            out["unpriced"] += 1
        else:
            out[r["way"] + "_chaos"] += c
    return out
