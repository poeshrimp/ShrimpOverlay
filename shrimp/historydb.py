"""Search history database: every price check's result is recorded (SQLite in the data folder), so a later check of
the SAME search can say "searched 4x in 14 days, asking fell 20% since Tuesday".

A search is identified by its exact query (`query_key`: a hash of the trade query body, or the bulk-exchange item id),
so a price is only ever compared with the same search - never a looser or different one. Only what the user's own
searches returned is stored (GGG's rules: no background crawling); rows older than KEEP_DAYS are dropped.
A listing is recognised by the trade site's listing id when the result has one (`lid`), else by seller + price +
listed time; `previous` hands the last run's listings to pace.gone ("gone since your last check").
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time

KEEP_DAYS = 60
MARKET_KEEP_DAYS = 8
MARKET_GAP = 3600.0           # at most one poe.ninja snapshot an hour
WINDOW_DAYS = 14
DAY = 86400.0


def query_key(body=None, exchange_id=None):
    if exchange_id:
        return "x:" + str(exchange_id)
    return "q:" + hashlib.sha1(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:20]


def listing_ident(l):
    return f"{l.get('account', '')}|{l.get('amount')}|{l.get('currency')}|{l.get('indexed', '')}"


class HistoryDB:
    def __init__(self, path, now=time.time):
        self.path, self.now = path, now
        self.lock = threading.Lock()
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        with self.lock, self.db:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS searches (id INTEGER PRIMARY KEY, ts REAL, league TEXT, qkey TEXT, name TEXT,
                    stage TEXT, total INTEGER, floor REAL, realistic REAL);
                CREATE INDEX IF NOT EXISTS searches_q ON searches (league, qkey, ts);
                CREATE TABLE IF NOT EXISTS listings (search_id INTEGER, ident TEXT, chaos REAL);
                CREATE INDEX IF NOT EXISTS listings_s ON listings (search_id);
                CREATE TABLE IF NOT EXISTS market (ts REAL, league TEXT, type TEXT, item TEXT, chaos REAL, listings REAL);
                CREATE INDEX IF NOT EXISTS market_l ON market (league, ts);
                CREATE TABLE IF NOT EXISTS trades (t REAL, way TEXT, item TEXT, count REAL, amount REAL, currency TEXT,
                    league TEXT, unsure INTEGER, UNIQUE (t, way, item));
            """)
            cols = {r[1] for r in self.db.execute("PRAGMA table_info(listings)")}
            if "lid" not in cols:                                  # databases from before 2.0
                self.db.execute("ALTER TABLE listings ADD COLUMN lid TEXT")
                self.db.execute("ALTER TABLE listings ADD COLUMN indexed TEXT")
            cut = self.now() - KEEP_DAYS * DAY
            self.db.execute("DELETE FROM listings WHERE search_id IN (SELECT id FROM searches WHERE ts < ?)", (cut,))
            self.db.execute("DELETE FROM searches WHERE ts < ?", (cut,))
            self.db.execute("DELETE FROM market WHERE ts < ?", (self.now() - MARKET_KEEP_DAYS * DAY,))

    def close(self):
        with self.lock:
            self.db.close()

    def add_trade(self, r):
        """One of your trades from the chat log (sales.Ledger); the same trade read twice is kept once."""
        with self.lock, self.db:
            self.db.execute("INSERT OR IGNORE INTO trades VALUES (?,?,?,?,?,?,?,?)",
                            (r["t"], r["way"], r["item"], r.get("count"), r.get("amount"), r.get("currency") or "",
                             r.get("league") or "", 1 if r.get("unsure") else 0))

    def trades(self, league=None, days=None):
        """Your trades, newest first (all leagues when league is None)."""
        q, args = "SELECT t, way, item, count, amount, currency, league, unsure FROM trades WHERE 1=1", []
        if league:
            q += " AND league = ?"
            args.append(league)
        if days:
            q += " AND t >= ?"
            args.append(self.now() - days * DAY)
        with self.lock:
            rows = self.db.execute(q + " ORDER BY t DESC", args).fetchall()
        keys = ("t", "way", "item", "count", "amount", "currency", "league", "unsure")
        return [dict(zip(keys, r), unsure=bool(r[7])) for r in rows]

    def record(self, league, qkey, name, res, to_chaos):
        """Store one search result. to_chaos(listing) -> chaos or None."""
        if not qkey or res.get("cached"):                    # a 60 s cache hit is the same observation again
            return None
        val = res.get("valuation") or {}
        with self.lock, self.db:
            cur = self.db.execute(
                "INSERT INTO searches (ts, league, qkey, name, stage, total, floor, realistic) VALUES (?,?,?,?,?,?,?,?)",
                (self.now(), league or "", qkey, name or "", res.get("stage") or "", int(res.get("total") or 0),
                 val.get("floor"), val.get("realistic")))
            sid = cur.lastrowid
            rows = []
            for l in (res.get("listings") or [])[:40]:
                c = to_chaos(l)
                if c is not None:
                    rows.append((sid, listing_ident(l), float(c), l.get("lid"), l.get("indexed")))
            self.db.executemany("INSERT INTO listings (search_id, ident, chaos, lid, indexed) VALUES (?,?,?,?,?)", rows)
        return sid

    def previous(self, league, qkey, min_age=600.0, days=WINDOW_DAYS):
        """The last earlier run of this exact search (at least `min_age` seconds ago, so a quick re-search does not
        count): (ts, [(lid, chaos, indexed)]) or (None, [])."""
        if not qkey:
            return None, []
        now = self.now()
        with self.lock:
            row = self.db.execute("SELECT id, ts FROM searches WHERE league=? AND qkey=? AND ts<=? AND ts>=? "
                                  "ORDER BY ts DESC LIMIT 1",
                                  (league or "", qkey, now - min_age, now - days * DAY)).fetchone()
            if not row:
                return None, []
            ls = self.db.execute("SELECT lid, chaos, indexed FROM listings WHERE search_id=? AND lid IS NOT NULL",
                                 (row[0],)).fetchall()
        return row[1], [tuple(x) for x in ls]

    # -- poe.ninja snapshots (listing counts are only "now" on poe.ninja: keeping them shows them shrink or swell) --
    def record_market(self, league, rows):
        """rows: [(type, item label, chaos, listings)]. Skipped if the last snapshot is under MARKET_GAP old."""
        if not rows:
            return False
        with self.lock, self.db:
            last = self.db.execute("SELECT MAX(ts) FROM market WHERE league=?", (league or "",)).fetchone()[0]
            if last and self.now() - last < MARKET_GAP:
                return False
            ts = self.now()
            self.db.executemany("INSERT INTO market (ts, league, type, item, chaos, listings) VALUES (?,?,?,?,?,?)",
                                [(ts, league or "", t, n, c, l) for t, n, c, l in rows])
        return True

    def market_then(self, league, hours=24.0):
        """The snapshot nearest to `hours` ago (between half and twice that): ({(type, item): (chaos, listings)}, ts)
        or ({}, None)."""
        target = self.now() - hours * 3600
        with self.lock:
            row = self.db.execute("SELECT ts FROM market WHERE league=? AND ts BETWEEN ? AND ? "
                                  "GROUP BY ts ORDER BY ABS(ts - ?) LIMIT 1",
                                  (league or "", self.now() - hours * 7200, self.now() - hours * 1800, target)).fetchone()
            if not row:
                return {}, None
            got = self.db.execute("SELECT type, item, chaos, listings FROM market WHERE league=? AND ts=?",
                                  (league or "", row[0])).fetchall()
        return {(t, n): (c, l) for t, n, c, l in got}, row[0]

    def recap(self, league, qkey, days=WINDOW_DAYS):
        """What earlier runs of this exact search saw: {"n", "first_ts", "first_price", "last_ts", "last_price",
        "last_total", "sellers_seen"} or None if it was never run in the window."""
        if not qkey:
            return None
        since = self.now() - days * DAY
        with self.lock:
            rows = self.db.execute("SELECT id, ts, realistic, total FROM searches WHERE league=? AND qkey=? AND ts>=? "
                                   "ORDER BY ts", (league or "", qkey, since)).fetchall()
            if not rows:
                return None
            ids = [r[0] for r in rows]
            seen = self.db.execute(f"SELECT COUNT(DISTINCT ident) FROM listings WHERE search_id IN "
                                   f"({','.join('?' * len(ids))})", ids).fetchone()[0]
        priced = [r for r in rows if r[2]]
        return {"n": len(rows), "first_ts": rows[0][1], "last_ts": rows[-1][1], "last_total": rows[-1][3],
                "first_price": priced[0][2] if priced else None, "first_price_ts": priced[0][1] if priced else None,
                "last_price": priced[-1][2] if priced else None, "listings_seen": seen}


def _ago(seconds):
    if seconds < 3600:
        return f"{max(1, int(seconds // 60))} min ago"
    if seconds < DAY:
        return f"{int(seconds // 3600)} h ago"
    d = int(seconds // DAY)
    return f"{d} day{'s' if d != 1 else ''} ago"


def recap_text(rc, price_now, total_now=None, now=None):
    """'Searched 3x before (first 4 days ago) · asking fell 20% since then · 12 fewer listed'; '' when new."""
    if not rc:
        return ""
    now = time.time() if now is None else now
    n = rc["n"]
    parts = [f"searched {n}× before (first {_ago(now - rc['first_ts'])})" if n > 1
             else f"searched before {_ago(now - rc['first_ts'])}"]
    fp = rc.get("first_price")
    if fp and price_now:
        ch = (price_now - fp) / fp * 100
        if abs(ch) >= 3:
            parts.append(f"asking {'rose' if ch > 0 else 'fell'} {abs(ch):.0f}% since then")
        else:
            parts.append("asking about the same")
    if total_now is not None and rc.get("last_total") is not None:
        d = total_now - rc["last_total"]
        if d:
            parts.append(f"{abs(d)} {'more' if d > 0 else 'fewer'} listed than last time")
    return "  ·  ".join(parts)
